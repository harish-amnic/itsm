import pytest

from app.models.workflow import WorkflowTemplate, WorkflowStatus
from app.models.ticket import Ticket, TicketStatus, TicketCategory, TicketPriority
from app.services.remediation_engine import (
    ACTION_REGISTRY,
    action_send_email,
    action_reset_password,
    action_provision_access,
    action_restart_service,
    action_install_software,
    action_vpn_diagnostics,
    execute_workflow,
)


# ---------------------------------------------------------------------------
# Action handlers
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_action_send_email():
    result = await action_send_email({"to": "user@example.com", "subject": "Test"})
    assert result["status"] == "sent"
    assert result["to"] == "user@example.com"


@pytest.mark.asyncio
async def test_action_send_email_missing_params():
    result = await action_send_email({})
    assert result["status"] == "sent"
    assert result["to"] is None


@pytest.mark.asyncio
async def test_action_reset_password():
    result = await action_reset_password({"user_email": "user@example.com"})
    assert result["status"] == "reset_link_sent"
    assert result["user"] == "user@example.com"


@pytest.mark.asyncio
async def test_action_provision_access():
    result = await action_provision_access({"user_email": "u@e.com", "resource": "shared-drive"})
    assert result["status"] == "access_granted"
    assert result["resource"] == "shared-drive"


@pytest.mark.asyncio
async def test_action_restart_service():
    result = await action_restart_service({"host": "prod-server-1", "service": "nginx"})
    assert result["status"] == "restarted"
    assert result["service"] == "nginx"


@pytest.mark.asyncio
async def test_action_install_software():
    result = await action_install_software({"device_id": "device-42", "package": "slack"})
    assert result["status"] == "installation_queued"
    assert result["package"] == "slack"


@pytest.mark.asyncio
async def test_action_vpn_diagnostics():
    result = await action_vpn_diagnostics({"user_email": "u@e.com"})
    assert result["status"] == "diagnostics_complete"
    assert result["issues_found"] is False


def test_action_registry_contains_all_expected_actions():
    expected = {
        "send_email", "reset_password", "provision_access",
        "restart_service", "install_software", "vpn_diagnostics",
    }
    assert expected.issubset(set(ACTION_REGISTRY.keys()))


# ---------------------------------------------------------------------------
# execute_workflow
# ---------------------------------------------------------------------------

def _make_ticket(db_session=None):
    return Ticket(
        title="Test ticket",
        description="Test description",
        reporter_email="user@example.com",
        status=TicketStatus.IN_PROGRESS,
        priority=TicketPriority.MEDIUM,
        category=TicketCategory.PASSWORD_RESET,
    )


@pytest.mark.asyncio
async def test_execute_workflow_success(db_session):
    ticket = _make_ticket()
    db_session.add(ticket)
    await db_session.flush()

    template = WorkflowTemplate(
        name="password_reset_flow",
        category="password_reset",
        description="Reset password workflow",
        steps=[
            {"action": "reset_password", "params": {}, "on_failure": "abort"},
            {"action": "send_email", "params": {"subject": "Done"}, "on_failure": "continue"},
        ],
        is_active=True,
    )
    db_session.add(template)
    await db_session.flush()

    execution = await execute_workflow(db_session, ticket, template.id)

    assert execution.status == WorkflowStatus.SUCCESS
    assert len(execution.step_results) == 2
    assert execution.step_results[0]["result"]["status"] == "reset_link_sent"
    assert execution.step_results[1]["result"]["status"] == "sent"
    assert execution.completed_at is not None


@pytest.mark.asyncio
async def test_execute_workflow_injects_ticket_context(db_session):
    ticket = _make_ticket()
    ticket.reporter_email = "injected@example.com"
    db_session.add(ticket)
    await db_session.flush()

    template = WorkflowTemplate(
        name="email_flow",
        category="email",
        steps=[{"action": "send_email", "params": {}, "on_failure": "abort"}],
        is_active=True,
    )
    db_session.add(template)
    await db_session.flush()

    execution = await execute_workflow(db_session, ticket, template.id)

    assert execution.status == WorkflowStatus.SUCCESS
    # reporter_email injected into params
    assert execution.step_results[0]["result"]["to"] == "injected@example.com"


@pytest.mark.asyncio
async def test_execute_workflow_unknown_action_aborts(db_session):
    ticket = _make_ticket()
    db_session.add(ticket)
    await db_session.flush()

    template = WorkflowTemplate(
        name="broken_flow",
        category="general",
        steps=[{"action": "nonexistent_action", "params": {}, "on_failure": "abort"}],
        is_active=True,
    )
    db_session.add(template)
    await db_session.flush()

    execution = await execute_workflow(db_session, ticket, template.id)

    assert execution.status == WorkflowStatus.FAILED
    assert "action not registered" in execution.step_results[0]["error"]


@pytest.mark.asyncio
async def test_execute_workflow_unknown_action_continue(db_session):
    ticket = _make_ticket()
    db_session.add(ticket)
    await db_session.flush()

    template = WorkflowTemplate(
        name="partial_flow",
        category="general",
        steps=[
            {"action": "nonexistent_action", "params": {}, "on_failure": "continue"},
            {"action": "send_email", "params": {}, "on_failure": "abort"},
        ],
        is_active=True,
    )
    db_session.add(template)
    await db_session.flush()

    execution = await execute_workflow(db_session, ticket, template.id)

    # Overall fails because step 1 had an error, but step 2 still ran
    assert execution.status == WorkflowStatus.FAILED
    assert len(execution.step_results) == 2
    assert execution.step_results[1]["result"]["status"] == "sent"


@pytest.mark.asyncio
async def test_execute_workflow_template_not_found(db_session):
    ticket = _make_ticket()
    db_session.add(ticket)
    await db_session.flush()

    with pytest.raises(ValueError, match="not found"):
        await execute_workflow(db_session, ticket, 9999)


@pytest.mark.asyncio
async def test_execute_workflow_records_ticket_event(db_session):
    ticket = _make_ticket()
    db_session.add(ticket)
    await db_session.flush()

    template = WorkflowTemplate(
        name="vpn_flow",
        category="vpn_issue",
        steps=[{"action": "vpn_diagnostics", "params": {}, "on_failure": "abort"}],
        is_active=True,
    )
    db_session.add(template)
    await db_session.flush()

    await execute_workflow(db_session, ticket, template.id)

    from sqlalchemy import select
    from app.models.ticket import TicketEvent
    result = await db_session.execute(
        select(TicketEvent).where(TicketEvent.ticket_id == ticket.id,
                                  TicketEvent.event_type == "workflow_executed")
    )
    event = result.scalar_one_or_none()
    assert event is not None
    assert "vpn_flow" in event.content
