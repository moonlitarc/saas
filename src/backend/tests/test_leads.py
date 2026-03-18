"""
Integration tests for routers/leads.py.
Tests CRUD operations, filtering, pagination, and review trigger.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import TEST_LEAD_ID, make_lead


@pytest.mark.asyncio
class TestListLeads:
    async def test_list_leads_success(self, client, mock_db):
        lead = make_lead()
        scalars_mock = MagicMock()
        scalars_mock.all.return_value = [lead]

        call_count = 0
        async def mock_execute(query):
            nonlocal call_count
            call_count += 1
            result = MagicMock()
            if call_count == 1:
                # Count query
                result.scalar.return_value = 1
            else:
                # Leads query
                result.scalars.return_value = scalars_mock
            return result

        mock_db.execute = mock_execute

        response = await client.get("/api/v1/leads")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["customer_name"] == "Sarah Johnson"

    async def test_list_leads_empty(self, client, mock_db):
        scalars_mock = MagicMock()
        scalars_mock.all.return_value = []

        call_count = 0
        async def mock_execute(query):
            nonlocal call_count
            call_count += 1
            result = MagicMock()
            if call_count == 1:
                result.scalar.return_value = 0
            else:
                result.scalars.return_value = scalars_mock
            return result

        mock_db.execute = mock_execute

        response = await client.get("/api/v1/leads")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["items"] == []

    async def test_list_leads_pagination(self, client, mock_db):
        scalars_mock = MagicMock()
        scalars_mock.all.return_value = []

        call_count = 0
        async def mock_execute(query):
            nonlocal call_count
            call_count += 1
            result = MagicMock()
            if call_count == 1:
                result.scalar.return_value = 50
            else:
                result.scalars.return_value = scalars_mock
            return result

        mock_db.execute = mock_execute

        response = await client.get("/api/v1/leads?page=3&per_page=10")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 50
        assert data["page"] == 3
        assert data["per_page"] == 10
        assert data["pages"] == 5

    async def test_list_leads_unauthorized(self):
        """Requests without auth should be rejected."""
        from main import app
        from httpx import ASGITransport, AsyncClient

        # Clear overrides to test real auth
        app.dependency_overrides.clear()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            response = await ac.get("/api/v1/leads")
        assert response.status_code in (401, 422)


@pytest.mark.asyncio
class TestCreateLead:
    async def test_create_lead_success(self, client, mock_db):
        lead = make_lead()
        mock_db.refresh = AsyncMock(return_value=None)

        # Customer lookup returns None (new customer)
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result)

        # After flush, refresh returns the lead
        async def side_effect(obj):
            obj.id = lead.id
            obj.customer_name = "Sarah Johnson"
            obj.customer_phone = "(555) 234-5678"
            obj.customer_email = "sarah.j@email.com"
            obj.status = "new"
            obj.source = "manual"
            obj.service_requested = "Botox Consultation"
            obj.appointment_date = None
            obj.booking_url = None
            obj.ai_summary = None
            obj.ai_intent = "booking"
            obj.notes = None
            obj.created_at = lead.created_at
            obj.updated_at = lead.updated_at

        mock_db.refresh = AsyncMock(side_effect=side_effect)

        response = await client.post("/api/v1/leads", json={
            "customer_name": "Sarah Johnson",
            "customer_phone": "(555) 234-5678",
            "customer_email": "sarah.j@email.com",
            "service_requested": "Botox Consultation",
            "source": "manual",
        })
        assert response.status_code == 201
        data = response.json()
        assert data["customer_name"] == "Sarah Johnson"
        assert data["source"] == "manual"


@pytest.mark.asyncio
class TestGetLead:
    async def test_get_lead_success(self, client, mock_db):
        lead = make_lead()
        result = MagicMock()
        result.scalar_one_or_none.return_value = lead
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get(f"/api/v1/leads/{TEST_LEAD_ID}")
        assert response.status_code == 200
        data = response.json()
        assert data["customer_name"] == "Sarah Johnson"
        assert data["source"] == "voice_call"

    async def test_get_lead_not_found(self, client, mock_db):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get(f"/api/v1/leads/{TEST_LEAD_ID}")
        assert response.status_code == 404


@pytest.mark.asyncio
class TestDeleteLead:
    async def test_delete_lead_success(self, client, mock_db):
        lead = make_lead()
        result = MagicMock()
        result.scalar_one_or_none.return_value = lead
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.delete(f"/api/v1/leads/{TEST_LEAD_ID}")
        assert response.status_code == 204

    async def test_delete_lead_not_found(self, client, mock_db):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.delete(f"/api/v1/leads/{TEST_LEAD_ID}")
        assert response.status_code == 404
