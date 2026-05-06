"""
Remediation Engine — executes automated workflow steps for common ticket categories.

Each workflow step has:
  action: str       — the action handler to invoke
  params: dict      — parameters for the action
  on_failure: str   — "abort" | "continue" | "escalate"
"""
import logging
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workflow import WorkflowTemplate, WorkflowExecution, WorkflowStatus
from app.models.ticket import Ticket, TicketStatus, TicketEvent

logger = logging.getLogger(__name__)


# Registry of action handlers — extend this to integrate with real systems
ACTION_REGISTRY: dict[str, callable] = {}


def register_action(name: str):
    def decorator(fn):
        ACTION_REGISTRY[name] = fn
        return fn
    return decorator


@register_action("send_email")
async def action_send_email(params: dict) -> dict:
    """Send an email notification."""
    logger.info(f"[action_send_email] to={params.get('to')} subject={params.get('subject')}")
    # TODO: integrate with SendGrid / SES / SMTP
    return {"status": "sent", "to": params.get("to")}


@register_action("reset_password")
async def action_reset_password(params: dict) -> dict:
    """Trigger a password reset for a user account."""
    logger.info(f"[action_reset_password] user={params.get('user_email')}")
    # TODO: integrate with Active Directory / Okta / Azure AD
    return {"status": "reset_link_sent", "user": params.get("user_email")}


@register_action("provision_access")
async def action_provision_access(params: dict) -> dict:
    """Grant access to a resource."""
    logger.info(f"[action_provision_access] user={params.get('user_email')} resource={params.get('resource')}")
    # TODO: integrate with IAM / LDAP
    return {"status": "access_granted", "resource": params.get("resource")}


@register_action("restart_service")
async def action_restart_service(params: dict) -> dict:
    """Restart a named service on a host."""
    logger.info(f"[action_restart_service] host={params.get('host')} service={params.get('service')}")
    # TODO: integrate with Ansible / SSH / Kubernetes API
    return {"status": "restarted", "service": params.get("service")}


@register_action("install_software")
async def action_install_software(params: dict) -> dict:
    """Push software installation to a device via MDM."""
    logger.info(f"[action_install_software] device={params.get('device_id')} package={params.get('package')}")
    # TODO: integrate with Jamf / Intune / SCCM
    return {"status": "installation_queued", "package": params.get("package")}


@register_action("vpn_diagnostics")
async def action_vpn_diagnostics(params: dict) -> dict:
    """Run VPN connectivity diagnostics for a user."""
    logger.info(f"[action_vpn_diagnostics] user={params.get('user_email')}")
    # TODO: integrate with VPN gateway API
    return {"status": "diagnostics_complete", "issues_found": False}


async def execute_workflow(
    db: AsyncSession,
    ticket: Ticket,
    template_id: int,
) -> WorkflowExecution:
    """Run a workflow template against a ticket and record the execution."""
    result = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == template_id))
    template = result.scalar_one_or_none()
    if not template:
        raise ValueError(f"Workflow template {template_id} not found")

    execution = WorkflowExecution(
        ticket_id=ticket.id,
        template_id=template_id,
        status=WorkflowStatus.RUNNING,
        started_at=datetime.utcnow(),
        step_results=[],
    )
    db.add(execution)
    await db.flush()

    step_results = []
    overall_success = True

    for i, step in enumerate(template.steps):
        action_name = step.get("action")
        params = step.get("params", {})
        on_failure = step.get("on_failure", "abort")

        # Inject ticket context into params
        params.setdefault("reporter_email", ticket.reporter_email)
        params.setdefault("ticket_id", ticket.id)

        handler = ACTION_REGISTRY.get(action_name)
        if not handler:
            step_results.append({"step": i, "action": action_name, "error": "action not registered"})
            if on_failure == "abort":
                overall_success = False
                break
            continue

        try:
            step_result = await handler(params)
            step_results.append({"step": i, "action": action_name, "result": step_result})
        except Exception as e:
            logger.exception(f"Workflow {template_id} step {i} ({action_name}) failed: {e}")
            step_results.append({"step": i, "action": action_name, "error": str(e)})
            overall_success = False
            if on_failure == "abort":
                break
            elif on_failure == "escalate":
                execution.status = WorkflowStatus.FAILED
                break

    execution.step_results = step_results
    execution.completed_at = datetime.utcnow()
    execution.status = WorkflowStatus.SUCCESS if overall_success else WorkflowStatus.FAILED

    # Log ticket event
    db.add(TicketEvent(
        ticket_id=ticket.id,
        event_type="workflow_executed",
        actor="system",
        content=f"Workflow '{template.name}' {'succeeded' if overall_success else 'failed'}",
        event_metadata={"execution_id": execution.id, "step_count": len(step_results)},
    ))

    await db.flush()
    return execution
