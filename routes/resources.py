from fastapi import APIRouter, HTTPException, Query
from uuid import UUID
from models import (
    CreateResourceRequest,
    UpdateResourceRequest,
    MoveResourceRequest,
    DeleteResourceRequest,
    RestrictResourceRequest,
    UnrestrictResourceRequest,
    ResourceResponse,
    GrantResponse,
)
from resolver import Resolver
from db import DatabasePool
from cache import CacheClient

router = APIRouter()

def validate_resource_type(resource_type: str):
    """Validate resource type"""
    valid_types = {"workspace", "folder", "map", "group", "layer"}
    if resource_type not in valid_types:
        raise HTTPException(400, f"Invalid resource type. Must be one of {valid_types}")

def validate_parent_child_hierarchy(parent_type: str, child_type: str):
    """Validate that a child can be created under a parent"""
    valid_children = {
        None: {"workspace", "folder", "map", "group", "layer"},  # Root can have any
        "workspace": {"folder", "map", "layer"},
        "folder": {"folder", "map", "layer"},
        "map": {"group", "layer"},
        "group": {"layer"},
        "layer": set(),  # Leaf node
    }

    if child_type not in valid_children.get(parent_type, set()):
        raise HTTPException(
            400,
            f"Cannot create {child_type} under {parent_type}",
        )

@router.post("")
async def create_resource(req: CreateResourceRequest) -> ResourceResponse:
    """Create a new resource"""
    validate_resource_type(req.type)

    # Only SuperEditor can create workspaces
    if req.type == "workspace":
        actor_row = await DatabasePool.fetchrow(
            "SELECT system_role FROM users WHERE id = $1",
            req.actor_user_id,
        )
        if not actor_row or actor_row['system_role'] != "superEditor":
            raise HTTPException(403, "Only SuperEditor can create workspaces")

    # Verify parent exists and check hierarchy
    parent_type = None
    parent_restricted = False
    if req.parent_id:
        parent = await DatabasePool.fetchrow(
            "SELECT type, is_restricted FROM resources WHERE id = $1",
            req.parent_id,
        )
        if not parent:
            raise HTTPException(404, "Parent resource not found")

        parent_type = parent['type']
        parent_restricted = parent['is_restricted']
        validate_parent_child_hierarchy(parent_type, req.type)

        # Verify actor has Admin on parent
        actor_role = await Resolver.resolve(req.actor_user_id, req.parent_id)
        if actor_role != "admin":
            raise HTTPException(403, "Must be Admin on parent resource to create child")

    # Create resource
    async with DatabasePool.get_pool().acquire() as conn:
        async with conn.transaction():
            resource_id = await conn.fetchval(
                """INSERT INTO resources
                   (type, parent_id, name, is_restricted, inherits_from_parent)
                   VALUES ($1, $2, $3, $4, $5)
                   RETURNING id""",
                req.type,
                req.parent_id,
                req.name,
                req.is_restricted or parent_restricted,  # Inherit parent's restriction
                True,
            )

            # For workspaces, grant SuperEditor as Admin
            if req.type == "workspace":
                await conn.execute(
                    """INSERT INTO permission_grants
                       (resource_id, grantee_type, grantee_id, role, granted_by)
                       VALUES ($1, 'user', $2, 'admin', $2)""",
                    resource_id,
                    req.actor_user_id,
                )

                # Audit
                await conn.execute(
                    """INSERT INTO permission_audit_log
                       (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                       VALUES ($1, $2, 'user', $3, 'admin', 'grant')""",
                    req.actor_user_id,
                    resource_id,
                    req.actor_user_id,
                )

    # Fetch created resource
    resource = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )

    return ResourceResponse(
        id=resource['id'],
        type=resource['type'],
        parent_id=resource['parent_id'],
        name=resource['name'],
        path=str(resource['path']),
        inherits_from_parent=resource['inherits_from_parent'],
        is_restricted=resource['is_restricted'],
        created_at=resource['created_at'],
        updated_at=resource['updated_at'],
    )

