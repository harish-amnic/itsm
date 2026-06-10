import asyncio
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.ticket import Ticket, TicketStatus, TicketEvent
from app.services.ai_classifier import generate_escalation_context

logger = logging.getLogger(__name__)


async def escalate_ticket(
    db: AsyncSession,
    ticket: Ticket,
    reason: str,
    resolution_attempts: list[dict] | None = None,
) -> Agent | None:
    """
    Assign a ticket to the best available human agent and update ticket status.
    Returns the assigned Agent or None if no agents are available.
    """
    # Run agent lookup and context generation in parallel
    agent, context_note = await asyncio.gather(
        find_best_agent(db, ticket.ai_category or ticket.category.value),
        generate_escalation_context(
            ticket={
                "title": ticket.title,
                "description": ticket.description,
                "ai_category": ticket.ai_category,
            },
            resolution_attempts=resolution_attempts or [],
        ),
    )

    ticket.status = TicketStatus.ESCALATED
    if agent:
        ticket.assigned_agent_id = agent.id
        agent.active_ticket_count += 1

    db.add(TicketEvent(
        ticket_id=ticket.id,
        event_type="escalated",
        actor="ai",
        content=context_note,
        event_metadata={
            "reason": reason,
            "assigned_agent_id": agent.id if agent else None,
            "assigned_agent_name": agent.name if agent else None,
        },
    ))

    if agent:
        logger.info(f"Ticket {ticket.id} escalated to agent {agent.name} ({agent.email})")
    else:
        logger.warning(f"Ticket {ticket.id} escalated but no agents available")

    await db.flush()
    return agent


async def find_best_agent(db: AsyncSession, category: str) -> Agent | None:
    """
    Find the best available agent using:
    1. Specialization match for the ticket category
    2. Lowest active ticket count (least loaded)
    """
    # Try specialized agent first
    result = await db.execute(
        select(Agent).where(
            Agent.is_available == True,
            Agent.specializations.contains([category]),
        ).order_by(Agent.active_ticket_count.asc()).limit(1)
    )
    agent = result.scalar_one_or_none()

    if agent:
        return agent

    # Fall back to any available agent
    result = await db.execute(
        select(Agent).where(Agent.is_available == True)
        .order_by(Agent.active_ticket_count.asc()).limit(1)
    )
    return result.scalar_one_or_none()
