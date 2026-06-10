import pytest
from unittest.mock import AsyncMock, patch

from app.models.ticket import Ticket, TicketStatus, TicketCategory, TicketPriority
from app.services.ticket_processor import process_ticket


_CLASSIFICATION = {
    "category": "password_reset",
    "priority": "medium",
    "confidence": 0.9,
    "summary": "User needs password reset",
    "tags": ["password", "auth"],
    "can_auto_resolve": True,
    "auto_resolve_workflow": None,
}

_RESOLUTION_AUTO = {
    "resolution_possible": True,
    "confidence": 0.95,
    "matched_kb_id": None,
    "resolution_steps": ["Go to /reset"],
    "user_message": "Please reset your password at /reset",
    "requires_human": False,
    "escalation_reason": None,
}

_RESOLUTION_ESCALATE = {
    "resolution_possible": False,
    "confidence": 0.2,
    "matched_kb_id": None,
    "resolution_steps": [],
    "user_message": "",
    "requires_human": True,
    "escalation_reason": "Needs specialist",
}


def _ticket(**kwargs) -> Ticket:
    defaults = dict(
        title="Test ticket",
        description="Test description",
        reporter_email="user@example.com",
        status=TicketStatus.OPEN,
        priority=TicketPriority.MEDIUM,
        category=TicketCategory.UNKNOWN,
    )
    defaults.update(kwargs)
    return Ticket(**defaults)


@pytest.mark.asyncio
async def test_process_ticket_auto_resolved(db_session):
    ticket = _ticket(title="Reset my password", description="My password expired")
    db_session.add(ticket)
    await db_session.flush()

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=_CLASSIFICATION),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=_RESOLUTION_AUTO),
    ):
        result = await process_ticket(db_session, ticket)

    assert result.status == TicketStatus.AUTO_RESOLVED
    assert result.resolution_notes == "Please reset your password at /reset"
    assert result.resolved_at is not None


@pytest.mark.asyncio
async def test_process_ticket_sets_ai_classification_fields(db_session):
    ticket = _ticket()
    db_session.add(ticket)
    await db_session.flush()

    classification = {**_CLASSIFICATION, "category": "vpn_issue", "tags": ["vpn", "network"]}

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=classification),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=_RESOLUTION_AUTO),
    ):
        result = await process_ticket(db_session, ticket)

    assert result.ai_category == "vpn_issue"
    assert result.ai_confidence == 0.9
    assert result.ai_tags == ["vpn", "network"]
    assert result.ai_summary == "User needs password reset"
    assert result.category == TicketCategory.VPN_ISSUE


@pytest.mark.asyncio
async def test_process_ticket_escalated_when_requires_human(db_session):
    ticket = _ticket(title="Server down", description="DB unreachable")
    db_session.add(ticket)
    await db_session.flush()

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=_CLASSIFICATION),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=_RESOLUTION_ESCALATE),
        patch("app.services.ticket_processor.escalate_ticket",
              new_callable=AsyncMock) as mock_escalate,
    ):
        await process_ticket(db_session, ticket)

    mock_escalate.assert_awaited_once()
    call_kwargs = mock_escalate.call_args
    assert call_kwargs.kwargs["reason"] == "Needs specialist"


@pytest.mark.asyncio
async def test_process_ticket_escalated_when_confidence_too_low(db_session):
    ticket = _ticket()
    db_session.add(ticket)
    await db_session.flush()

    low_confidence_resolution = {**_RESOLUTION_AUTO, "confidence": 0.1, "requires_human": False}

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=_CLASSIFICATION),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=low_confidence_resolution),
        patch("app.services.ticket_processor.escalate_ticket",
              new_callable=AsyncMock) as mock_escalate,
    ):
        await process_ticket(db_session, ticket)

    mock_escalate.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_ticket_executes_workflow_when_mapped(db_session):
    from app.models.workflow import WorkflowTemplate
    template = WorkflowTemplate(
        name="pw_reset_wf", category="password_reset",
        steps=[{"action": "send_email", "params": {}, "on_failure": "abort"}],
        is_active=True,
    )
    db_session.add(template)
    await db_session.flush()

    ticket = _ticket()
    db_session.add(ticket)
    await db_session.flush()

    kb_article = {"id": 1, "title": "PW Reset", "solution_steps": "s",
                  "automated_workflow_id": template.id, "success_rate": 1.0}
    resolution_with_kb = {**_RESOLUTION_AUTO, "matched_kb_id": 1}

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=_CLASSIFICATION),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[kb_article]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=resolution_with_kb),
        patch("app.services.ticket_processor.execute_workflow",
              new_callable=AsyncMock) as mock_wf,
    ):
        from unittest.mock import MagicMock
        mock_exec = MagicMock()
        mock_exec.status.value = "success"
        mock_wf.return_value = mock_exec

        result = await process_ticket(db_session, ticket)

    mock_wf.assert_awaited_once()
    assert result.status == TicketStatus.AUTO_RESOLVED


@pytest.mark.asyncio
async def test_process_ticket_creates_classified_event(db_session):
    ticket = _ticket()
    db_session.add(ticket)
    await db_session.flush()

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=_CLASSIFICATION),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=_RESOLUTION_AUTO),
    ):
        await process_ticket(db_session, ticket)

    from sqlalchemy import select
    from app.models.ticket import TicketEvent
    result = await db_session.execute(
        select(TicketEvent).where(TicketEvent.ticket_id == ticket.id,
                                  TicketEvent.event_type == "classified")
    )
    event = result.scalar_one_or_none()
    assert event is not None
    assert event.actor == "ai"


@pytest.mark.asyncio
async def test_process_ticket_unknown_category_falls_back_to_enum_unknown(db_session):
    ticket = _ticket()
    db_session.add(ticket)
    await db_session.flush()

    bad_classification = {**_CLASSIFICATION, "category": "not_a_real_category"}

    with (
        patch("app.services.ticket_processor.classify_ticket",
              new_callable=AsyncMock, return_value=bad_classification),
        patch("app.services.ticket_processor.find_matching_articles",
              new_callable=AsyncMock, return_value=[]),
        patch("app.services.ticket_processor.suggest_resolution",
              new_callable=AsyncMock, return_value=_RESOLUTION_AUTO),
    ):
        result = await process_ticket(db_session, ticket)

    assert result.category == TicketCategory.UNKNOWN
