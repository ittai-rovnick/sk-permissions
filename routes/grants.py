from fastapi import APIRouter, HTTPException, Query
from uuid import UUID
from models import (
    CreateGrantRequest,
    UpdateGrantRequest,
    DeleteGrantRequest,
    GrantResponse,
)
from resolver import Resolver
from authz import can_actor_assign
from db import DatabasePool
from cache import CacheClient

router = APIRouter()

async def expand_to_user_ids(grantee_type: str, grantee_id: UUID) -> set[UUID]:
    """Get all user IDs affected by a grant change"""
    if grantee_type == "user":
        return {grantee_id}

    # Team: get all members
    rows = await DatabasePool.fetch(
        "SELECT user_id FROM team_members WHERE team_id = $1",
        grantee_id,
    )
    return {row['user_id'] for row in rows}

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

@router.post("")
async def create_grant(req: CreateGrantRequest) -> GrantResponse:
    """
    Create or update a permission grant.
    """
    # Verify actor can assign this role
    actor_role = await Resolver.resolve(req.actor_user_id, req.resource_id)
    existing_grant = await DatabasePool.fetchrow(
        """SELECT role FROM permission_grants
           WHERE resource_id = $1 AND grantee_type = $2 AND grantee_id = $3""",
        req.resource_id,
        req.grantee_type,
        req.grantee_id,
    )
    existing_role = existing_grant['role'] if existing_grant else None

    if not can_actor_assign(actor_role, req.role, existing_role):
        raise HTTPException(403, "Not authorized to assign this role")

    # Verify resource exists
    resource = await DatabasePool.fetchrow(
        "SELECT id FROM resources WHERE id = $1",
        req.resource_id,
    )
    if not resource:
        raise HTTPException(404, "Resource not found")

    # Verify grantee exists
    if req.grantee_type == "user":
        grantee = await DatabasePool.fetchrow(
            "SELECT id FROM users WHERE id = $1",
            req.grantee_id,
        )
        grantee_name = None
        if grantee:
            user_row = await DatabasePool.fetchrow(
                "SELECT display_name FROM users WHERE id = $1",
                req.grantee_id,
            )
            grantee_name = user_row['display_name'] if user_row else None
    else:
        grantee = await DatabasePool.fetchrow(
            "SELECT id, name FROM teams WHERE id = $1",
            req.grantee_id,
        )
        grantee_name = grantee['name'] if grantee else None

    if not grantee:
        raise HTTPException(404, f"{req.grantee_type} not found")

    # Upsert grant in transaction
    async with DatabasePool.get_pool().acquire() as conn:
        async with conn.transaction():
            # Check again inside transaction for race condition
            existing = await conn.fetchrow(
                """SELECT id FROM permission_grants
                   WHERE resource_id = $1 AND grantee_type = $2 AND grantee_id = $3""",
                req.resource_id,
                req.grantee_type,
                req.grantee_id,
            )

            if existing:
                grant_id = existing['id']
                await conn.execute(
                    """UPDATE permission_grants SET role = $1, granted_by = $2, granted_at = now()
                       WHERE id = $3""",
                    req.role,
                    req.actor_user_id,
                    grant_id,
                )
                action = "role_change"
            else:
                grant_id = await conn.fetchval(
                    """INSERT INTO permission_grants
                       (resource_id, grantee_type, grantee_id, role, granted_by)
                       VALUES ($1, $2, $3, $4, $5)
                       RETURNING id""",
                    req.resource_id,
                    req.grantee_type,
                    req.grantee_id,
                    req.role,
                    req.actor_user_id,
                )
                action = "grant"

            # Audit log
            await conn.execute(
                """INSERT INTO permission_audit_log
                   (actor_user_id, resource_id, grantee_type, grantee_id, role, action)
                   VALUES ($1, $2, $3, $4, $5, $6)""",
                req.actor_user_id,
                req.resource_id,
                req.grantee_type,
                req.grantee_id,
                req.role,
                action,
            )

    # Invalidate affected users' cache
    affected_users = await expand_to_user_ids(req.grantee_type, req.grantee_id)
    workspace_id = await get_workspace_root(req.resource_id)
    await CacheClient.invalidate_users(affected_users, req.resource_id, workspace_id)

    # Fetch the created grant
    grant_row = await DatabasePool.fetchrow(
        "SELECT * FROM permission_grants WHERE id = $1",
        grant_id,
    )

    return GrantResponse(
        id=grant_row['id'],
        resource_id=grant_row['resource_id'],
        grantee_type=grant_row['grantee_type'],
        grantee_id=grant_row['grantee_id'],
        grantee_name=grantee_name,
        role=grant_row['role'],
        granted_by=grant_row['granted_by'],
        granted_at=grant_row['granted_at'],
    )

@router.delete("/{grant_id}")
async def delete_grant(
    grant_id: UUID,
    actor_user_id: UUID = Query(...),
) -> dict:
    """Delete a permission grant"""
    # Fetch grant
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

            # Audit log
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

    # Invalidate affected users' cache
    affected_users = await expand_to_user_ids(grant_row['grantee_type'], grant_row['grantee_id'])
    workspace_id = await get_workspace_root(grant_row['resource_id'])
    await CacheClient.invalidate_users(affected_users, grant_row['resource_id'], workspace_id)

    return {"deleted": True}

@router.get("/resource/{resource_id}")
async def list_grants(resource_id: UUID) -> list[GrantResponse]:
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
