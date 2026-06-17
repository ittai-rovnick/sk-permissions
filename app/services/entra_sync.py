"""
Entra ID sync service for user and team synchronization.

This service syncs Microsoft Entra ID identities into the permission system.
Can be run on a schedule (e.g., via APScheduler or a cron job).

Implementation notes:
- User sync: Pulls users from Entra and creates/updates them locally
- Team sync: Pulls groups from Entra and syncs membership
- Handles both creates and updates (idempotent)
- No deletions (users/teams only marked as inactive if needed)
"""

from typing import Optional, List
from uuid import UUID
from app.core import DatabasePool
from app.core.logging import get_logger
from .user_service import UserService
from .team_service import TeamService

logger = get_logger(__name__)

class EntaraSyncService:
    """Service for syncing Entra ID users and teams"""

    @staticmethod
    async def sync_entra_users(users_from_entra: List[dict]) -> dict:
        """
        Sync users from Entra.

        Expected input format:
        [
            {
                "id": "entra-oid",
                "userPrincipalName": "user@company.com",
                "displayName": "User Name",
                "mail": "user@company.com",
            }
        ]
        """
        results = {
            "created": 0,
            "updated": 0,
            "failed": 0,
            "errors": [],
        }

        for entra_user in users_from_entra:
            try:
                entra_oid = entra_user.get("id")
                email = entra_user.get("mail") or entra_user.get("userPrincipalName")
                display_name = entra_user.get("displayName", email)

                if not entra_oid or not email:
                    logger.warning(f"Skipping Entra user with missing id or email: {entra_user}")
                    continue

                existing = await UserService.get_user_by_entra_oid(entra_oid)
                if existing:
                    # Update
                    await UserService.update_user(
                        existing['id'],
                        display_name=display_name,
                    )
                    results["updated"] += 1
                    logger.info(f"Updated Entra user: {email}")
                else:
                    # Create
                    await UserService.create_user(
                        email=email,
                        display_name=display_name,
                        entra_oid=entra_oid,
                    )
                    results["created"] += 1
                    logger.info(f"Created Entra user: {email}")

            except Exception as e:
                results["failed"] += 1
                results["errors"].append(f"Failed to sync {entra_user.get('id', 'unknown')}: {str(e)}")
                logger.error(f"Error syncing Entra user: {e}")

        return results

    @staticmethod
    async def sync_entra_groups(groups_from_entra: List[dict]) -> dict:
        """
        Sync groups from Entra.

        Expected input format:
        [
            {
                "id": "group-id",
                "displayName": "Group Name",
                "members": ["user-id-1", "user-id-2"],
            }
        ]
        """
        results = {
            "created": 0,
            "updated": 0,
            "failed": 0,
            "errors": [],
        }

        for entra_group in groups_from_entra:
            try:
                group_id = entra_group.get("id")
                group_name = entra_group.get("displayName")
                member_ids = entra_group.get("members", [])

                if not group_id or not group_name:
                    logger.warning(f"Skipping Entra group with missing id or name: {entra_group}")
                    continue

                # Find or create team
                existing_team = await DatabasePool.fetchrow(
                    "SELECT id FROM teams WHERE entra_group_id = $1",
                    group_id,
                )

                if existing_team:
                    team_id = existing_team['id']
                    results["updated"] += 1
                    logger.info(f"Found existing Entra group: {group_name}")
                else:
                    team_id = await TeamService.create_team(
                        name=group_name,
                        source="entra",
                        entra_group_id=group_id,
                    )
                    results["created"] += 1
                    logger.info(f"Created Entra group: {group_name}")

                # Sync membership
                # Convert Entra OIDs to user IDs
                user_ids = []
                for entra_oid in member_ids:
                    user = await UserService.get_user_by_entra_oid(entra_oid)
                    if user:
                        user_ids.append(user['id'])
                    else:
                        logger.warning(f"Entra user {entra_oid} not found in system")

                await TeamService.sync_entra_team(team_id, user_ids)
                logger.info(f"Synced {len(user_ids)} members for group: {group_name}")

            except Exception as e:
                results["failed"] += 1
                results["errors"].append(f"Failed to sync {entra_group.get('id', 'unknown')}: {str(e)}")
                logger.error(f"Error syncing Entra group: {e}")

        return results

    @staticmethod
    async def full_entra_sync(users_from_entra: List[dict], groups_from_entra: List[dict]) -> dict:
        """Perform full Entra sync (users and groups)"""
        logger.info("Starting Entra sync...")

        user_results = await EntaraSyncService.sync_entra_users(users_from_entra)
        group_results = await EntaraSyncService.sync_entra_groups(groups_from_entra)

        logger.info(
            f"Entra sync complete - Users: {user_results['created']} created, "
            f"{user_results['updated']} updated - "
            f"Groups: {group_results['created']} created, "
            f"{group_results['updated']} updated"
        )

        return {
            "users": user_results,
            "groups": group_results,
        }
