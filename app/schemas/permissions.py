from pydantic import BaseModel
from typing import Optional, List

class AccessSourceResponse(BaseModel):
    role: str
    via: str  # "team" or "direct"
    name: str
    inherited_from_distance: int

class PermissionCheckResponse(BaseModel):
    role: Optional[str]
    can_view: bool

class PermissionResolveResponse(BaseModel):
    resource_id: str
    role: Optional[str]

class ResolveBulkResponse(BaseModel):
    roles: dict  # { resource_id: role }

class ExplainAccessResponse(BaseModel):
    effective_role: Optional[str]
    sources: List[AccessSourceResponse]

class TreeNodeResponse(BaseModel):
    id: str
    type: str
    name: str
    children: List['TreeNodeResponse'] = []

TreeNodeResponse.model_rebuild()

class VisibleTreeResponse(BaseModel):
    tree: List[TreeNodeResponse]
