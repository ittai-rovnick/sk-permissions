# This module exports all route modules
from . import permissions, grants, resources, teams, audit

__all__ = ["permissions", "grants", "resources", "teams", "audit"]
