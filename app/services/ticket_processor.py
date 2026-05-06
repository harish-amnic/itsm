"""
Core ticket processing pipeline:
  1. Classify with AI
  2. Match KB articles
  3. Attempt automated resolution
  4. Escalate if needed
  5. Learn from outcomes
"""
import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.ticket import Ticket, TicketStatus, TicketCategory, TicketPriority, TicketEvent
from app.services.ai_classifier import classify_ticket, suggest_resolution
from app.services.knowledge_matcher import find_matching_articles, update_article_stats
from app.services.remediation_engine import execute_workflow
from app.services.escalation_service import escalate_ticket

logger = logging.getLogger(__name__)


async def process_ticket(db: AsyncSession, ticket: Ticket) -> Ticket:
    """
    Full pipeline: classify → match KB → resolve or escalate.
    Mutates and persists the ticket; returns the updated ticket.
    """
    logger.info(f"Processing ticket {ticket.id}: '{ticket.title}'")

    # --- Step 1: AI Classification ---
    classification = await classify_ticket(ticket.title, ticket.description)

    ticket.ai_category = classification.get("category", "unknown")
    ticket.ai_confidence = classification.get("confidence", 0.0)
    ticket.ai_priority = classification.get("priority", "medium")
    ticket.ai_summary = classification.get("summary")
    ticket.ai_tags = classification.get("tags", [])

    # Map to enum safely
    try:
        ticket.category = TicketCategory(ticket.ai_category)
    except ValueError:
        ticket.category = TicketCategory.UNKNOWN

    try:
        ticket.priority = TicketPriority(ticket.ai_priority)
    except ValueError:
        ticket.priority = TicketPriority.MEDIUM

    db.add(TicketEvent(
        ticket_id=ticket.id,
        event_type="classified",
        actor="ai",
        content=f"Category: {ticket.ai_category}, Priority: {ticket.ai_priority}, Confidence: {ticket.ai_confidence:.2f}",
        event_metadata=classification,
    ))
    ticket.status = TicketStatus.IN_PROGRESS
    await db.flush()

    # --- Step 2: KB Matching ---
    kb_articles = await find_matching_articles(
        db=db,
        category=ticket.ai_category,
        title=ticket.title,
        description=ticket.description,
    )

    # --- Step 3: AI Resolution Suggestion ---
    resolution = await suggest_resolution(
        title=ticket.title,
        description=ticket.description,
        category=ticket.ai_category,
        kb_articles=kb_articles,
    )

    resolution_confidence = resolution.get("confidence", 0.0)
    matched_kb_id = resolution.get("matched_kb_id")
    requires_human = resolution.get("requires_human", True)

    if matched_kb_id:
        ticket.matched_kb_article_id = matched_kb_id

    # --- Step 4: Auto-resolve or Escalate ---
    if (
        not requires_human
        and resolution_confidence >= settings.AUTO_RESOLVE_CONFIDENCE_THRESHOLD
        and ticket.auto_resolution_attempts < settings.MAX_AUTO_RESOLUTION_ATTEMPTS
    ):
        ticket.auto_resolution_attempts += 1

        # Run automated workflow if one is mapped
        workflow_id = next(
            (a["automated_workflow_id"] for a in kb_articles if a.get("id") == matched_kb_id and a.get("automated_workflow_id")),
            None,
        )
        if workflow_id:
            execution = await execute_workflow(db, ticket, workflow_id)
            if execution.status.value == "success":
                ticket.status = TicketStatus.AUTO_RESOLVED
                ticket.resolution_notes = resolution.get("user_message", "Resolved automatically.")
                ticket.resolved_at = datetime.utcnow()
                if matched_kb_id:
                    await update_article_stats(db, matched_kb_id, success=True)
                logger.info(f"Ticket {ticket.id} auto-resolved via workflow {workflow_id}")
                await db.flush()
                return ticket
        else:
            # No workflow — mark resolved with guidance
            ticket.status = TicketStatus.AUTO_RESOLVED
            ticket.resolution_notes = resolution.get("user_message", "Resolved automatically.")
            ticket.resolved_at = datetime.utcnow()
            if matched_kb_id:
                await update_article_stats(db, matched_kb_id, success=True)
            db.add(TicketEvent(
                ticket_id=ticket.id,
                event_type="auto_resolved",
                actor="ai",
                content=ticket.resolution_notes,
                event_metadata=resolution,
            ))
            await db.flush()
            return ticket

    # --- Step 5: Escalate ---
    escalation_reason = resolution.get("escalation_reason") or "Confidence below threshold or requires human judgment"
    prior_events = [{"summary": e} for e in [ticket.ai_summary] if e]

    await escalate_ticket(db, ticket, reason=escalation_reason, resolution_attempts=prior_events)
    if matched_kb_id:
        await update_article_stats(db, matched_kb_id, success=False)

    await db.flush()
    return ticket
