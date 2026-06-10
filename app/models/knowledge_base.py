from datetime import datetime
from sqlalchemy import String, Text, Float, Integer, DateTime, JSON, Boolean, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class KBArticle(Base):
    __tablename__ = "kb_articles"
    __table_args__ = (
        # Composite index for the two most common query patterns
        Index("ix_kb_articles_category_active", "category", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    category: Mapped[str] = mapped_column(String(100), index=True)
    tags: Mapped[list | None] = mapped_column(JSON)

    # Content
    problem_description: Mapped[str] = mapped_column(Text)
    solution_steps: Mapped[str] = mapped_column(Text)
    automated_workflow_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Embedding for semantic search (stored as JSON array for simplicity)
    embedding: Mapped[list | None] = mapped_column(JSON)

    # Stats
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    success_rate: Mapped[float] = mapped_column(Float, default=1.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
