from uuid import UUID
from .errors import InvalidRequest

VALID_ROLES = {"admin", "manager", "editor", "viewer"}
VALID_RESOURCE_TYPES = {"workspace", "folder", "map", "group", "layer"}

def validate_uuid(value, field_name: str = "id") -> UUID:
    """Validate UUID format"""
    if not isinstance(value, UUID):
        try:
            return UUID(str(value))
        except (ValueError, AttributeError):
            raise InvalidRequest(f"Invalid {field_name}: not a valid UUID")
    return value

def validate_role(role: str) -> str:
    """Validate permission role"""
    if role not in VALID_ROLES:
        raise InvalidRequest(f"Invalid role '{role}'. Must be one of {VALID_ROLES}")
    return role

def validate_resource_type(resource_type: str) -> str:
    """Validate resource type"""
    if resource_type not in VALID_RESOURCE_TYPES:
        raise InvalidRequest(
            f"Invalid resource type '{resource_type}'. Must be one of {VALID_RESOURCE_TYPES}"
        )
    return resource_type

def validate_parent_child_hierarchy(parent_type: str, child_type: str) -> bool:
    """Validate parent-child relationship"""
    valid_children = {
        None: VALID_RESOURCE_TYPES,
        "workspace": {"folder", "map", "layer"},
        "folder": {"folder", "map", "layer"},
        "map": {"group", "layer"},
        "group": {"layer"},
        "layer": set(),
    }

    if child_type not in valid_children.get(parent_type, set()):
        raise InvalidRequest(f"Cannot create {child_type} under {parent_type}")
    return True