@router.patch("/{resource_id}")
async def update_resource(
    resource_id: UUID,
    req: UpdateResourceRequest,
) -> ResourceResponse:
    """Update a resource (name)"""
    resource = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )
    if not resource:
        raise HTTPException(404, "Resource not found")

    # Verify actor is Admin
    actor_role = await Resolver.resolve(req.actor_user_id, resource_id)
    if actor_role != "admin":
        raise HTTPException(403, "Must be Admin to update resource")

    # Update
    updated = await DatabasePool.fetchrow(
        """UPDATE resources SET name = $1, updated_at = now()
           WHERE id = $2
           RETURNING *""",
        req.name or resource['name'],
        resource_id,
    )

    return ResourceResponse(
        id=updated['id'],
        type=updated['type'],
        parent_id=updated['parent_id'],
        name=updated['name'],
        path=str(updated['path']),
        inherits_from_parent=updated['inherits_from_parent'],
        is_restricted=updated['is_restricted'],
        created_at=updated['created_at'],
        updated_at=updated['updated_at'],
    )

@router.post("/{resource_id}/move")
async def move_resource(
    resource_id: UUID,
    req: MoveResourceRequest,
) -> ResourceResponse:
    """Move a resource (change parent)"""
    resource = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )
    if not resource:
        raise HTTPException(404, "Resource not found")

    if resource['type'] == "workspace":
        raise HTTPException(400, "Cannot move workspaces")

    # Verify actor is Admin on current resource
    actor_role = await Resolver.resolve(req.actor_user_id, resource_id)
    if actor_role != "admin":
        raise HTTPException(403, "Must be Admin to move resource")

    # Verify new parent exists and check hierarchy
    new_parent_type = None
    if req.new_parent_id:
        new_parent = await DatabasePool.fetchrow(
            "SELECT type FROM resources WHERE id = $1",
            req.new_parent_id,
        )
        if not new_parent:
            raise HTTPException(404, "New parent not found")
        new_parent_type = new_parent['type']
        validate_parent_child_hierarchy(new_parent_type, resource['type'])

    # Move in transaction (update paths recursively)
    async with DatabasePool.get_pool().acquire() as conn:
        async with conn.transaction():
            # Get new parent path
            if req.new_parent_id:
                parent_row = await conn.fetchrow(
                    "SELECT path FROM resources WHERE id = $1",
                    req.new_parent_id,
                )
                new_parent_path = parent_row['path']
            else:
                new_parent_path = None

            # Get old self path for descendants rewrite
            old_self_path = resource['path']

            # Update resource parent
            await conn.execute(
                "UPDATE resources SET parent_id = $1 WHERE id = $2",
                req.new_parent_id,
                resource_id,
            )

            # The trigger will recalculate the path, but we need to update descendants
            # Fetch the new path
            updated_resource = await conn.fetchrow(
                "SELECT path FROM resources WHERE id = $1",
                resource_id,
            )
            new_self_path = updated_resource['path']

            # Update all descendants' paths
            if old_self_path != new_self_path:
                old_path_str = str(old_self_path)
                new_path_str = str(new_self_path)
                old_nlevel = len(old_path_str.split("."))

                await conn.execute(
                    """UPDATE resources
                       SET path = $1::ltree || subpath(path, $2 - 1)
                       WHERE path <@ $3 AND id <> $4""",
                    new_self_path,
                    old_nlevel,
                    old_self_path,
                    resource_id,
                )

    # Fetch updated resource
    updated = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )

    return ResourceResponse(
        id=updated['id'],
        type=updated['type'],
        parent_id=updated['parent_id'],
        name=updated['name'],
        path=str(updated['path']),
        inherits_from_parent=updated['inherits_from_parent'],
        is_restricted=updated['is_restricted'],
        created_at=updated['created_at'],
        updated_at=updated['updated_at'],
    )

@router.delete("/{resource_id}")
async def delete_resource(
    resource_id: UUID,
    actor_user_id: UUID = Query(...),
) -> dict:
    """Delete a resource (cascades to children)"""
    resource = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )
    if not resource:
        raise HTTPException(404, "Resource not found")

    # Verify actor is Admin
    actor_role = await Resolver.resolve(actor_user_id, resource_id)
    if actor_role != "admin":
        raise HTTPException(403, "Must be Admin to delete resource")

    # Delete (cascade handled by foreign key)
    await DatabasePool.execute(
        "DELETE FROM resources WHERE id = $1",
        resource_id,
    )

    # Invalidate cache for all users (worst case)
    await CacheClient.get_redis().flushdb()

    return {"deleted": True}

