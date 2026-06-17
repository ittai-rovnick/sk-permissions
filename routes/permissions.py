from fastapi import APIRouter, HTTPException, Query
from uuid import UUID
from typing import List, Optional
from models import (
    PermissionCheckResponse,
    ResolveBulkResponse,
    VisibleTreeResponse,
    ExplainAccessResponse,
)
from resolver import Resolver
from db import DatabasePool

router = APIRouter()

@router.get("/check")
async def check_permission(
    subject_user_id: UUID = Query(...),
    resource_id: UUID = Query(...),
) -> PermissionCheckResponse:
    """
    Check if a user has access to a resource.
    Returns the role and whether they can view it.
    """
    role = await Resolver.resolve(subject_user_id, resource_id)
    visible_ids = await Resolver.get_visible_resources(subject_user_id)

    return PermissionCheckResponse(
        role=role,
        can_view=resource_id in visible_ids,
    )

@router.post("/resolve-bulk")
async def resolve_bulk(
    subject_user_id: UUID = Query(...),
    resource_ids: List[UUID] = Query(...),
) -> ResolveBulkResponse:
    """
    Resolve roles for a user across multiple resources.
    """
    roles = await Resolver.resolve_bulk(subject_user_id, resource_ids)

    return ResolveBulkResponse(
        roles={str(rid): role for rid, role in roles.items()}
    )

@router.get("/visible-tree")
async def get_visible_tree(
    subject_user_id: UUID = Query(...),
    root_resource_id: Optional[UUID] = Query(None),
) -> VisibleTreeResponse:
    """
    Get the filtered tree of visible resources for a user.
    Optionally filtered to a specific root.
    """
    tree = await Resolver.build_visible_tree(subject_user_id, root_resource_id)
    return VisibleTreeResponse(tree=tree["tree"])

@router.get("/explain")
async def explain_access(
    subject_user_id: UUID = Query(...),
    resource_id: UUID = Query(...),
) -> ExplainAccessResponse:
    """
    Explain why a user has their effective access on a resource.
    Shows the effective role and all contributing sources.
    """
    explanation = await Resolver.explain_access(subject_user_id, resource_id)
    return ExplainAccessResponse(
        effective_role=explanation["effective_role"],
        sources=explanation["sources"],
    )

@router.get("/lookup")
async def lookup_access(
    actor_user_id: UUID = Query(...),
    resource_id: UUID = Query(...),
    subject_user_id: Optional[UUID] = Query(None),
    subject_team_id: Optional[UUID] = Query(None),
) -> ExplainAccessResponse:
    """
    Manager/Admin lookup: check another user's or team's access.
    Actor must be Manager+ on the resource.
    """
    if not subject_user_id and not subject_team_id:
        raise HTTPException(400, "Must provide subject_user_id or subject_team_id")

    # Verify actor is Manager+ on the resource
    actor_role = await Resolver.resolve(actor_user_id, resource_id)
    if actor_role not in ("admin", "manager"):
        raise HTTPException(403, "Only Managers and Admins can look up access")

    if subject_user_id:
        explanation = await Resolver.explain_access(subject_user_id, resource_id)
    else:
        # For team, show the team's grant on this resource
        grant_row = await DatabasePool.fetchrow(
            """SELECT pg.role, t.name
               FROM permission_grants pg
               JOIN teams t ON t.id = pg.grantee_id
               WHERE pg.resource_id = $1 AND pg.grantee_id = $2
               AND pg.grantee_type = 'team'""",
            resource_id,
            subject_team_id,
        )

        if not grant_row:
            explanation = {"effective_role": None, "sources": []}
        else:
            explanation = {
                "effective_role": grant_row['role'],
                "sources": [
                    {
                        "role": grant_row['role'],
                        "via": "team",
                        "name": grant_row['name'],
                        "inherited_from_distance": 0,
                    }
                ],
            }

    return ExplainAccessResponse(
        effective_role=explanation["effective_role"],
        sources=explanation["sources"],
    )
