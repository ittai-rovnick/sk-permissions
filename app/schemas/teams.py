from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

class CreateTeamRequest(BaseModel):
    name: str
    source: Optional[str] = "local"  # local or entra
    entra_group_id: Optional[str] = None

class AddTeamMemberRequest(BaseModel):
    user_id: UUID

class RemoveTeamMemberRequest(BaseModel):
    pass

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
