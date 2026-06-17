from uuid import UUID
from typing import Optional, List, Dict, Set
from db import DatabasePool
from cache import CacheClient
from authz import ROLE_RANK

# SQL Queries

RESOLVE_ROLE_SQL = """
WITH RECURSIVE chain AS (
    SELECT id, parent_id, inherits_from_parent, 0 AS dist
    FROM resources WHERE id = $1
    UNION ALL
    SELECT r.id, r.parent_id, r.inherits_from_parent, c.dist + 1
    FROM resources r JOIN chain c ON r.id = c.parent_id
    WHERE c.inherits_from_parent = TRUE
),
user_teams AS (
    SELECT team_id FROM team_members WHERE user_id = $2
),
candidate_grants AS (
    SELECT c.dist, pg.role
    FROM chain c
    JOIN permission_grants pg ON pg.resource_id = c.id
    WHERE (pg.grantee_type='user' AND pg.grantee_id = $2)
       OR (pg.grantee_type='team' AND pg.grantee_id IN (SELECT team_id FROM user_teams))
)
SELECT role FROM candidate_grants
ORDER BY dist ASC, (CASE role WHEN 'admin' THEN 4 WHEN 'manager' THEN 3
                            WHEN 'editor' THEN 2 WHEN 'viewer' THEN 1 ELSE 0 END) DESC
LIMIT 1;
"""

VISIBLE_RESOURCES_SQL = """
WITH explicit AS (
    SELECT resource_id FROM permission_grants
    WHERE grantee_type='user' AND grantee_id = $1
    UNION
    SELECT pg.resource_id FROM permission_grants pg
    JOIN team_members tm ON tm.team_id = pg.grantee_id AND pg.grantee_type='team'
    WHERE tm.user_id = $1
),
visible AS (
    SELECT r.id FROM resources r JOIN explicit e ON r.id = e.resource_id
    UNION
    SELECT r.id FROM resources r
      JOIN resources g ON r.path <@ g.path
      JOIN explicit e ON g.id = e.resource_id
    UNION
    SELECT a.id FROM resources a
      JOIN resources g ON g.path <@ a.path
      JOIN explicit e ON g.id = e.resource_id
)
SELECT DISTINCT id FROM visible;
"""

EXPLAIN_ACCESS_SQL = """
WITH RECURSIVE chain AS (
    SELECT id, parent_id, inherits_from_parent, 0 AS dist
    FROM resources WHERE id = $1
    UNION ALL
    SELECT r.id, r.parent_id, r.inherits_from_parent, c.dist+1
    FROM resources r JOIN chain c ON r.id = c.parent_id
    WHERE c.inherits_from_parent = TRUE
)
SELECT pg.role, pg.grantee_type, pg.grantee_id,
       CASE WHEN pg.grantee_type='team' THEN t.name ELSE u.display_name END AS source_name,
       c.dist AS inherited_from_distance
FROM chain c
JOIN permission_grants pg ON pg.resource_id = c.id
LEFT JOIN teams t ON pg.grantee_type='team' AND t.id = pg.grantee_id
LEFT JOIN users u ON pg.grantee_type='user' AND u.id = pg.grantee_id
WHERE (pg.grantee_type='user' AND pg.grantee_id = $2)
   OR (pg.grantee_type='team' AND pg.grantee_id IN
        (SELECT team_id FROM team_members WHERE user_id = $2))
ORDER BY (CASE pg.role WHEN 'admin' THEN 4 WHEN 'manager' THEN 3
                       WHEN 'editor' THEN 2 WHEN 'viewer' THEN 1 ELSE 0 END) DESC,
         c.dist ASC;
"""

