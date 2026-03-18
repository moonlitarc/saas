"""
Shared pytest fixtures for MoonLIT Arc test suite.
Provides test app, async client, mock DB sessions, and auth headers.
"""
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.security import create_access_token, hash_password


# ---- Test settings override ----

TEST_SETTINGS = {
    "APP_NAME": "MoonLIT Arc Test",
    "ENVIRONMENT": "testing",
    "DATABASE_URL": "sqlite+aiosqlite:///./test.db",
    "JWT_SECRET_KEY": "test-secret-key-not-for-production",
    "JWT_ALGORITHM": "HS256",
    "ACCESS_TOKEN_EXPIRE_MINUTES": 60,
    "REFRESH_TOKEN_EXPIRE_DAYS": 30,
    "VAPI_SERVER_SECRET": "test-vapi-secret",
    "STRIPE_SECRET_KEY": "sk_test_fake",
    "STRIPE_WEBHOOK_SECRET": "whsec_test_fake",
    "STRIPE_STARTER_PRICE_ID": "price_fake_starter",
    "STRIPE_PROFESSIONAL_PRICE_ID": "price_fake_professional",
    "STRIPE_ENTERPRISE_PRICE_ID": "price_fake_enterprise",
    "ALLOWED_ORIGINS": "http://localhost:3000",
    "LOG_LEVEL": "WARNING",
}


@pytest.fixture(autouse=True)
def _patch_settings(monkeypatch):
    """Override settings with test values for every test."""
    for key, value in TEST_SETTINGS.items():
        monkeypatch.setenv(key, str(value))
    # Clear cached settings
    from core.config import get_settings
    get_settings.cache_clear()


# ---- Test IDs ----

TEST_TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
TEST_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
TEST_LEAD_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")
TEST_SUBSCRIPTION_ID = uuid.UUID("00000000-0000-0000-0000-000000000004")


# ---- Mock models ----

def make_user(
    user_id=TEST_USER_ID,
    tenant_id=TEST_TENANT_ID,
    email="admin@radiancemedspa.com",
    role="admin",
    is_active=True,
):
    user = MagicMock()
    user.id = user_id
    user.tenant_id = tenant_id
    user.email = email
    user.full_name = "Test Admin"
    user.role = role
    user.is_active = is_active
    user.password_hash = hash_password("SecurePass123")
    user.last_login = None
    user.created_at = datetime(2026, 1, 15, tzinfo=timezone.utc)
    return user


def make_tenant(
    tenant_id=TEST_TENANT_ID,
    name="Radiance MedSpa",
    slug="radiance-medspa",
    schema_name="tenant_radiance_medspa",
    is_active=True,
):
    tenant = MagicMock()
    tenant.id = tenant_id
    tenant.name = name
    tenant.slug = slug
    tenant.schema_name = schema_name
    tenant.business_type = "medspa"
    tenant.phone_number = "(555) 100-2000"
    tenant.email = "admin@radiancemedspa.com"
    tenant.timezone = "America/New_York"
    tenant.is_active = is_active
    tenant.created_at = datetime(2026, 1, 15, tzinfo=timezone.utc)
    return tenant


def make_subscription(
    sub_id=TEST_SUBSCRIPTION_ID,
    tenant_id=TEST_TENANT_ID,
    plan="starter",
    status="trialing",
):
    sub = MagicMock()
    sub.id = sub_id
    sub.tenant_id = tenant_id
    sub.plan = plan
    sub.status = status
    sub.stripe_customer_id = "cus_test123"
    sub.stripe_subscription_id = "sub_test123"
    sub.monthly_calls = 12
    sub.monthly_sms = 45
    sub.monthly_reviews = 8
    sub.max_calls = 100
    sub.max_sms = 200
    sub.max_reviews = 50
    sub.current_period_start = datetime(2026, 3, 1, tzinfo=timezone.utc)
    sub.current_period_end = datetime(2026, 4, 1, tzinfo=timezone.utc)
    return sub


def make_lead(
    lead_id=TEST_LEAD_ID,
    status="new",
    source="voice_call",
):
    lead = MagicMock()
    lead.id = lead_id
    lead.customer_id = uuid.UUID("00000000-0000-0000-0000-000000000010")
    lead.customer_name = "Sarah Johnson"
    lead.customer_phone = "(555) 234-5678"
    lead.customer_email = "sarah.j@email.com"
    lead.status = status
    lead.source = source
    lead.service_requested = "Botox Consultation"
    lead.appointment_date = None
    lead.booking_url = None
    lead.ai_summary = "Customer inquired about botox pricing and availability"
    lead.ai_intent = "booking"
    lead.notes = None
    lead.created_at = datetime(2026, 3, 15, 10, 30, tzinfo=timezone.utc)
    lead.updated_at = datetime(2026, 3, 15, 10, 30, tzinfo=timezone.utc)
    return lead


def make_settings_obj():
    s = MagicMock()
    s.id = uuid.UUID("00000000-0000-0000-0000-000000000005")
    s.ai_greeting = "Thank you for calling Radiance MedSpa."
    s.ai_model = "gemini-2.0-flash"
    s.ai_voice = "alloy"
    s.ai_temperature = 0.7
    s.business_name = "Radiance MedSpa"
    s.business_description = "Premier medical spa"
    s.services_and_pricing = {"Botox": "$12/unit", "Filler": "$650/syringe"}
    s.faq = {"parking": "Free valet parking available"}
    s.operating_hours = {"monday": {"open": "09:00", "close": "18:00"}}
    s.review_gating_threshold = 4
    s.review_delay_hours = 2
    s.auto_reply_enabled = True
    s.google_review_link = "https://g.page/radiance-medspa/review"
    s.notify_email = True
    s.notify_sms = True
    s.notification_phone = "(555) 100-2000"
    s.notification_email = "admin@radiancemedspa.com"
    s.updated_at = datetime(2026, 3, 10, tzinfo=timezone.utc)
    return s


# ---- Auth helpers ----

def build_auth_token(
    user_id=TEST_USER_ID,
    email="admin@radiancemedspa.com",
    role="admin",
    tenant_id=TEST_TENANT_ID,
    schema="tenant_radiance_medspa",
):
    return create_access_token({
        "sub": str(user_id),
        "email": email,
        "role": role,
        "tenant_id": str(tenant_id),
        "tenant_schema": schema,
    })


@pytest.fixture()
def auth_headers():
    token = build_auth_token()
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers():
    token = build_auth_token(role="admin")
    return {"Authorization": f"Bearer {token}"}


# ---- Mock database session ----

@pytest.fixture()
def mock_db():
    """
    Returns an AsyncMock session.
    Tests configure return values like:
        mock_db.execute.return_value.scalar_one_or_none.return_value = make_user()
    """
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.delete = AsyncMock()
    session.add = MagicMock()
    return session


# ---- Test app + client ----

@pytest_asyncio.fixture()
async def client(mock_db, auth_headers) -> AsyncGenerator[AsyncClient, None]:
    """
    Async HTTP client with dependency overrides.
    The mock_db is injected for both get_db and get_master_session.
    """
    from core.deps import get_current_user, get_db
    from core.database import get_master_session
    from main import app

    async def _override_db():
        yield mock_db

    async def _override_user():
        return {
            "sub": str(TEST_USER_ID),
            "email": "admin@radiancemedspa.com",
            "role": "admin",
            "tenant_id": str(TEST_TENANT_ID),
            "tenant_schema": "tenant_radiance_medspa",
        }

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_master_session] = _override_db
    app.dependency_overrides[get_current_user] = _override_user

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=auth_headers) as ac:
        yield ac

    app.dependency_overrides.clear()
