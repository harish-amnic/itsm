import enum
from datetime import datetime
from sqlalchemy import String, Text, Float, Integer, DateTime, ForeignKey, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class TicketStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    AWAITING_INFO = "awaiting_info"
    ESCALATED = "escalated"
    AUTO_RESOLVED = "auto_resolved"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TicketPriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketCategory(str, enum.Enum):
    PASSWORD_RESET = "password_reset"
    ACCESS_REQUEST = "access_request"
    SOFTWARE_INSTALL = "software_install"
    VPN_ISSUE = "vpn_issue"
    HARDWARE = "hardware"
    NETWORK = "network"
    EMAIL = "email"
    INFRA_ALERT = "infra_alert"
    GENERAL = "general"
    UNKNOWN = "unknown"


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_id: Mapped[str | None] = mapped_column(String(100), unique=True, index=True)

    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text)
    reporter_email: Mapped[str] = mapped_column(String(255), index=True)
    reporter_name: Mapped[str | None] = mapped_column(String(255))

    status: Mapped[TicketStatus] = mapped_column(SAEnum(TicketStatus), default=TicketStatus.OPEN, index=True)
    priority: Mapped[TicketPriority] = mapped_column(SAEnum(TicketPriority), default=TicketPriority.MEDIUM)
    category: Mapped[TicketCategory] = mapped_column(SAEnum(TicketCategory), default=TicketCategory.UNKNOWN)

    # AI classification
    ai_category: Mapped[str | None] = mapped_column(String(100), index=True)
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    ai_priority: Mapped[str | None] = mapped_column(String(50))
    ai_summary: Mapped[str | None] = mapped_column(Text)
    ai_tags: Mapped[list | None] = mapped_column(JSON)

    # Resolution
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    matched_kb_article_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("kb_articles.id"), nullable=True)
    assigned_agent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("agents.id"), nullable=True)
    auto_resolution_attempts: Mapped[int] = mapped_column(Integer, default=0)

    # Metadata
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    events: Mapped[list["TicketEvent"]] = relationship("TicketEvent", back_populates="ticket")


class TicketEvent(Base):
    __tablename__ = "ticket_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ticket_id: Mapped[int] = mapped_column(Integer, ForeignKey("tickets.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(100))
    actor: Mapped[str] = mapped_column(String(100))  # "ai", "agent:<id>", "system"
    content: Mapped[str | None] = mapped_column(Text)
    event_metadata: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    ticket: Mapped["Ticket"] = relationship("Ticket", back_populates="events")
