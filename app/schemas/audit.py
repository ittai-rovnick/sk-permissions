from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID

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
