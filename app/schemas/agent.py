from datetime import datetime
from pydantic import BaseModel, EmailStr


class AgentCreate(BaseModel):
    name: str
    email: EmailStr
    specializations: list[str] | None = None


class AgentUpdate(BaseModel):
    name: str | None = None
    specializations: list[str] | None = None
    is_available: bool | None = None


class AgentOut(BaseModel):
    id: int
    name: str
    email: str
    specializations: list | None
    is_available: bool
    active_ticket_count: int
    total_resolved: int
    avg_resolution_time_minutes: float | None
    created_at: datetime

    class Config:
        from_attributes = True
