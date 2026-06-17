from fastapi import APIRouter, HTTPException, Query
from uuid import UUID
from app.schemas import (
    CreateResourceRequest,
    UpdateResourceRequest,
    MoveResourceRequest,
    ResourceResponse,
    GrantResponse,
)
from app.services import ResourceService
from app.core import DatabasePool

router = APIRouter()

@router.post("")
async def create_resource(req: CreateResourceRequest) -> ResourceResponse:
    """Create a new resource"""
    resource_id = await ResourceService.create_resource(
        req.type,
        req.name,
        req.parent_id,
        req.actor_user_id,
        req.is_restricted,
    )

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

    from app.services import Resolver
    actor_role = await Resolver.resolve(req.actor_user_id, resource_id)
    if actor_role != "admin":
        raise HTTPException(403, "Must be Admin to update resource")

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
    """Move a resource to a new parent"""
    await ResourceService.move_resource(resource_id, req.new_parent_id, req.actor_user_id)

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

@router.delete("/{resource_id}")
async def delete_resource(
    resource_id: UUID,
    actor_user_id: UUID = Query(...),
) -> dict:
    """Delete a resource"""
    await ResourceService.delete_resource(resource_id, actor_user_id)
    return {"deleted": True}

@router.post("/{resource_id}/restrict")
async def restrict_resource(
    resource_id: UUID,
    actor_user_id: UUID = Query(...),
) -> ResourceResponse:
    """Mark a resource as restricted"""
    await ResourceService.restrict_resource(resource_id, actor_user_id)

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

@router.post("/{resource_id}/unrestrict")
async def unrestrict_resource(
    resource_id: UUID,
    actor_user_id: UUID = Query(...),
) -> ResourceResponse:
    """Remove restricted flag from a resource"""
    await ResourceService.unrestrict_resource(resource_id, actor_user_id)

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