class Resolver:
    @staticmethod
    async def resolve(subject_user_id: UUID, resource_id: UUID) -> Optional[str]:
        """
        Resolve the effective role for a user on a resource.
        Returns: 'admin'|'manager'|'editor'|'viewer'|None
        """
        # Check system role first
        user_row = await DatabasePool.fetchrow(
            "SELECT system_role FROM users WHERE id = $1",
            subject_user_id
        )
        if user_row:
            system_role = user_row['system_role']
            if system_role == "superEditor":
                return "admin"  # SuperEditor bypasses everything
            if system_role == "superViewer":
                return "viewer"  # SuperViewer gets viewer everywhere

        # Check cache
        cache_key = f"perm:{subject_user_id}:{resource_id}"
        cached = await CacheClient.get(cache_key)
        if cached is not None:
            return None if cached == "__none__" else cached

        # Query database
        role = await DatabasePool.fetchval(RESOLVE_ROLE_SQL, resource_id, subject_user_id)

        # Cache result
        await CacheClient.set(cache_key, role or "__none__", ttl=300)

        return role

    @staticmethod
    async def resolve_bulk(subject_user_id: UUID, resource_ids: List[UUID]) -> Dict[UUID, Optional[str]]:
        """
        Resolve roles for a user across multiple resources efficiently.
        """
        results = {}

        # Check system role first
        user_row = await DatabasePool.fetchrow(
            "SELECT system_role FROM users WHERE id = $1",
            subject_user_id
        )
        system_role = user_row['system_role'] if user_row else None

        for resource_id in resource_ids:
            if system_role == "superEditor":
                results[resource_id] = "admin"
            elif system_role == "superViewer":
                results[resource_id] = "viewer"
            else:
                role = await Resolver.resolve(subject_user_id, resource_id)
                results[resource_id] = role

        return results

    @staticmethod
    async def get_visible_resources(subject_user_id: UUID) -> Set[UUID]:
        """
        Get all resource IDs visible to a user.
        Includes the resource itself, its ancestors, and descendants.
        """
        # Check system role
        user_row = await DatabasePool.fetchrow(
            "SELECT system_role FROM users WHERE id = $1",
            subject_user_id
        )

        if user_row and user_row['system_role'] == "superEditor":
            # SuperEditor sees everything
            rows = await DatabasePool.fetch("SELECT id FROM resources")
            return {row['id'] for row in rows}

        # Standard visibility logic
        rows = await DatabasePool.fetch(VISIBLE_RESOURCES_SQL, subject_user_id)
        return {row['id'] for row in rows}

    @staticmethod
    async def build_visible_tree(subject_user_id: UUID, root_id: UUID = None) -> dict:
        """
        Build a tree of visible resources for a user.
        If root_id is None, returns multiple roots (workspaces).
        """
        visible_ids = await Resolver.get_visible_resources(subject_user_id)

        if not visible_ids:
            return {"tree": []}

        # Get all visible resources with their parents
        placeholders = ",".join([f"${i+1}" for i in range(len(visible_ids))])
        query = f"""
            SELECT id, type, name, parent_id FROM resources
            WHERE id IN ({placeholders})
            ORDER BY parent_id, name
        """
        rows = await DatabasePool.fetch(query, *list(visible_ids))

        # Build tree structure
        resources_by_id = {row['id']: row for row in rows}
        children_by_parent = {}

        for row in rows:
            parent_id = row['parent_id']
            if parent_id not in children_by_parent:
                children_by_parent[parent_id] = []
            children_by_parent[parent_id].append(row)

        def build_node(resource_id):
            resource = resources_by_id[resource_id]
            children = []
            for child in children_by_parent.get(resource_id, []):
                children.append(build_node(child['id']))
            return {
                "id": str(resource['id']),
                "type": resource['type'],
                "name": resource['name'],
                "children": children,
            }

        # Find roots (workspaces with no parent, or root_id if specified)
        if root_id:
            if root_id in visible_ids:
                return {"tree": [build_node(root_id)]}
            else:
                return {"tree": []}

        roots = [build_node(row['id']) for row in rows if row['parent_id'] is None]
        return {"tree": roots}

    @staticmethod
    async def explain_access(subject_user_id: UUID, resource_id: UUID) -> dict:
        """
        Explain why a user has the access they do on a resource.
        Returns effective role and all contributing sources.
        """
        rows = await DatabasePool.fetch(EXPLAIN_ACCESS_SQL, resource_id, subject_user_id)

        if not rows:
            return {"effective_role": None, "sources": []}

        # Group by distance and role to find effective
        sources = []
        for row in rows:
            source = {
                "role": row['role'],
                "via": "team" if row['grantee_type'] == "team" else "direct",
                "name": row['source_name'],
                "inherited_from_distance": row['inherited_from_distance'],
            }
            sources.append(source)

        # Effective role is first one (already ordered by role rank desc, then distance asc)
        effective_role = rows[0]['role'] if rows else None

        return {"effective_role": effective_role, "sources": sources}
