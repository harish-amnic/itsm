from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.workflow import WorkflowTemplate, WorkflowExecution
from app.schemas.workflow import WorkflowTemplateCreate, WorkflowTemplateOut, WorkflowExecutionOut

router = APIRouter()


@router.post("/", response_model=WorkflowTemplateOut, status_code=201)
async def create_workflow(payload: WorkflowTemplateCreate, db: AsyncSession = Depends(get_db)):
    template = WorkflowTemplate(
        name=payload.name,
        category=payload.category,
        description=payload.description,
        steps=[s.model_dump() for s in payload.steps],
    )
    db.add(template)
    await db.flush()
    await db.refresh(template)
    return template


@router.get("/", response_model=list[WorkflowTemplateOut])
async def list_workflows(category: str | None = None, db: AsyncSession = Depends(get_db)):
    query = select(WorkflowTemplate).where(WorkflowTemplate.is_active == True)
    if category:
        query = query.where(WorkflowTemplate.category == category)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{template_id}", response_model=WorkflowTemplateOut)
async def get_workflow(template_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == template_id))
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return template


@router.get("/executions/{ticket_id}", response_model=list[WorkflowExecutionOut])
async def get_executions_for_ticket(ticket_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(WorkflowExecution).where(WorkflowExecution.ticket_id == ticket_id)
        .order_by(WorkflowExecution.created_at.desc())
    )
    return result.scalars().all()
