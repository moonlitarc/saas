"""
Integration tests for routers/auth.py.
Tests login, registration, and token refresh endpoints.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from tests.conftest import (
    TEST_TENANT_ID,
    TEST_USER_ID,
    make_tenant,
    make_user,
    make_subscription,
)


@pytest.fixture()
def _auth_app():
    """App without user auth override (for testing login/register)."""
    from core.database import get_master_session
    from main import app

    mock_session = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()
    mock_session.add = MagicMock()

    async def _override_db():
        yield mock_session

    app.dependency_overrides[get_master_session] = _override_db
    yield app, mock_session
    app.dependency_overrides.clear()


@pytest_asyncio.fixture()
async def auth_client(_auth_app):
    app, mock_session = _auth_app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, mock_session


@pytest.mark.asyncio
class TestLogin:
    async def test_login_success(self, auth_client):
        client, mock_session = auth_client
        user = make_user()
        tenant = make_tenant()

        # First execute returns user, second returns tenant
        call_count = 0
        async def mock_execute(query):
            nonlocal call_count
            call_count += 1
            result = MagicMock()
            if call_count == 1:
                result.scalar_one_or_none.return_value = user
            elif call_count == 2:
                result.scalar_one_or_none.return_value = tenant
            return result

        mock_session.execute = mock_execute

        response = await client.post("/api/v1/auth/login", json={
            "email": "admin@radiancemedspa.com",
            "password": "SecurePass123",
        })
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0

    async def test_login_invalid_password(self, auth_client):
        client, mock_session = auth_client
        user = make_user()

        result = MagicMock()
        result.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result)

        response = await client.post("/api/v1/auth/login", json={
            "email": "admin@radiancemedspa.com",
            "password": "WrongPassword",
        })
        assert response.status_code == 401
        assert "Invalid email or password" in response.json()["detail"]

    async def test_login_user_not_found(self, auth_client):
        client, mock_session = auth_client

        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result)

        response = await client.post("/api/v1/auth/login", json={
            "email": "nonexistent@test.com",
            "password": "anypass",
        })
        assert response.status_code == 401

    async def test_login_inactive_user(self, auth_client):
        client, mock_session = auth_client
        user = make_user(is_active=False)

        result = MagicMock()
        result.scalar_one_or_none.return_value = user
        mock_session.execute = AsyncMock(return_value=result)

        response = await client.post("/api/v1/auth/login", json={
            "email": "admin@radiancemedspa.com",
            "password": "SecurePass123",
        })
        assert response.status_code == 403
        assert "disabled" in response.json()["detail"].lower()

    async def test_login_missing_fields(self, auth_client):
        client, _ = auth_client
        response = await client.post("/api/v1/auth/login", json={})
        assert response.status_code == 422


@pytest.mark.asyncio
class TestRegister:
    @patch("routers.auth.create_tenant_schema", new_callable=AsyncMock)
    async def test_register_success(self, mock_schema, auth_client):
        client, mock_session = auth_client

        # No existing user or tenant
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result)

        # Mock the tenant session context manager
        with patch("routers.auth.get_tenant_session", create=True) as mock_ts:
            mock_tenant_session = AsyncMock()
            mock_tenant_session.add = MagicMock()
            mock_ts.return_value.__aenter__ = AsyncMock(return_value=mock_tenant_session)
            mock_ts.return_value.__aexit__ = AsyncMock(return_value=False)

            response = await client.post("/api/v1/auth/register", json={
                "business_name": "Bright Smile Dental",
                "business_type": "dental",
                "email": "admin@brightsmile.com",
                "password": "SecurePass123",
                "full_name": "Dr. Smith",
                "phone_number": "(555) 300-4000",
            })

        assert response.status_code == 201
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    async def test_register_duplicate_email(self, auth_client):
        client, mock_session = auth_client

        existing_user = make_user()
        result = MagicMock()
        result.scalar_one_or_none.return_value = existing_user
        mock_session.execute = AsyncMock(return_value=result)

        response = await client.post("/api/v1/auth/register", json={
            "business_name": "New Business",
            "business_type": "medspa",
            "email": "admin@radiancemedspa.com",
            "password": "SecurePass123",
            "full_name": "Test User",
        })
        assert response.status_code == 409

    async def test_register_invalid_business_type(self, auth_client):
        client, _ = auth_client
        response = await client.post("/api/v1/auth/register", json={
            "business_name": "Some Business",
            "business_type": "restaurant",  # Not medspa or dental
            "email": "test@test.com",
            "password": "SecurePass123",
            "full_name": "Test User",
        })
        assert response.status_code == 422

    async def test_register_short_password(self, auth_client):
        client, _ = auth_client
        response = await client.post("/api/v1/auth/register", json={
            "business_name": "Some Business",
            "business_type": "medspa",
            "email": "test@test.com",
            "password": "short",  # Less than 8 chars
            "full_name": "Test User",
        })
        assert response.status_code == 422


@pytest.mark.asyncio
class TestRefreshToken:
    async def test_refresh_invalid_token(self, auth_client):
        client, _ = auth_client
        response = await client.post("/api/v1/auth/refresh", json={
            "refresh_token": "invalid.token.here",
        })
        assert response.status_code == 401
