from datetime import datetime
from pydantic import BaseModel
from app.models.workflow import WorkflowStatus


class WorkflowStep(BaseModel):
    action: str
    params: dict = {}
    on_failure: str = "abort"  # abort | continue | escalate


class WorkflowTemplateCreate(BaseModel):
    name: str
    category: str
    description: str | None = None
    steps: list[WorkflowStep]


class WorkflowTemplateOut(BaseModel):
    id: int
    name: str
    category: str
    description: str | None
    steps: list
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class WorkflowExecutionOut(BaseModel):
    id: int
    ticket_id: int
    template_id: int
    status: WorkflowStatus
    step_results: list | None
    error: str | None
    started_at: datetime | None
    completed_at: datetime | None

    class Config:
        from_attributes = True
