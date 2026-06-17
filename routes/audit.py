from fastapi import APIRouter, Query
from uuid import UUID
from typing import Optional
from datetime import datetime
from models import AuditLogEntryResponse
from db import DatabasePool

router = APIRouter()

@router.get("/resource/{resource_id}")
async def list_resource_audit(
    resource_id: UUID,
    from_date: Optional[datetime] = Query(None),
    to_date: Optional[datetime] = Query(None),
    actor_user_id: Optional[UUID] = Query(None),
) -> list[AuditLogEntryResponse]:
    """
    List audit log entries for a resource.
    Optionally filtered by date range or actor.
    """
    query = """
        SELECT pal.*, u.display_name as actor_name, r.name as resource_name,
               CASE WHEN pg.grantee_type='team' THEN t.name ELSE gu.display_name END as grantee_name
        FROM permission_audit_log pal
        JOIN users u ON pal.actor_user_id = u.id
        JOIN resources r ON pal.resource_id = r.id
        LEFT JOIN users gu ON pal.grantee_type='user' AND pal.grantee_id = gu.id
        LEFT JOIN teams t ON pal.grantee_type='team' AND pal.grantee_id = t.id
        WHERE pal.resource_id = $1
    """
    params = [resource_id]
    param_count = 2

    if from_date:
        query += f" AND pal.occurred_at >= ${param_count}"
        params.append(from_date)
        param_count += 1

    if to_date:
        query += f" AND pal.occurred_at <= ${param_count}"
        params.append(to_date)
        param_count += 1

    if actor_user_id:
        query += f" AND pal.actor_user_id = ${param_count}"
        params.append(actor_user_id)
        param_count += 1

    query += " ORDER BY pal.occurred_at DESC"

    rows = await DatabasePool.fetch(query, *params)

    return [
        AuditLogEntryResponse(
            id=row['id'],
            actor_user_id=row['actor_user_id'],
            actor_name=row['actor_name'],
            resource_id=row['resource_id'],
            resource_name=row['resource_name'],
            grantee_type=row['grantee_type'],
            grantee_id=row['grantee_id'],
            grantee_name=row['grantee_name'],
            role=row['role'],
            action=row['action'],
            occurred_at=row['occurred_at'],
        )
        for row in rows
    ]

@router.get("/actor/{actor_user_id}")
async def list_actor_audit(
    actor_user_id: UUID,
    from_date: Optional[datetime] = Query(None),
    to_date: Optional[datetime] = Query(None),
) -> list[AuditLogEntryResponse]:
    """
    List all audit log entries made by a specific actor.
    """
    query = """
        SELECT pal.*, u.display_name as actor_name, r.name as resource_name,
               CASE WHEN pg.grantee_type='team' THEN t.name ELSE gu.display_name END as grantee_name
        FROM permission_audit_log pal
        JOIN users u ON pal.actor_user_id = u.id
        JOIN resources r ON pal.resource_id = r.id
        LEFT JOIN users gu ON pal.grantee_type='user' AND pal.grantee_id = gu.id
        LEFT JOIN teams t ON pal.grantee_type='team' AND pal.grantee_id = t.id
        WHERE pal.actor_user_id = $1
    """
    params = [actor_user_id]
    param_count = 2

    if from_date:
        query += f" AND pal.occurred_at >= ${param_count}"
        params.append(from_date)
        param_count += 1

    if to_date:
        query += f" AND pal.occurred_at <= ${param_count}"
        params.append(to_date)
        param_count += 1

    query += " ORDER BY pal.occurred_at DESC"

    rows = await DatabasePool.fetch(query, *params)

    return [
        AuditLogEntryResponse(
            id=row['id'],
            actor_user_id=row['actor_user_id'],
            actor_name=row['actor_name'],
            resource_id=row['resource_id'],
            resource_name=row['resource_name'],
            grantee_type=row['grantee_type'],
            grantee_id=row['grantee_id'],
            grantee_name=row['grantee_name'],
            role=row['role'],
            action=row['action'],
            occurred_at=row['occurred_at'],
        )
        for row in rows
    ]
