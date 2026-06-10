import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.ai_classifier import (
    _parse_json,
    classify_ticket,
    suggest_resolution,
    generate_escalation_context,
)


# ---------------------------------------------------------------------------
# _parse_json
# ---------------------------------------------------------------------------

def test_parse_json_plain():
    result = _parse_json('{"category": "password_reset"}')
    assert result == {"category": "password_reset"}


def test_parse_json_markdown_with_lang():
    raw = '```json\n{"category": "vpn_issue"}\n```'
    result = _parse_json(raw)
    assert result == {"category": "vpn_issue"}


def test_parse_json_markdown_no_lang():
    raw = '```\n{"key": "value"}\n```'
    result = _parse_json(raw)
    assert result == {"key": "value"}


def test_parse_json_invalid_raises():
    with pytest.raises(json.JSONDecodeError):
        _parse_json("not json")


# ---------------------------------------------------------------------------
# classify_ticket
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_classify_ticket_returns_parsed_dict():
    payload = {
        "category": "password_reset",
        "priority": "medium",
        "confidence": 0.95,
        "summary": "User needs password reset",
        "tags": ["password", "auth"],
        "can_auto_resolve": True,
        "auto_resolve_workflow": "reset_password",
        "reasoning": "Clear password reset request",
    }
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(payload)

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = await classify_ticket("Can't login", "My password expired")

    assert result["category"] == "password_reset"
    assert result["priority"] == "medium"
    assert result["confidence"] == 0.95
    mock_client.chat.completions.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_classify_ticket_passes_title_and_description():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps({"category": "general"})

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        await classify_ticket("My title", "My description")

    call_kwargs = mock_client.chat.completions.create.call_args
    messages = call_kwargs.kwargs["messages"]
    user_msg = next(m for m in messages if m["role"] == "user")
    assert "My title" in user_msg["content"]
    assert "My description" in user_msg["content"]


# ---------------------------------------------------------------------------
# suggest_resolution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_suggest_resolution_auto_resolvable():
    payload = {
        "resolution_possible": True,
        "confidence": 0.9,
        "matched_kb_id": 1,
        "resolution_steps": ["Go to /reset"],
        "user_message": "Please reset your password",
        "requires_human": False,
        "escalation_reason": None,
    }
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(payload)

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = await suggest_resolution(
            title="Can't login",
            description="Password expired",
            category="password_reset",
            kb_articles=[{"id": 1, "title": "Reset Guide", "solution_steps": "Go to /reset"}],
        )

    assert result["resolution_possible"] is True
    assert result["requires_human"] is False
    assert result["matched_kb_id"] == 1


@pytest.mark.asyncio
async def test_suggest_resolution_requires_human():
    payload = {
        "resolution_possible": False,
        "confidence": 0.2,
        "matched_kb_id": None,
        "resolution_steps": [],
        "user_message": "",
        "requires_human": True,
        "escalation_reason": "Complex hardware failure",
    }
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(payload)

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = await suggest_resolution(
            title="Hardware failure",
            description="Disk is dead",
            category="hardware",
            kb_articles=[],
        )

    assert result["requires_human"] is True
    assert result["escalation_reason"] == "Complex hardware failure"


@pytest.mark.asyncio
async def test_suggest_resolution_no_kb_articles():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps({"requires_human": True})

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        await suggest_resolution("t", "d", "general", kb_articles=[])

    call_kwargs = mock_client.chat.completions.create.call_args
    messages = call_kwargs.kwargs["messages"]
    user_msg = next(m for m in messages if m["role"] == "user")
    assert "No matching articles found" in user_msg["content"]


# ---------------------------------------------------------------------------
# generate_escalation_context
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_escalation_context_strips_whitespace():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "  Handoff note.  "

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = await generate_escalation_context(
            ticket={"title": "VPN broken", "description": "Can't connect", "ai_category": "vpn_issue"},
            resolution_attempts=[{"summary": "Tried reinstall"}],
        )

    assert result == "Handoff note."


@pytest.mark.asyncio
async def test_generate_escalation_context_no_attempts():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "No prior attempts."

    with patch("app.services.ai_classifier.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = await generate_escalation_context(
            ticket={"title": "Issue", "description": "Broken", "ai_category": "general"},
            resolution_attempts=[],
        )

    assert result == "No prior attempts."
    mock_client.chat.completions.create.assert_awaited_once()
