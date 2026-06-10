import pytest
from unittest.mock import patch


# ---------------------------------------------------------------------------
# POST /api/v1/knowledge-base/
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_article_returns_201(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[0.1, 0.2, 0.3]):
        response = await client.post("/api/v1/knowledge-base/", json={
            "title": "Password Reset Guide",
            "category": "password_reset",
            "problem_description": "User cannot log in due to expired password",
            "solution_steps": "Go to /reset and follow the instructions",
        })

    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Password Reset Guide"
    assert data["category"] == "password_reset"
    assert data["is_active"] is True
    assert data["times_used"] == 0
    assert "id" in data


@pytest.mark.asyncio
async def test_create_article_computes_embedding(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[0.5, 0.5]) as mock_embed:
        await client.post("/api/v1/knowledge-base/", json={
            "title": "Test", "category": "general",
            "problem_description": "p", "solution_steps": "s",
        })

    mock_embed.assert_called_once()
    call_arg = mock_embed.call_args[0][0]
    assert "Test" in call_arg


@pytest.mark.asyncio
async def test_create_article_missing_required_fields(client):
    response = await client.post("/api/v1/knowledge-base/", json={"title": "No content"})
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/v1/knowledge-base/
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_articles_empty(client):
    response = await client.get("/api/v1/knowledge-base/")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_list_articles_returns_all_active(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        for category in ["general", "network", "email"]:
            await client.post("/api/v1/knowledge-base/", json={
                "title": f"{category} guide", "category": category,
                "problem_description": "p", "solution_steps": "s",
            })

    response = await client.get("/api/v1/knowledge-base/")
    assert response.status_code == 200
    assert len(response.json()) == 3


@pytest.mark.asyncio
async def test_list_articles_filter_by_category(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        await client.post("/api/v1/knowledge-base/", json={
            "title": "VPN Guide", "category": "vpn_issue",
            "problem_description": "vpn", "solution_steps": "reinstall",
        })
        await client.post("/api/v1/knowledge-base/", json={
            "title": "Email Guide", "category": "email",
            "problem_description": "email", "solution_steps": "reconfigure",
        })

    response = await client.get("/api/v1/knowledge-base/?category=vpn_issue")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["category"] == "vpn_issue"


@pytest.mark.asyncio
async def test_list_articles_inactive_excluded_by_default(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "To Delete", "category": "general",
            "problem_description": "p", "solution_steps": "s",
        })).json()

    await client.delete(f"/api/v1/knowledge-base/{created['id']}")

    response = await client.get("/api/v1/knowledge-base/")
    assert all(a["id"] != created["id"] for a in response.json())


@pytest.mark.asyncio
async def test_list_articles_active_only_false_shows_inactive(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "Deleted Article", "category": "general",
            "problem_description": "p", "solution_steps": "s",
        })).json()

    await client.delete(f"/api/v1/knowledge-base/{created['id']}")

    response = await client.get("/api/v1/knowledge-base/?active_only=false")
    ids = [a["id"] for a in response.json()]
    assert created["id"] in ids


# ---------------------------------------------------------------------------
# GET /api/v1/knowledge-base/{article_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_article_by_id(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "Specific Article", "category": "hardware",
            "problem_description": "p", "solution_steps": "s",
        })).json()

    response = await client.get(f"/api/v1/knowledge-base/{created['id']}")
    assert response.status_code == 200
    assert response.json()["title"] == "Specific Article"


@pytest.mark.asyncio
async def test_get_article_not_found(client):
    response = await client.get("/api/v1/knowledge-base/99999")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /api/v1/knowledge-base/{article_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_update_article_title(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "Old Title", "category": "general",
            "problem_description": "p", "solution_steps": "s",
        })).json()

        response = await client.patch(f"/api/v1/knowledge-base/{created['id']}", json={
            "title": "New Title",
        })

    assert response.status_code == 200
    assert response.json()["title"] == "New Title"


@pytest.mark.asyncio
async def test_update_article_recomputes_embedding_when_content_changes(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]) as mock_embed:
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "Original", "category": "general",
            "problem_description": "original problem", "solution_steps": "s",
        })).json()

        call_count_after_create = mock_embed.call_count

        await client.patch(f"/api/v1/knowledge-base/{created['id']}", json={
            "problem_description": "updated problem description",
        })

    assert mock_embed.call_count > call_count_after_create


@pytest.mark.asyncio
async def test_update_article_not_found(client):
    response = await client.patch("/api/v1/knowledge-base/99999", json={"title": "x"})
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/v1/knowledge-base/{article_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_article_returns_204(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "To Delete", "category": "general",
            "problem_description": "p", "solution_steps": "s",
        })).json()

    response = await client.delete(f"/api/v1/knowledge-base/{created['id']}")
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_delete_article_soft_deletes(client):
    with patch("app.api.routes.knowledge_base.get_embedding", return_value=[]):
        created = (await client.post("/api/v1/knowledge-base/", json={
            "title": "Soft Delete", "category": "general",
            "problem_description": "p", "solution_steps": "s",
        })).json()

    await client.delete(f"/api/v1/knowledge-base/{created['id']}")

    # Article still exists but is inactive
    response = await client.get(f"/api/v1/knowledge-base/{created['id']}")
    assert response.status_code == 200
    assert response.json()["is_active"] is False


@pytest.mark.asyncio
async def test_delete_article_not_found(client):
    response = await client.delete("/api/v1/knowledge-base/99999")
    assert response.status_code == 404
