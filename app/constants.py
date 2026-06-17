"""Application constants and enumerations"""

# Resource types
RESOURCE_TYPES = {
    "workspace",
    "folder",
    "map",
    "group",
    "layer",
}

# Valid roles
ROLES = {
    "admin",
    "manager",
    "editor",
    "viewer",
}

# System roles
SYSTEM_ROLES = {
    "superEditor",
    "superViewer",
}

# Role hierarchy (higher = more privileged)
ROLE_RANK = {
    "viewer": 1,
    "editor": 2,
    "manager": 3,
    "admin": 4,
}

# Valid parent-child relationships
VALID_CHILDREN = {
    None: RESOURCE_TYPES,
    "workspace": {"folder", "map", "layer"},
    "folder": {"folder", "map", "layer"},
    "map": {"group", "layer"},
    "group": {"layer"},
    "layer": set(),
}

# Cache settings
CACHE_DEFAULTS = {
    "PERMISSION_TTL": 300,  # 5 minutes
    "VISIBLE_SET_TTL": 600,  # 10 minutes
}

# Audit actions
AUDIT_ACTIONS = {
    "grant",
    "revoke",
    "role_change",
    "restrict",
    "unrestrict",
}
