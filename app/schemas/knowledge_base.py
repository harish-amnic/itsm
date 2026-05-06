from datetime import datetime
from pydantic import BaseModel


class KBArticleCreate(BaseModel):
    title: str
    category: str
    tags: list[str] | None = None
    problem_description: str
    solution_steps: str
    automated_workflow_id: int | None = None


class KBArticleUpdate(BaseModel):
    title: str | None = None
    tags: list[str] | None = None
    problem_description: str | None = None
    solution_steps: str | None = None
    automated_workflow_id: int | None = None
    is_active: bool | None = None


class KBArticleOut(BaseModel):
    id: int
    title: str
    category: str
    tags: list | None
    problem_description: str
    solution_steps: str
    automated_workflow_id: int | None
    times_used: int
    success_rate: float
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
