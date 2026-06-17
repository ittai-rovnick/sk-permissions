from uuid import UUID
from typing import Optional
from fastapi import HTTPException
from app.core import DatabasePool, CacheClient
from .resolver import Resolver
from .authz import AuthorizationService

class GrantService:
    """Business logic for permission grant management"""

    @staticmethod
    async def expand_to_user_ids(grantee_type: str, grantee_id: UUID) -> set[UUID]:
        """Get all user IDs affected by a grant change"""
        if grantee_type == "user":
            return {grantee_id}

        rows = await DatabasePool.fetch(
            "SELECT user_id FROM team_members WHERE team_id = $1",
            grantee_id,
        )
        return {row['user_id'] for row in rows}

    @staticmethod
    async def get_workspace_root(resource_id: UUID) -> UUID:
        """Get the workspace root of a resource"""
        row = await DatabasePool.fetchrow(
            """WITH RECURSIVE chain AS (
                 SELECT id, parent_id FROM resources WHERE id = $1
                 UNION ALL
                 SELECT r.id, r.parent_id FROM resources r
                 JOIN chain c ON r.id = c.parent_id
               )
               SELECT id FROM chain WHERE parent_id IS NULL LIMIT 1""",
            resource_id,
        )
        return row['id'] if row else resource_id

    @staticmethod
    async def create_or_update_grant(
        resource_id: UUID,
        grantee_type: str,
        grantee_id: UUID,
        role: str,
        actor_user_id: UUID,
    ) -> UUID:
        """Create or update a permission grant"""
        # Verify actor can assign
        actor_role = await Resolver.resolve(actor_user_id, resource_id)
        existing_grant = await DatabasePool.fetchrow(
            """SELECT role FROM permission_grants
               WHERE resource_id = $1 AND grantee_type = $2 AND grantee_id = $3""",
            resource_id,
            grantee_type,
            grantee_id,
        )
        existing_role = existing_grant['role'] if existing_grant else None

        if not AuthorizationService.can_actor_assign(actor_role, role, existing_role):
            raise HTTPException(403, "Not authorized to assign this role")

        # Verify resource exists
        resource = await DatabasePool.fetchrow(
            "SELECT id FROM resources WHERE id = $1",
            resource_id,
        )
        if not resource:
            raise HTTPException(404, "Resource not found")

        # Verify grantee exists
        if grantee_type == "user":
            grantee = await DatabasePool.fetchrow(
                "SELECT id FROM users WHERE id = $1",
                grantee_id,
            )
        else:
            grantee = await DatabasePool.fetchrow(
                "SELECT id FROM teams WHERE id = $1",
                grantee_id,
            )

        if not grantee:
            raise HTTPException(404, f"{grantee_type} not found")

        # Upsert grant in transaction
        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                existing = await conn.fetchrow(
                    """SELECT id FROM permission_grants
                       WHERE resource_id = $1 AND grantee_type = $2 AND grantee_id = $3""",
                    resource_id,
                    grantee_type,
                    grantee_id,
                )

                if existing:
                    grant_id = existing['id']
                    await conn.execute(
                        """UPDATE permission_grants SET role = $1, granted_by = $2, granted_at = now()
                           WHERE id = $3""",
                        role,
                        actor_user_id,
                        grant_id,
                    )
                    action = "role_change"
                else:
                    grant_id = await conn.fetchval(
                        """INSERT INTO permission_grants
                           (resource_id, grantee_type, grantee_id, role, granted_by)
                           VALUES ($1, $2, $3, $4, $5)
                           RETURNING id""",
                        resource_id,
                        grantee_type,
                        grantee_id,
                        role,
                        actor_user_id,
                    )
                    action = "grant"

                # Audit
                await conn.execute(
                    """INSERT INTO permission_audit_log
                       (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                       VALUES ($1, $2, $3, $4, $5, $6)""",
                    actor_user_id,
                    resource_id,
                    grantee_type,
                    grantee_id,
                    role,
                    action,
                )

        # Invalidate cache
        affected_users = await GrantService.expand_to_user_ids(grantee_type, grantee_id)
        workspace_id = await GrantService.get_workspace_root(resource_id)
        await CacheClient.invalidate_users(affected_users, resource_id, workspace_id)

        return grant_id

    @staticmethod
    async def delete_grant(grant_id: UUID, actor_user_id: UUID):
        """Delete a permission grant"""
        grant_row = await DatabasePool.fetchrow(
            "SELECT * FROM permission_grants WHERE id = $1",
            grant_id,
        )
        if not grant_row:
            raise HTTPException(404, "Grant not found")

        # Verify actor can revoke
        actor_role = await Resolver.resolve(actor_user_id, grant_row['resource_id'])
        if actor_role == "manager" and grant_row['role'] in ("admin", "manager"):
            raise HTTPException(403, "Managers cannot revoke admin or manager grants")
        if actor_role not in ("admin", "manager"):
            raise HTTPException(403, "Not authorized to revoke permissions")

        # Delete in transaction
        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "DELETE FROM permission_grants WHERE id = $1",
                    grant_id,
                )

                await conn.execute(
                    """INSERT INTO permission_audit_log
                       (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                       VALUES ($1, $2, $3, $4, $5, 'revoke')""",
                    actor_user_id,
                    grant_row['resource_id'],
                    grant_row['grantee_type'],
                    grant_row['grantee_id'],
                    grant_row['role'],
                )

        # Invalidate cache
        affected_users = await GrantService.expand_to_user_ids(
            grant_row['grantee_type'],
            grant_row['grantee_id']
        )
        workspace_id = await GrantService.get_workspace_root(grant_row['resource_id'])
        await CacheClient.invalidate_users(affected_users, grant_row['resource_id'], workspace_id)
