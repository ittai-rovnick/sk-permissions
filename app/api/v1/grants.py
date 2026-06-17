from fastapi import APIRouter, HTTPException, Query
from uuid import UUID
from app.schemas import (
    CreateGrantRequest,
    GrantResponse,
)
from app.services import GrantService
from app.core import DatabasePool

router = APIRouter()

@router.post("")
async def create_grant(req: CreateGrantRequest) -> GrantResponse:
    """Create or update a permission grant"""
    grant_id = await GrantService.create_or_update_grant(
        req.resource_id,
        req.grantee_type,
        req.grantee_id,
        req.role,
        req.actor_user_id,
    )

    grant_row = await DatabasePool.fetchrow(
        "SELECT * FROM permission_grants WHERE id = $1",
        grant_id,
    )

    # Get grantee name
    if grant_row['grantee_type'] == "user":
        grantee_row = await DatabasePool.fetchrow(
            "SELECT display_name FROM users WHERE id = $1",
            grant_row['grantee_id'],
        )
        grantee_name = grantee_row['display_name'] if grantee_row else None
    else:
        grantee_row = await DatabasePool.fetchrow(
            "SELECT name FROM teams WHERE id = $1",
            grant_row['grantee_id'],
        )
        grantee_name = grantee_row['name'] if grantee_row else None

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
    await GrantService.delete_grant(grant_id, actor_user_id)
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
