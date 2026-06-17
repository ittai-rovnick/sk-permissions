from fastapi import APIRouter, Query
from uuid import UUID
from typing import Optional
from app.schemas import CreateUserRequest, UserResponse
from app.services import UserService

router = APIRouter()

@router.post("")
async def create_user(req: CreateUserRequest) -> UserResponse:
    """Create a new user (SuperEditor only)"""
    user_id = await UserService.create_user(
        email=req.email,
        display_name=req.display_name,
        entra_oid=req.entra_oid,
        system_role=req.system_role,
    )

    from app.core import DatabasePool
    user = await DatabasePool.fetchrow(
        "SELECT * FROM users WHERE id = $1",
        user_id,
    )

    return UserResponse(
        id=user['id'],
        entra_oid=user['entra_oid'],
        email=user['email'],
        display_name=user['display_name'],
        system_role=user['system_role'],
        created_at=user['created_at'],
    )

@router.get("/{user_id}")
async def get_user(user_id: UUID) -> UserResponse:
    """Get user details"""
    user = await UserService.get_user(user_id)

    return UserResponse(
        id=user['id'],
        entra_oid=user['entra_oid'],
        email=user['email'],
        display_name=user['display_name'],
        system_role=user['system_role'],
        created_at=user['created_at'],
    )

@router.get("")
async def list_users(search: Optional[str] = Query(None)) -> list[UserResponse]:
    """List all users, optionally filtered by name/email"""
    users = await UserService.list_users(search)

    return [
        UserResponse(
            id=user['id'],
            entra_oid=user['entra_oid'],
            email=user['email'],
            display_name=user['display_name'],
            system_role=user['system_role'],
            created_at=user['created_at'],
        )
        for user in users
    ]

@router.patch("/{user_id}")
async def update_user(
    user_id: UUID,
    display_name: Optional[str] = Query(None),
    system_role: Optional[str] = Query(None),
    actor_user_id: Optional[UUID] = Query(None),
) -> UserResponse:
    """Update user (system_role requires SuperEditor)"""
    user = await UserService.update_user(
        user_id,
        display_name=display_name,
        system_role=system_role,
        actor_user_id=actor_user_id,
    )

    return UserResponse(
        id=user['id'],
        entra_oid=user['entra_oid'],
        email=user['email'],
        display_name=user['display_name'],
        system_role=user['system_role'],
        created_at=user['created_at'],
    )

@router.delete("/{user_id}")
async def delete_user(
    user_id: UUID,
    actor_user_id: Optional[UUID] = Query(None),
) -> dict:
    """Delete a user (SuperEditor only)"""
    await UserService.delete_user(user_id, actor_user_id)
    return {"deleted": True}
