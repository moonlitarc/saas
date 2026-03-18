"""
Integration tests for routers/settings.py.
Tests tenant settings retrieval and updates.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import make_settings_obj


@pytest.mark.asyncio
class TestGetSettings:
    async def test_get_settings_success(self, client, mock_db):
        settings = make_settings_obj()
        result = MagicMock()
        result.scalar_one_or_none.return_value = settings
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["business_name"] == "Radiance MedSpa"
        assert data["ai_model"] == "gemini-2.0-flash"
        assert data["ai_voice"] == "alloy"
        assert data["ai_temperature"] == 0.7
        assert data["review_gating_threshold"] == 4
        assert data["auto_reply_enabled"] is True

    async def test_get_settings_not_found(self, client, mock_db):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/settings")
        assert response.status_code == 404


@pytest.mark.asyncio
class TestUpdateSettings:
    async def test_update_settings_partial(self, client, mock_db):
        settings = make_settings_obj()
        result = MagicMock()
        result.scalar_one_or_none.return_value = settings
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.patch("/api/v1/settings", json={
            "ai_greeting": "Welcome to Radiance MedSpa, how can I help?",
            "ai_temperature": 0.5,
        })
        assert response.status_code == 200

    async def test_update_settings_not_found(self, client, mock_db):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.patch("/api/v1/settings", json={
            "ai_greeting": "Hello",
        })
        assert response.status_code == 404
