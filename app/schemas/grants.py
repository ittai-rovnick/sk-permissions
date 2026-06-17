from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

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

class GrantResponse(BaseModel):
    id: UUID
    resource_id: UUID
    grantee_type: str
    grantee_id: UUID
    grantee_name: Optional[str]
    role: str
    granted_by: UUID
    granted_at: datetime
