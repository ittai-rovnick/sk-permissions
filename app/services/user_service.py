from uuid import UUID
from typing import Optional
from app.core import DatabasePool
from app.utils.errors import NotFound, ConflictError, PermissionDenied
from app.utils.validators import validate_role

class UserService:
    """Business logic for user management"""

    @staticmethod
    async def create_user(
        email: str,
        display_name: str,
        entra_oid: Optional[str] = None,
        system_role: Optional[str] = None,
    ) -> UUID:
        """Create a new user"""
        # Check if user already exists by email or entra_oid
        if email:
            existing_email = await DatabasePool.fetchrow(
                "SELECT id FROM users WHERE email = $1",
                email,
            )
            if existing_email:
                raise ConflictError(f"User with email {email} already exists")

        if entra_oid:
            existing_oid = await DatabasePool.fetchrow(
                "SELECT id FROM users WHERE entra_oid = $1",
                entra_oid,
            )
            if existing_oid:
                raise ConflictError(f"User with entra_oid {entra_oid} already exists")

        # Validate system_role if provided
        if system_role and system_role not in ("superEditor", "superViewer"):
            raise ValueError("Invalid system_role")

        user_id = await DatabasePool.fetchval(
            """INSERT INTO users (email, display_name, entra_oid, system_role)
               VALUES ($1, $2, $3, $4)
               RETURNING id""",
            email,
            display_name,
            entra_oid,
            system_role,
        )
        return user_id

    @staticmethod
    async def get_user(user_id: UUID) -> dict:
        """Get user by ID"""
        user = await DatabasePool.fetchrow(
            "SELECT * FROM users WHERE id = $1",
            user_id,
        )
        if not user:
            raise NotFound("User", str(user_id))
        return dict(user)

    @staticmethod
    async def get_user_by_email(email: str) -> dict:
        """Get user by email"""
        user = await DatabasePool.fetchrow(
            "SELECT * FROM users WHERE email = $1",
            email,
        )
        if not user:
            raise NotFound("User", email)
        return dict(user)

    @staticmethod
    async def get_user_by_entra_oid(entra_oid: str) -> Optional[dict]:
        """Get user by Entra OID (returns None if not found)"""
        user = await DatabasePool.fetchrow(
            "SELECT * FROM users WHERE entra_oid = $1",
            entra_oid,
        )
        return dict(user) if user else None

    @staticmethod
    async def update_user(
        user_id: UUID,
        display_name: Optional[str] = None,
        system_role: Optional[str] = None,
        actor_user_id: Optional[UUID] = None,
    ) -> dict:
        """Update user"""
        user = await DatabasePool.fetchrow(
            "SELECT * FROM users WHERE id = $1",
            user_id,
        )
        if not user:
            raise NotFound("User", str(user_id))

        # Only SuperEditor can update system roles
        if system_role:
            if actor_user_id:
                actor = await DatabasePool.fetchrow(
                    "SELECT system_role FROM users WHERE id = $1",
                    actor_user_id,
                )
                if not actor or actor['system_role'] != "superEditor":
                    raise PermissionDenied("Only SuperEditor can update system roles")

            if system_role not in ("superEditor", "superViewer", None):
                raise ValueError("Invalid system_role")

        updated = await DatabasePool.fetchrow(
            """UPDATE users
               SET display_name = COALESCE($1, display_name),
                   system_role = COALESCE($2, system_role)
               WHERE id = $3
               RETURNING *""",
            display_name,
            system_role,
            user_id,
        )
        return dict(updated)

    @staticmethod
    async def list_users(search: Optional[str] = None) -> list[dict]:
        """List all users, optionally filtered by name/email"""
        if search:
            rows = await DatabasePool.fetch(
                """SELECT * FROM users
                   WHERE display_name ILIKE $1 OR email ILIKE $1
                   ORDER BY display_name""",
                f"%{search}%",
            )
        else:
            rows = await DatabasePool.fetch(
                "SELECT * FROM users ORDER BY display_name"
            )
        return [dict(row) for row in rows]

    @staticmethod
    async def delete_user(user_id: UUID, actor_user_id: Optional[UUID] = None):
        """Delete user (only SuperEditor)"""
        if actor_user_id:
            actor = await DatabasePool.fetchrow(
                "SELECT system_role FROM users WHERE id = $1",
                actor_user_id,
            )
            if not actor or actor['system_role'] != "superEditor":
                raise PermissionDenied("Only SuperEditor can delete users")

        user = await DatabasePool.fetchrow(
            "SELECT id FROM users WHERE id = $1",
            user_id,
        )
        if not user:
            raise NotFound("User", str(user_id))

        # Delete will cascade to team_members and permission_grants
        await DatabasePool.execute(
            "DELETE FROM users WHERE id = $1",
            user_id,
        )

    @staticmethod
    async def sync_entra_user(
        entra_oid: str,
        email: str,
        display_name: str,
        system_role: Optional[str] = None,
    ) -> UUID:
        """Sync or create user from Entra (idempotent)"""
        existing = await UserService.get_user_by_entra_oid(entra_oid)

        if existing:
            # Update if changed
            await UserService.update_user(
                existing['id'],
                display_name=display_name,
            )
            return existing['id']
        else:
            # Create new
            return await UserService.create_user(
                email=email,
                display_name=display_name,
                entra_oid=entra_oid,
                system_role=system_role,
            )
