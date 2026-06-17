from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

class CreateUserRequest(BaseModel):
    entra_oid: Optional[str] = None
    email: str
    display_name: str
    system_role: Optional[str] = None  # superEditor or superViewer

class UserResponse(BaseModel):
    id: UUID
    entra_oid: Optional[str]
    email: str
    display_name: str
    system_role: Optional[str]
    created_at: datetime