@router.post("/{resource_id}/restrict")
async def restrict_resource(
    resource_id: UUID,
    req: RestrictResourceRequest,
) -> ResourceResponse:
    """Mark a resource as restricted (whitelist-only)"""
    resource = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )
    if not resource:
        raise HTTPException(404, "Resource not found")

    if resource['type'] == "layer":
        raise HTTPException(400, "Layers cannot be restricted")

    # Verify actor is Admin
    actor_role = await Resolver.resolve(req.actor_user_id, resource_id)
    if actor_role != "admin":
        raise HTTPException(403, "Must be Admin to restrict resource")

    # Mark resource and all descendants as restricted
    async with DatabasePool.get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """UPDATE resources
                   SET is_restricted = TRUE
                   WHERE id = $1 OR path <@ $2""",
                resource_id,
                resource['path'],
            )

            # Audit
            await conn.execute(
                """INSERT INTO permission_audit_log
                   (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                   VALUES ($1, $2, 'user', $1, NULL, 'restrict')""",
                req.actor_user_id,
                resource_id,
            )

    # Fetch updated resource
    updated = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )

    # Invalidate visible-tree cache
    await CacheClient.get_redis().flushdb()

    return ResourceResponse(
        id=updated['id'],
        type=updated['type'],
        parent_id=updated['parent_id'],
        name=updated['name'],
        path=str(updated['path']),
        inherits_from_parent=updated['inherits_from_parent'],
        is_restricted=updated['is_restricted'],
        created_at=updated['created_at'],
        updated_at=updated['updated_at'],
    )

@router.post("/{resource_id}/unrestrict")
async def unrestrict_resource(
    resource_id: UUID,
    req: UnrestrictResourceRequest,
) -> ResourceResponse:
    """Remove the restricted flag from a resource"""
    resource = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )
    if not resource:
        raise HTTPException(404, "Resource not found")

    # Verify actor is Admin
    actor_role = await Resolver.resolve(req.actor_user_id, resource_id)
    if actor_role != "admin":
        raise HTTPException(403, "Must be Admin to unrestrict resource")

    # Mark resource as unrestricted (not descendants; they keep their state)
    async with DatabasePool.get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "UPDATE resources SET is_restricted = FALSE WHERE id = $1",
                resource_id,
            )

            # Audit
            await conn.execute(
                """INSERT INTO permission_audit_log
                   (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                   VALUES ($1, $2, 'user', $1, NULL, 'unrestrict')""",
                req.actor_user_id,
                resource_id,
            )

    # Fetch updated resource
    updated = await DatabasePool.fetchrow(
        "SELECT * FROM resources WHERE id = $1",
        resource_id,
    )

    # Invalidate visible-tree cache
    await CacheClient.get_redis().flushdb()

    return ResourceResponse(
        id=updated['id'],
        type=updated['type'],
        parent_id=updated['parent_id'],
        name=updated['name'],
        path=str(updated['path']),
        inherits_from_parent=updated['inherits_from_parent'],
        is_restricted=updated['is_restricted'],
        created_at=updated['created_at'],
        updated_at=updated['updated_at'],
    )

@router.get("/{resource_id}/grants")
async def list_resource_grants(resource_id: UUID) -> list[GrantResponse]:
    """List all grants on a resource"""
    rows = await DatabasePool.fetch(
        """SELECT pg.*,
                  CASE WHEN pg.grantee_type='team' THEN t.name ELSE u.display_name END as grantee_name
           FROM permission_grants pg
           LEFT JOIN teams t ON pg.grantee_type='team' AND t.id = pg.grantee_id
           LEFT JOIN users u ON pg.grantee_type='user' AND u.id = pg.grantee_id
           WHERE pg.resource_id = $1
           ORDER BY (CASE pg.role WHEN 'admin' THEN 4 WHEN 'manager' THEN 3
                                  WHEN 'editor' THEN 2 WHEN 'viewer' THEN 1 ELSE 0 END) DESC""",
        resource_id,
    )

    return [
        GrantResponse(
            id=row['id'],
            resource_id=row['resource_id'],
            grantee_type=row['grantee_type'],
            grantee_id=row['grantee_id'],
            grantee_name=row['grantee_name'],
            role=row['role'],
            granted_by=row['granted_by'],
            granted_at=row['granted_at'],
        )
        for row in rows
    ]
