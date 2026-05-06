from datetime import datetime
from sqlalchemy import String, Integer, DateTime, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    specializations: Mapped[list | None] = mapped_column(JSON)  # list of TicketCategory values
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)

    # Workload stats
    active_ticket_count: Mapped[int] = mapped_column(Integer, default=0)
    total_resolved: Mapped[int] = mapped_column(Integer, default=0)
    avg_resolution_time_minutes: Mapped[float | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
