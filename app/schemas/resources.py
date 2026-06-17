from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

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

class RestrictResourceRequest(BaseModel):
    actor_user_id: UUID

class UnrestrictResourceRequest(BaseModel):
    actor_user_id: UUID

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
