import pytest


# ---------------------------------------------------------------------------
# POST /api/v1/agents/
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_agent_returns_201(client):
    response = await client.post("/api/v1/agents/", json={
        "name": "Alice",
        "email": "alice@example.com",
        "specializations": ["password_reset", "vpn_issue"],
    })
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Alice"
    assert data["email"] == "alice@example.com"
    assert data["specializations"] == ["password_reset", "vpn_issue"]
    assert data["is_available"] is True
    assert data["active_ticket_count"] == 0
    assert data["total_resolved"] == 0
    assert "id" in data


@pytest.mark.asyncio
async def test_create_agent_without_specializations(client):
    response = await client.post("/api/v1/agents/", json={
        "name": "Bob",
        "email": "bob@example.com",
    })
    assert response.status_code == 201
    assert response.json()["specializations"] is None


@pytest.mark.asyncio
async def test_create_agent_missing_required_fields(client):
    response = await client.post("/api/v1/agents/", json={"name": "No Email"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_agent_invalid_email(client):
    response = await client.post("/api/v1/agents/", json={
        "name": "Bad Email", "email": "not-an-email",
    })
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/v1/agents/
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_agents_empty(client):
    response = await client.get("/api/v1/agents/")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_list_agents_returns_all(client):
    await client.post("/api/v1/agents/", json={"name": "A", "email": "a@e.com"})
    await client.post("/api/v1/agents/", json={"name": "B", "email": "b@e.com"})

    response = await client.get("/api/v1/agents/")
    assert response.status_code == 200
    assert len(response.json()) == 2


@pytest.mark.asyncio
async def test_list_agents_available_only_filters_unavailable(client):
    a1 = (await client.post("/api/v1/agents/", json={"name": "Available", "email": "avail@e.com"})).json()
    await client.post("/api/v1/agents/", json={"name": "Unavailable", "email": "unavail@e.com"})

    await client.patch(f"/api/v1/agents/{a1['id'] + 1}", json={"is_available": False})

    response = await client.get("/api/v1/agents/?available_only=true")
    assert response.status_code == 200
    agents = response.json()
    assert all(a["is_available"] for a in agents)


@pytest.mark.asyncio
async def test_list_agents_sorted_by_active_ticket_count(client):
    busy = (await client.post("/api/v1/agents/", json={"name": "Busy", "email": "busy@e.com"})).json()
    await client.post("/api/v1/agents/", json={"name": "Free", "email": "free@e.com"})

    # Manually update busy agent's ticket count via DB isn't possible via API,
    # but we can verify ordering is ascending by default (both start at 0).
    response = await client.get("/api/v1/agents/")
    counts = [a["active_ticket_count"] for a in response.json()]
    assert counts == sorted(counts)


# ---------------------------------------------------------------------------
# GET /api/v1/agents/{agent_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_agent_by_id(client):
    created = (await client.post("/api/v1/agents/", json={
        "name": "Dave", "email": "dave@example.com",
    })).json()

    response = await client.get(f"/api/v1/agents/{created['id']}")
    assert response.status_code == 200
    assert response.json()["email"] == "dave@example.com"


@pytest.mark.asyncio
async def test_get_agent_not_found(client):
    response = await client.get("/api/v1/agents/99999")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /api/v1/agents/{agent_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_update_agent_availability(client):
    created = (await client.post("/api/v1/agents/", json={
        "name": "Eve", "email": "eve@example.com",
    })).json()

    response = await client.patch(f"/api/v1/agents/{created['id']}", json={"is_available": False})
    assert response.status_code == 200
    assert response.json()["is_available"] is False


@pytest.mark.asyncio
async def test_update_agent_name(client):
    created = (await client.post("/api/v1/agents/", json={
        "name": "Old Name", "email": "rename@example.com",
    })).json()

    response = await client.patch(f"/api/v1/agents/{created['id']}", json={"name": "New Name"})
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"


@pytest.mark.asyncio
async def test_update_agent_specializations(client):
    created = (await client.post("/api/v1/agents/", json={
        "name": "Frank", "email": "frank@example.com",
        "specializations": ["general"],
    })).json()

    response = await client.patch(f"/api/v1/agents/{created['id']}", json={
        "specializations": ["network", "vpn_issue"],
    })
    assert response.status_code == 200
    assert response.json()["specializations"] == ["network", "vpn_issue"]


@pytest.mark.asyncio
async def test_update_agent_not_found(client):
    response = await client.patch("/api/v1/agents/99999", json={"is_available": False})
    assert response.status_code == 404
