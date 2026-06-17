from uuid import UUID
from typing import Optional
from fastapi import HTTPException
from app.core import DatabasePool, CacheClient

class TeamService:
    """Business logic for team management"""

    @staticmethod
    async def create_team(name: str, source: str = "local", entra_group_id: Optional[str] = None) -> UUID:
        """Create a new team"""
        team_id = await DatabasePool.fetchval(
            """INSERT INTO teams (name, source, entra_group_id)
               VALUES ($1, $2, $3)
               RETURNING id""",
            name,
            source,
            entra_group_id,
        )
        return team_id

    @staticmethod
    async def add_member(team_id: UUID, user_id: UUID):
        """Add a user to a team"""
        team = await DatabasePool.fetchrow(
            "SELECT * FROM teams WHERE id = $1",
            team_id,
        )
        if not team:
            raise HTTPException(404, "Team not found")

        if team['source'] == "entra":
            raise HTTPException(400, "Cannot manually add members to Entra-synced teams")

        user = await DatabasePool.fetchrow(
            "SELECT id FROM users WHERE id = $1",
            user_id,
        )
        if not user:
            raise HTTPException(404, "User not found")

        existing = await DatabasePool.fetchrow(
            "SELECT 1 FROM team_members WHERE team_id = $1 AND user_id = $2",
            team_id,
            user_id,
        )
        if existing:
            raise HTTPException(400, "User is already a member of this team")

        await DatabasePool.execute(
            "INSERT INTO team_members (team_id, user_id) VALUES ($1, $2)",
            team_id,
            user_id,
        )

        # Invalidate user's cache
        await CacheClient.invalidate_users({user_id})

    @staticmethod
    async def remove_member(team_id: UUID, user_id: UUID):
        """Remove a user from a team"""
        team = await DatabasePool.fetchrow(
            "SELECT * FROM teams WHERE id = $1",
            team_id,
        )
        if not team:
            raise HTTPException(404, "Team not found")

        if team['source'] == "entra":
            raise HTTPException(400, "Cannot manually remove members from Entra-synced teams")

        await DatabasePool.execute(
            "DELETE FROM team_members WHERE team_id = $1 AND user_id = $2",
            team_id,
            user_id,
        )

        # Invalidate user's cache
        await CacheClient.invalidate_users({user_id})

    @staticmethod
    async def sync_entra_team(team_id: UUID, user_ids: list[UUID]):
        """Sync Entra team membership (called by sync service)"""
        # Get current members
        current = await DatabasePool.fetch(
            "SELECT user_id FROM team_members WHERE team_id = $1",
            team_id,
        )
        current_ids = {row['user_id'] for row in current}

        # Members to add and remove
        to_add = set(user_ids) - current_ids
        to_remove = current_ids - set(user_ids)

        async with DatabasePool.get_pool().acquire() as conn:
            async with conn.transaction():
                # Add new members
                if to_add:
                    for user_id in to_add:
                        await conn.execute(
                            "INSERT INTO team_members (team_id, user_id) VALUES ($1, $2)",
                            team_id,
                            user_id,
                        )

                # Remove old members
                if to_remove:
                    for user_id in to_remove:
                        await conn.execute(
                            "DELETE FROM team_members WHERE team_id = $1 AND user_id = $2",
                            team_id,
                            user_id,
                        )

        # Invalidate all affected users' cache
        affected_users = to_add.union(to_remove)
        if affected_users:
            await CacheClient.invalidate_users(affected_users)
