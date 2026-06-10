import pytest
from unittest.mock import AsyncMock, patch

from app.models.agent import Agent
from app.models.ticket import Ticket, TicketStatus, TicketCategory, TicketPriority
from app.services.escalation_service import find_best_agent, escalate_ticket


# ---------------------------------------------------------------------------
# find_best_agent
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_find_best_agent_prefers_specialist(db_session):
    specialist = Agent(
        name="Alice", email="alice@example.com",
        specializations=["password_reset"], is_available=True, active_ticket_count=5,
    )
    generalist = Agent(
        name="Bob", email="bob@example.com",
        specializations=["general"], is_available=True, active_ticket_count=0,
    )
    db_session.add_all([specialist, generalist])
    await db_session.flush()

    agent = await find_best_agent(db_session, "password_reset")

    assert agent is not None
    assert agent.name == "Alice"


@pytest.mark.asyncio
async def test_find_best_agent_falls_back_when_no_specialist(db_session):
    fallback = Agent(
        name="Charlie", email="charlie@example.com",
        specializations=["network"], is_available=True, active_ticket_count=1,
    )
    db_session.add(fallback)
    await db_session.flush()

    result = await find_best_agent(db_session, "hardware")

    assert result is not None
    assert result.name == "Charlie"


@pytest.mark.asyncio
async def test_find_best_agent_returns_none_when_no_agents_available(db_session):
    unavailable = Agent(
        name="Dave", email="dave@example.com",
        specializations=["general"], is_available=False, active_ticket_count=0,
    )
    db_session.add(unavailable)
    await db_session.flush()

    result = await find_best_agent(db_session, "general")

    assert result is None


@pytest.mark.asyncio
async def test_find_best_agent_picks_least_loaded_specialist(db_session):
    busy = Agent(name="Busy", email="busy@e.com", specializations=["network"],
                 is_available=True, active_ticket_count=10)
    free = Agent(name="Free", email="free@e.com", specializations=["network"],
                 is_available=True, active_ticket_count=1)
    db_session.add_all([busy, free])
    await db_session.flush()

    result = await find_best_agent(db_session, "network")

    assert result.name == "Free"


@pytest.mark.asyncio
async def test_find_best_agent_picks_least_loaded_fallback(db_session):
    heavy = Agent(name="Heavy", email="heavy@e.com", specializations=["email"],
                  is_available=True, active_ticket_count=8)
    light = Agent(name="Light", email="light@e.com", specializations=["email"],
                  is_available=True, active_ticket_count=2)
    db_session.add_all([heavy, light])
    await db_session.flush()

    result = await find_best_agent(db_session, "hardware")

    assert result.name == "Light"


@pytest.mark.asyncio
async def test_find_best_agent_empty_table(db_session):
    result = await find_best_agent(db_session, "general")
    assert result is None


# ---------------------------------------------------------------------------
# escalate_ticket
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_escalate_ticket_sets_status_and_assigns_agent(db_session):
    agent = Agent(
        name="Eve", email="eve@example.com",
        specializations=["vpn_issue"], is_available=True, active_ticket_count=0,
    )
    db_session.add(agent)
    await db_session.flush()

    ticket = Ticket(
        title="VPN broken", description="Cannot connect",
        reporter_email="user@example.com",
        status=TicketStatus.IN_PROGRESS, priority=TicketPriority.HIGH,
        category=TicketCategory.VPN_ISSUE, ai_category="vpn_issue",
    )
    db_session.add(ticket)
    await db_session.flush()

    with patch("app.services.escalation_service.generate_escalation_context",
               new_callable=AsyncMock, return_value="Handoff note"):
        assigned = await escalate_ticket(db_session, ticket, reason="Needs human")

    assert ticket.status == TicketStatus.ESCALATED
    assert ticket.assigned_agent_id == agent.id
    assert agent.active_ticket_count == 1
    assert assigned.name == "Eve"


@pytest.mark.asyncio
async def test_escalate_ticket_increments_agent_workload(db_session):
    agent = Agent(
        name="Frank", email="frank@example.com",
        specializations=["general"], is_available=True, active_ticket_count=3,
    )
    db_session.add(agent)
    await db_session.flush()

    ticket = Ticket(
        title="Issue", description="Broken",
        reporter_email="u@e.com",
        status=TicketStatus.IN_PROGRESS, priority=TicketPriority.MEDIUM,
        category=TicketCategory.GENERAL, ai_category="general",
    )
    db_session.add(ticket)
    await db_session.flush()

    with patch("app.services.escalation_service.generate_escalation_context",
               new_callable=AsyncMock, return_value="note"):
        await escalate_ticket(db_session, ticket, reason="reason")

    assert agent.active_ticket_count == 4


@pytest.mark.asyncio
async def test_escalate_ticket_no_agents_available(db_session):
    ticket = Ticket(
        title="Mystery issue", description="Something broke",
        reporter_email="user@example.com",
        status=TicketStatus.IN_PROGRESS, priority=TicketPriority.MEDIUM,
        category=TicketCategory.GENERAL, ai_category="general",
    )
    db_session.add(ticket)
    await db_session.flush()

    with patch("app.services.escalation_service.generate_escalation_context",
               new_callable=AsyncMock, return_value="note"):
        assigned = await escalate_ticket(db_session, ticket, reason="No agents")

    assert ticket.status == TicketStatus.ESCALATED
    assert ticket.assigned_agent_id is None
    assert assigned is None


@pytest.mark.asyncio
async def test_escalate_ticket_adds_event(db_session):
    ticket = Ticket(
        title="Issue", description="Broken",
        reporter_email="u@e.com",
        status=TicketStatus.IN_PROGRESS, priority=TicketPriority.LOW,
        category=TicketCategory.GENERAL, ai_category="general",
    )
    db_session.add(ticket)
    await db_session.flush()

    with patch("app.services.escalation_service.generate_escalation_context",
               new_callable=AsyncMock, return_value="My handoff note"):
        await escalate_ticket(db_session, ticket, reason="Test reason",
                              resolution_attempts=[{"summary": "Tried fix"}])

    await db_session.refresh(ticket)
    # Verify a ticket event was written
    from sqlalchemy import select
    from app.models.ticket import TicketEvent
    result = await db_session.execute(
        select(TicketEvent).where(TicketEvent.ticket_id == ticket.id,
                                  TicketEvent.event_type == "escalated")
    )
    event = result.scalar_one_or_none()
    assert event is not None
    assert event.content == "My handoff note"
