from typing import Optional

# Role ranking: higher number = more privileged
ROLE_RANK = {
    "viewer": 1,
    "editor": 2,
    "manager": 3,
    "admin": 4,
}

def role_rank(role: Optional[str]) -> int:
    """Get numeric rank of a role"""
    return ROLE_RANK.get(role, 0)

def can_actor_assign(actor_role: Optional[str], target_role: str, target_existing_role: Optional[str] = None) -> bool:
    """
    Check if actor can assign target_role to a grantee.

    - Admin can assign any role
    - Manager can only assign editor/viewer and cannot touch existing admin/manager grants
    - Other roles cannot assign
    """
    if actor_role == "admin":
        return True

    if actor_role == "manager":
        # Manager can only assign editor/viewer
        if target_role not in ("editor", "viewer"):
            return False
        # Manager cannot modify existing admin/manager grants
        if target_existing_role in ("admin", "manager"):
            return False
        return True

    return False

def highest_role(roles: list[str]) -> Optional[str]:
    """Return the highest privilege role from a list"""
    if not roles:
        return None
    return max(roles, key=lambda r: role_rank(r))
