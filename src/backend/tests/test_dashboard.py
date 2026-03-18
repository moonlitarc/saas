"""
Integration tests for routers/dashboard.py.
Tests dashboard statistics and recent activity endpoints.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import make_lead


@pytest.mark.asyncio
class TestDashboardStats:
    async def test_get_stats(self, client, mock_db):
        call_count = 0
        async def mock_execute(query):
            nonlocal call_count
            call_count += 1
            result = MagicMock()
            # Returns: total_leads, total_bookings, total_calls, total_reviews, avg_rating
            values = [48, 32, 156, 24, 4.6]
            if call_count <= len(values):
                result.scalar.return_value = values[call_count - 1]
            else:
                result.scalar.return_value = 0
            return result

        mock_db.execute = mock_execute

        response = await client.get("/api/v1/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_leads"] == 48
        assert data["total_bookings"] == 32
        assert data["total_calls"] == 156
        assert data["total_reviews"] == 24
        assert data["avg_rating"] == 4.6
        assert data["conversion_rate"] > 0

    async def test_stats_empty_database(self, client, mock_db):
        result = MagicMock()
        result.scalar.return_value = 0
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_leads"] == 0
        assert data["conversion_rate"] == 0.0


@pytest.mark.asyncio
class TestRecentLeads:
    async def test_recent_leads(self, client, mock_db):
        leads = [make_lead(), make_lead()]
        scalars_mock = MagicMock()
        scalars_mock.all.return_value = leads

        result = MagicMock()
        result.scalars.return_value = scalars_mock
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/dashboard/recent-leads")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2

    async def test_recent_leads_empty(self, client, mock_db):
        scalars_mock = MagicMock()
        scalars_mock.all.return_value = []

        result = MagicMock()
        result.scalars.return_value = scalars_mock
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/dashboard/recent-leads")
        assert response.status_code == 200
        assert response.json() == []


@pytest.mark.asyncio
class TestRecentCalls:
    async def test_recent_calls(self, client, mock_db):
        scalars_mock = MagicMock()
        scalars_mock.all.return_value = []

        result = MagicMock()
        result.scalars.return_value = scalars_mock
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/dashboard/recent-calls")
        assert response.status_code == 200
        assert response.json() == []
