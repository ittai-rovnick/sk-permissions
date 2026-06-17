from typing import Optional

class AuthorizationService:
    """Authorization and permission checks"""

    ROLE_RANK = {
        "viewer": 1,
        "editor": 2,
        "manager": 3,
        "admin": 4,
    }

    @staticmethod
    def role_rank(role: Optional[str]) -> int:
        """Get numeric rank of a role"""
        return AuthorizationService.ROLE_RANK.get(role, 0)

    @staticmethod
    def can_actor_assign(
        actor_role: Optional[str],
        target_role: str,
        target_existing_role: Optional[str] = None,
    ) -> bool:
        """
        Check if actor can assign target_role to a grantee.

        - Admin can assign any role
        - Manager can only assign editor/viewer and cannot touch existing admin/manager
        - Other roles cannot assign
        """
        if actor_role == "admin":
            return True

        if actor_role == "manager":
            # Can only assign editor/viewer
            if target_role not in ("editor", "viewer"):
                return False
            # Cannot modify existing admin/manager grants
            if target_existing_role in ("admin", "manager"):
                return False
            return True

        return False

    @staticmethod
    def highest_role(roles: list[str]) -> Optional[str]:
        """Return the highest privilege role from a list"""
        if not roles:
            return None
        return max(roles, key=lambda r: AuthorizationService.role_rank(r))

    @staticmethod
    def can_assign_role_over_actor(actor_rank: int, target_rank: int) -> bool:
        """Check if actor can assign a role they don't outrank"""
        return actor_rank >= target_rank
