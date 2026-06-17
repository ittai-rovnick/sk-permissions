from fastapi import APIRouter, HTTPException, Query
from uuid import UUID
from typing import Optional
from models import (
    CreateTeamRequest,
    TeamResponse,
    TeamMemberResponse,
    AddTeamMemberRequest,
)
from db import DatabasePool
from cache import CacheClient

router = APIRouter()

@router.post("")
async def create_team(req: CreateTeamRequest) -> TeamResponse:
    """Create a new team"""
    team_id = await DatabasePool.fetchval(
        """INSERT INTO teams (name, source, entra_group_id)
           VALUES ($1, $2, $3)
           RETURNING id""",
        req.name,
        req.source or "local",
        req.entra_group_id,
    )

    team = await DatabasePool.fetchrow(
        "SELECT * FROM teams WHERE id = $1",
        team_id,
    )

    return TeamResponse(
        id=team['id'],
        name=team['name'],
        source=team['source'],
        entra_group_id=team['entra_group_id'],
        created_at=team['created_at'],
    )

@router.get("")
async def list_teams(query: Optional[str] = Query(None)) -> list[TeamResponse]:
    """List all teams, optionally filtered by name"""
    if query:
        rows = await DatabasePool.fetch(
            "SELECT * FROM teams WHERE name ILIKE $1 ORDER BY name",
            f"%{query}%",
        )
    else:
        rows = await DatabasePool.fetch("SELECT * FROM teams ORDER BY name")

    return [
        TeamResponse(
            id=row['id'],
            name=row['name'],
            source=row['source'],
            entra_group_id=row['entra_group_id'],
            created_at=row['created_at'],
        )
        for row in rows
    ]

@router.post("/{team_id}/members")
async def add_team_member(
    team_id: UUID,
    req: AddTeamMemberRequest,
) -> dict:
    """Add a member to a team"""
    # Verify team exists
    team = await DatabasePool.fetchrow(
        "SELECT * FROM teams WHERE id = $1",
        team_id,
    )
    if not team:
        raise HTTPException(404, "Team not found")

    if team['source'] == "entra":
        raise HTTPException(400, "Cannot manually add members to Entra-synced teams")

    # Verify user exists
    user = await DatabasePool.fetchrow(
        "SELECT id FROM users WHERE id = $1",
        req.user_id,
    )
    if not user:
        raise HTTPException(404, "User not found")

    # Check if already a member
    existing = await DatabasePool.fetchrow(
        "SELECT 1 FROM team_members WHERE team_id = $1 AND user_id = $2",
        team_id,
        req.user_id,
    )
    if existing:
        raise HTTPException(400, "User is already a member of this team")

    # Add member
    await DatabasePool.execute(
        "INSERT INTO team_members (team_id, user_id) VALUES ($1, $2)",
        team_id,
        req.user_id,
    )

    # Invalidate user's cache
    await CacheClient.invalidate_users({req.user_id})

    return {"added": True}

@router.delete("/{team_id}/members/{user_id}")
async def remove_team_member(team_id: UUID, user_id: UUID) -> dict:
    """Remove a member from a team"""
    # Verify team exists
    team = await DatabasePool.fetchrow(
        "SELECT * FROM teams WHERE id = $1",
        team_id,
    )
    if not team:
        raise HTTPException(404, "Team not found")

    if team['source'] == "entra":
        raise HTTPException(400, "Cannot manually remove members from Entra-synced teams")

    # Remove member
    result = await DatabasePool.execute(
        "DELETE FROM team_members WHERE team_id = $1 AND user_id = $2",
        team_id,
        user_id,
    )

    # Invalidate user's cache
    await CacheClient.invalidate_users({user_id})

    return {"removed": True}

@router.get("/{team_id}/members")
async def list_team_members(team_id: UUID) -> list[TeamMemberResponse]:
    """List all members of a team"""
    rows = await DatabasePool.fetch(
        """SELECT u.id, u.display_name, u.email
           FROM team_members tm
           JOIN users u ON tm.user_id = u.id
           WHERE tm.team_id = $1
           ORDER BY u.display_name""",
        team_id,
    )

    return [
        TeamMemberResponse(
            user_id=row['id'],
            display_name=row['display_name'],
            email=row['email'],
        )
        for row in rows
    ]

@router.get("/{team_id}/resources")
async def list_team_resources(team_id: UUID) -> list[dict]:
    """List all resources a team has access to"""
    rows = await DatabasePool.fetch(
        """SELECT DISTINCT r.id, r.type, r.name, pg.role
           FROM permission_grants pg
           JOIN resources r ON pg.resource_id = r.id
           WHERE pg.grantee_type = 'team' AND pg.grantee_id = $1
           ORDER BY r.name""",
        team_id,
    )

    return [
        {
            "id": str(row['id']),
            "type": row['type'],
            "name": row['name'],
            "role": row['role'],
        }
        for row in rows
    ]
