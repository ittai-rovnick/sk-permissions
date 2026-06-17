from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from uuid import UUID

# ===== Request Models =====

class CreateResourceRequest(BaseModel):
    type: str  # workspace, folder, map, group, layer
    parent_id: Optional[UUID] = None
    name: str
    actor_user_id: UUID
    is_restricted: Optional[bool] = False

class UpdateResourceRequest(BaseModel):
    name: Optional[str] = None
    actor_user_id: UUID

class MoveResourceRequest(BaseModel):
    new_parent_id: Optional[UUID] = None
    actor_user_id: UUID

class DeleteResourceRequest(BaseModel):
    actor_user_id: UUID

class CreateGrantRequest(BaseModel):
    resource_id: UUID
    grantee_type: str  # user or team
    grantee_id: UUID
    role: str  # admin, manager, editor, viewer
    actor_user_id: UUID

class UpdateGrantRequest(BaseModel):
    role: str
    actor_user_id: UUID

class DeleteGrantRequest(BaseModel):
    actor_user_id: UUID

class RestrictResourceRequest(BaseModel):
    actor_user_id: UUID

class UnrestrictResourceRequest(BaseModel):
    actor_user_id: UUID

class CreateTeamRequest(BaseModel):
    name: str
    source: Optional[str] = "local"  # local or entra
    entra_group_id: Optional[str] = None

class AddTeamMemberRequest(BaseModel):
    user_id: UUID

class RemoveTeamMemberRequest(BaseModel):
    pass

class CreateUserRequest(BaseModel):
    entra_oid: Optional[str] = None
    email: str
    display_name: str
    system_role: Optional[str] = None  # superEditor or superViewer

# ===== Response Models =====

class ResourceResponse(BaseModel):
    id: UUID
    type: str
    parent_id: Optional[UUID]
    name: str
    path: str
    inherits_from_parent: bool
    is_restricted: bool
    created_at: datetime
    updated_at: datetime

class UserResponse(BaseModel):
    id: UUID
    entra_oid: Optional[str]
    email: str
    display_name: str
    system_role: Optional[str]
    created_at: datetime

class TeamResponse(BaseModel):
    id: UUID
    name: str
    source: str
    entra_group_id: Optional[str]
    created_at: datetime

class TeamMemberResponse(BaseModel):
    user_id: UUID
    display_name: str
    email: str

class GrantResponse(BaseModel):
    id: UUID
    resource_id: UUID
    grantee_type: str
    grantee_id: UUID
    grantee_name: Optional[str]
    role: str
    granted_by: UUID
    granted_at: datetime

class PermissionCheckResponse(BaseModel):
    role: Optional[str]
    can_view: bool

class PermissionResolveResponse(BaseModel):
    resource_id: UUID
    role: Optional[str]

class ResolveBulkResponse(BaseModel):
    roles: dict  # { resource_id: role }

class AccessSourceResponse(BaseModel):
    role: str
    via: str  # "team" or "direct"
    name: str
    inherited_from_distance: int

class ExplainAccessResponse(BaseModel):
    effective_role: Optional[str]
    sources: List[AccessSourceResponse]

class AuditLogEntryResponse(BaseModel):
    id: int
    actor_user_id: UUID
    actor_name: str
    resource_id: UUID
    resource_name: str
    grantee_type: str
    grantee_id: UUID
    grantee_name: Optional[str]
    role: Optional[str]
    action: str
    occurred_at: datetime

class TreeNodeResponse(BaseModel):
    id: UUID
    type: str
    name: str
    children: List['TreeNodeResponse'] = []

TreeNodeResponse.model_rebuild()

class VisibleTreeResponse(BaseModel):
    tree: List[TreeNodeResponse]

class ErrorResponse(BaseModel):
    detail: str
    error_code: Optional[str] = None
