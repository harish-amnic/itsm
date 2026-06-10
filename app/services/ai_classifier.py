import json
from openai import AsyncOpenAI
from app.core.config import settings

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

CLASSIFICATION_SYSTEM_PROMPT = """You are an expert IT Service Management (ITSM) ticket classifier.
Analyze the incoming support ticket and return a structured JSON classification.

Categories:
- password_reset: Password expired, locked accounts, MFA issues
- access_request: Permission grants, role assignments, new account provisioning
- software_install: Software deployment, license requests, app updates
- vpn_issue: VPN connectivity, client config, certificate issues
- hardware: Device failures, peripherals, physical equipment
- network: Connectivity, DNS, firewall, bandwidth issues
- email: Email delivery, mailbox config, calendar sync
- infra_alert: Server alerts, disk space, CPU/memory, service down
- general: General IT questions, how-tos
- unknown: Cannot be classified

Priority levels:
- critical: Production down, security breach, affects many users
- high: Significant business impact, multiple users affected
- medium: Single user impacted, workaround available
- low: Minor inconvenience, cosmetic issue

Respond ONLY with valid JSON in this exact format:
{
  "category": "<category>",
  "priority": "<priority>",
  "confidence": <0.0-1.0>,
  "summary": "<one-sentence summary>",
  "tags": ["<tag1>", "<tag2>"],
  "can_auto_resolve": <true|false>,
  "auto_resolve_workflow": "<workflow_name or null>",
  "reasoning": "<brief explanation>"
}"""


def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())


async def classify_ticket(title: str, description: str) -> dict:
    """Classify a ticket using GPT-4o and return structured classification data."""
    response = await client.chat.completions.create(
        model=settings.AI_MODEL,
        max_tokens=1024,
        messages=[
            {"role": "system", "content": CLASSIFICATION_SYSTEM_PROMPT},
            {"role": "user", "content": f"Title: {title}\n\nDescription: {description}"},
        ],
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


async def suggest_resolution(
    title: str,
    description: str,
    category: str,
    kb_articles: list[dict],
) -> dict:
    """Given a ticket and relevant KB articles, suggest a resolution plan."""
    kb_context = "\n\n".join(
        f"[KB-{a['id']}] {a['title']}\nSolution: {a['solution_steps']}"
        for a in kb_articles
    )

    system_prompt = """You are an ITSM resolution expert. Given a support ticket and relevant knowledge base articles,
produce a resolution plan. Be concise and actionable.

Respond ONLY with valid JSON:
{
  "resolution_possible": <true|false>,
  "confidence": <0.0-1.0>,
  "matched_kb_id": <id or null>,
  "resolution_steps": ["<step1>", "<step2>"],
  "user_message": "<message to send to the reporter>",
  "requires_human": <true|false>,
  "escalation_reason": "<reason if requires_human is true, else null>"
}"""

    user_message = f"""Ticket: {title}
Description: {description}
Category: {category}

Relevant Knowledge Base Articles:
{kb_context if kb_context else "No matching articles found."}"""

    response = await client.chat.completions.create(
        model=settings.AI_MODEL,
        max_tokens=2048,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


async def generate_escalation_context(ticket: dict, resolution_attempts: list[dict]) -> str:
    """Generate a rich context summary for a human agent taking over a ticket."""
    attempts_text = "\n".join(
        f"- Attempt {i+1}: {a.get('summary', 'No summary')}"
        for i, a in enumerate(resolution_attempts)
    )

    response = await client.chat.completions.create(
        model=settings.AI_MODEL,
        max_tokens=1024,
        messages=[{
            "role": "user",
            "content": f"""Summarize this ITSM ticket for a human agent taking over.
Include: what the user needs, what was already tried, suggested next steps.

Ticket: {ticket['title']}
Description: {ticket['description']}
Category: {ticket.get('ai_category', 'unknown')}
Auto-resolution attempts:
{attempts_text if attempts_text else "None"}

Write a concise handoff note (under 200 words)."""
        }],
    )
    return response.choices[0].message.content.strip()
