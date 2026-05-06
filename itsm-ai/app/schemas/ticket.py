from datetime import datetime
from pydantic import BaseModel, EmailStr
from typing import Any

from app.models.ticket import TicketStatus, TicketPriority, TicketCategory


class TicketCreate(BaseModel):
    title: str
    description: str
    reporter_email: EmailStr
    reporter_name: str | None = None
    external_id: str | None = None
    raw_payload: dict[str, Any] | None = None


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    resolution_notes: str | None = None
    assigned_agent_id: int | None = None


class TicketEventOut(BaseModel):
    id: int
    event_type: str
    actor: str
    content: str | None
    event_metadata: dict | None
    created_at: datetime

    class Config:
        from_attributes = True


class TicketOut(BaseModel):
    id: int
    external_id: str | None
    title: str
    description: str
    reporter_email: str
    reporter_name: str | None
    status: TicketStatus
    priority: TicketPriority
    category: TicketCategory
    ai_category: str | None
    ai_confidence: float | None
    ai_priority: str | None
    ai_summary: str | None
    ai_tags: list | None
    resolution_notes: str | None
    matched_kb_article_id: int | None
    assigned_agent_id: int | None
    auto_resolution_attempts: int
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    events: list[TicketEventOut] = []

    class Config:
        from_attributes = True
