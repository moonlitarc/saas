"""
Integration tests for routers/billing.py.
Tests plan listing, subscription retrieval, and Stripe webhook handling.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.conftest import make_subscription


@pytest.mark.asyncio
class TestListPlans:
    async def test_list_plans_returns_three(self, client):
        response = await client.get("/api/v1/billing/plans")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

        plan_names = [p["plan"] for p in data]
        assert "starter" in plan_names
        assert "professional" in plan_names
        assert "enterprise" in plan_names

    async def test_plan_pricing(self, client):
        response = await client.get("/api/v1/billing/plans")
        data = response.json()

        pricing = {p["plan"]: p["price"] for p in data}
        assert pricing["starter"] == 99.0
        assert pricing["professional"] == 249.0
        assert pricing["enterprise"] == 499.0

    async def test_plan_features_not_empty(self, client):
        response = await client.get("/api/v1/billing/plans")
        data = response.json()
        for plan in data:
            assert len(plan["features"]) > 0
            assert len(plan["limits"]) > 0


@pytest.mark.asyncio
class TestGetSubscription:
    async def test_get_subscription_success(self, client, mock_db):
        sub = make_subscription()
        result = MagicMock()
        result.scalar_one_or_none.return_value = sub
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/billing/subscription")
        assert response.status_code == 200
        data = response.json()
        assert data["plan"] == "starter"
        assert data["status"] == "trialing"
        assert data["max_calls"] == 100

    async def test_get_subscription_not_found(self, client, mock_db):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=result)

        response = await client.get("/api/v1/billing/subscription")
        assert response.status_code == 404


@pytest.mark.asyncio
class TestCheckout:
    @patch("routers.billing.stripe")
    async def test_create_checkout_session(self, mock_stripe, client, mock_db):
        sub = make_subscription()
        result = MagicMock()
        result.scalar_one_or_none.return_value = sub
        mock_db.execute = AsyncMock(return_value=result)

        mock_stripe.checkout.Session.create.return_value = MagicMock(
            url="https://checkout.stripe.com/session/test",
            id="cs_test_123",
        )

        response = await client.post("/api/v1/billing/checkout", json={
            "plan": "professional",
            "success_url": "https://app.moonlitarc.com/billing?success=true",
            "cancel_url": "https://app.moonlitarc.com/billing",
        })
        assert response.status_code == 200
        data = response.json()
        assert "checkout_url" in data
        assert "session_id" in data

    async def test_checkout_invalid_plan(self, client, mock_db):
        response = await client.post("/api/v1/billing/checkout", json={
            "plan": "invalid_plan",
            "success_url": "https://app.moonlitarc.com/success",
            "cancel_url": "https://app.moonlitarc.com/cancel",
        })
        assert response.status_code == 422


@pytest.mark.asyncio
class TestStripeWebhook:
    async def test_webhook_invalid_signature(self, client):
        response = await client.post(
            "/api/v1/billing/webhook",
            content=b'{"type":"checkout.session.completed"}',
            headers={"stripe-signature": "invalid_sig"},
        )
        assert response.status_code == 400
