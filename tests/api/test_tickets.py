import pytest
from unittest.mock import AsyncMock, patch


# ---------------------------------------------------------------------------
# POST /api/v1/tickets/
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_ticket_returns_201(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        response = await client.post("/api/v1/tickets/", json={
            "title": "Cannot login",
            "description": "My account is locked",
            "reporter_email": "user@example.com",
        })

    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Cannot login"
    assert data["status"] == "open"
    assert data["priority"] == "medium"
    assert "id" in data
    assert data["events"] == []


@pytest.mark.asyncio
async def test_create_ticket_with_optional_fields(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        response = await client.post("/api/v1/tickets/", json={
            "title": "VPN issue",
            "description": "VPN not working",
            "reporter_email": "ops@company.com",
            "reporter_name": "Alice Smith",
            "external_id": "EXT-001",
        })

    assert response.status_code == 201
    data = response.json()
    assert data["reporter_name"] == "Alice Smith"
    assert data["external_id"] == "EXT-001"


@pytest.mark.asyncio
async def test_create_ticket_missing_required_fields(client):
    response = await client.post("/api/v1/tickets/", json={"title": "No email"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_ticket_invalid_email(client):
    response = await client.post("/api/v1/tickets/", json={
        "title": "Test", "description": "Test", "reporter_email": "not-an-email",
    })
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/v1/tickets/
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_tickets_empty(client):
    response = await client.get("/api/v1/tickets/")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_list_tickets_returns_all(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        for i in range(3):
            await client.post("/api/v1/tickets/", json={
                "title": f"Ticket {i}", "description": f"Desc {i}",
                "reporter_email": f"user{i}@example.com",
            })

    response = await client.get("/api/v1/tickets/")
    assert response.status_code == 200
    assert len(response.json()) == 3


@pytest.mark.asyncio
async def test_list_tickets_filter_by_status(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        created = (await client.post("/api/v1/tickets/", json={
            "title": "Open ticket", "description": "d", "reporter_email": "a@b.com",
        })).json()

    # Update one ticket to resolved
    await client.patch(f"/api/v1/tickets/{created['id']}", json={"status": "resolved"})

    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        await client.post("/api/v1/tickets/", json={
            "title": "Still open", "description": "d", "reporter_email": "c@d.com",
        })

    response = await client.get("/api/v1/tickets/?status=open")
    assert response.status_code == 200
    assert all(t["status"] == "open" for t in response.json())


@pytest.mark.asyncio
async def test_list_tickets_pagination(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        for i in range(5):
            await client.post("/api/v1/tickets/", json={
                "title": f"T{i}", "description": "d", "reporter_email": f"u{i}@e.com",
            })

    response = await client.get("/api/v1/tickets/?limit=2&offset=0")
    assert response.status_code == 200
    assert len(response.json()) == 2

    response2 = await client.get("/api/v1/tickets/?limit=2&offset=2")
    assert len(response2.json()) == 2

    # IDs should differ between pages
    ids_page1 = {t["id"] for t in response.json()}
    ids_page2 = {t["id"] for t in response2.json()}
    assert ids_page1.isdisjoint(ids_page2)


# ---------------------------------------------------------------------------
# GET /api/v1/tickets/{ticket_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_ticket_by_id(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        created = (await client.post("/api/v1/tickets/", json={
            "title": "Specific ticket", "description": "d", "reporter_email": "x@y.com",
        })).json()

    response = await client.get(f"/api/v1/tickets/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert response.json()["title"] == "Specific ticket"


@pytest.mark.asyncio
async def test_get_ticket_not_found(client):
    response = await client.get("/api/v1/tickets/99999")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /api/v1/tickets/{ticket_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_update_ticket_status(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        created = (await client.post("/api/v1/tickets/", json={
            "title": "Test", "description": "d", "reporter_email": "x@y.com",
        })).json()

    response = await client.patch(f"/api/v1/tickets/{created['id']}", json={"status": "resolved"})
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"


@pytest.mark.asyncio
async def test_update_ticket_resolution_notes(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        created = (await client.post("/api/v1/tickets/", json={
            "title": "Test", "description": "d", "reporter_email": "x@y.com",
        })).json()

    response = await client.patch(f"/api/v1/tickets/{created['id']}", json={
        "resolution_notes": "Issue resolved by restarting the service."
    })
    assert response.status_code == 200
    assert response.json()["resolution_notes"] == "Issue resolved by restarting the service."


@pytest.mark.asyncio
async def test_update_ticket_not_found(client):
    response = await client.patch("/api/v1/tickets/99999", json={"status": "closed"})
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/v1/tickets/{ticket_id}/reprocess
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reprocess_ticket_resets_status(client):
    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        created = (await client.post("/api/v1/tickets/", json={
            "title": "Test", "description": "d", "reporter_email": "x@y.com",
        })).json()

    # Move to resolved
    await client.patch(f"/api/v1/tickets/{created['id']}", json={"status": "resolved"})

    with patch("app.api.routes.tickets._process_in_background", new_callable=AsyncMock):
        response = await client.post(f"/api/v1/tickets/{created['id']}/reprocess")

    assert response.status_code == 200
    assert response.json()["status"] == "open"
    assert response.json()["auto_resolution_attempts"] == 0


@pytest.mark.asyncio
async def test_reprocess_ticket_not_found(client):
    response = await client.post("/api/v1/tickets/99999/reprocess")
    assert response.status_code == 404
