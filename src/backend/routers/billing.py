"""
Billing router.
Stripe integration for subscription management, plan changes, and usage tracking.
"""
import logging
from typing import Annotated

import stripe
from fastapi import APIRouter, Depends, HTTPException, Header, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.database import get_master_session
from core.deps import get_current_user
from models.master_models import Subscription, SubscriptionPlan, SubscriptionStatus, Tenant
from models.schemas import (
    ChangePlanRequest,
    CreateCheckoutRequest,
    PlanDetails,
    SubscriptionResponse,
)

logger = logging.getLogger("moonlit.billing")
router = APIRouter(prefix="/api/v1/billing", tags=["Billing"])
settings = get_settings()

stripe.api_key = settings.STRIPE_SECRET_KEY

# Plan definitions
PLANS = {
    "starter": PlanDetails(
        plan="starter",
        name="Starter",
        price=99.00,
        features=[
            "AI Receptionist (Voice)",
            "Up to 100 calls/month",
            "200 SMS/month",
            "50 review requests/month",
            "Basic dashboard",
            "Email support",
        ],
        limits={"max_calls": 100, "max_sms": 200, "max_reviews": 50},
    ),
    "professional": PlanDetails(
        plan="professional",
        name="Professional",
        price=249.00,
        features=[
            "Everything in Starter",
            "Up to 500 calls/month",
            "1000 SMS/month",
            "200 review requests/month",
            "Google Business integration",
            "AI auto-reply to reviews",
            "WhatsApp messaging",
            "Priority support",
        ],
        limits={"max_calls": 500, "max_sms": 1000, "max_reviews": 200},
    ),
    "enterprise": PlanDetails(
        plan="enterprise",
        name="Enterprise",
        price=499.00,
        features=[
            "Everything in Professional",
            "Unlimited calls",
            "Unlimited SMS",
            "Unlimited review requests",
            "Custom AI voice",
            "Multi-location support",
            "Dedicated account manager",
            "API access",
            "Custom integrations",
        ],
        limits={"max_calls": 99999, "max_sms": 99999, "max_reviews": 99999},
    ),
}

# PRICE_ID_MAP dynamically loaded below


@router.get("/plans", response_model=list[PlanDetails])
async def list_plans():
    """Return available subscription plans with pricing."""
    return list(PLANS.values())


@router.get("/subscription", response_model=SubscriptionResponse)
async def get_subscription(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_master_session),
):
    """Get current tenant subscription details."""
    tenant_id = user.get("tenant_id")
    result = await db.execute(
        select(Subscription).where(Subscription.tenant_id == tenant_id)
    )
    sub = result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return SubscriptionResponse.model_validate(sub)


@router.post("/checkout")
async def create_checkout_session(
    data: CreateCheckoutRequest,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_master_session),
):
    """Create a Stripe Checkout session for a new subscription."""
    tenant_id = user.get("tenant_id")
    
    # Reload settings to ensure fresh values (particularly useful for testing overrides)
    current_settings = get_settings()
    price_id_map = {
        "starter": current_settings.STRIPE_STARTER_PRICE_ID,
        "professional": current_settings.STRIPE_PROFESSIONAL_PRICE_ID,
        "enterprise": current_settings.STRIPE_ENTERPRISE_PRICE_ID,
    }
    price_id = price_id_map.get(data.plan)
    if not price_id:
        raise HTTPException(status_code=400, detail="Invalid plan selected")

    result = await db.execute(
        select(Subscription).where(Subscription.tenant_id == tenant_id)
    )
    sub = result.scalar_one_or_none()

    # Create or retrieve Stripe customer
    customer_id = sub.stripe_customer_id if sub else None
    if not customer_id:
        tenant_result = await db.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = tenant_result.scalar_one_or_none()
        customer = stripe.Customer.create(
            email=user.get("email"),
            name=tenant.name if tenant else "",
            metadata={"tenant_id": str(tenant_id)},
        )
        customer_id = customer.id
        if sub:
            sub.stripe_customer_id = customer_id
            await db.commit()

    session = stripe.checkout.Session.create(
        customer=customer_id,
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=data.success_url + "?session_id={CHECKOUT_SESSION_ID}",
        cancel_url=data.cancel_url,
        metadata={"tenant_id": str(tenant_id), "plan": data.plan},
    )

    return {"checkout_url": session.url, "session_id": session.id}


@router.post("/portal")
async def create_portal_session(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_master_session),
):
    """Create a Stripe Customer Portal session for managing billing."""
    tenant_id = user.get("tenant_id")
    result = await db.execute(
        select(Subscription).where(Subscription.tenant_id == tenant_id)
    )
    sub = result.scalar_one_or_none()
    if not sub or not sub.stripe_customer_id:
        raise HTTPException(status_code=400, detail="No billing account found")

    session = stripe.billing_portal.Session.create(
        customer=sub.stripe_customer_id,
        return_url=f"{settings.ALLOWED_ORIGINS.split(',')[0]}/dashboard/billing",
    )
    return {"portal_url": session.url}


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_master_session),
):
    """Handle Stripe webhook events."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    event_type = event["type"]
    data = event["data"]["object"]

    logger.info("Stripe event: %s", event_type)

    if event_type == "checkout.session.completed":
        await _handle_checkout_completed(db, data)
    elif event_type == "customer.subscription.updated":
        await _handle_subscription_updated(db, data)
    elif event_type == "customer.subscription.deleted":
        await _handle_subscription_deleted(db, data)
    elif event_type == "invoice.payment_failed":
        await _handle_payment_failed(db, data)

    return {"status": "ok"}


async def _handle_checkout_completed(db: AsyncSession, data: dict) -> None:
    """Activate subscription after successful checkout."""
    tenant_id = data.get("metadata", {}).get("tenant_id")
    plan = data.get("metadata", {}).get("plan", "starter")
    subscription_id = data.get("subscription")
    customer_id = data.get("customer")

    if not tenant_id:
        return

    result = await db.execute(
        select(Subscription).where(Subscription.tenant_id == tenant_id)
    )
    sub = result.scalar_one_or_none()
    if sub:
        plan_config = PLANS.get(plan, PLANS["starter"])
        sub.plan = SubscriptionPlan(plan)
        sub.status = SubscriptionStatus.ACTIVE
        sub.stripe_subscription_id = subscription_id
        sub.stripe_customer_id = customer_id
        sub.max_calls = plan_config.limits["max_calls"]
        sub.max_sms = plan_config.limits["max_sms"]
        sub.max_reviews = plan_config.limits["max_reviews"]
        await db.commit()
        logger.info("Subscription activated: tenant=%s plan=%s", tenant_id, plan)


async def _handle_subscription_updated(db: AsyncSession, data: dict) -> None:
    """Update subscription status and period."""
    stripe_sub_id = data.get("id")
    result = await db.execute(
        select(Subscription).where(Subscription.stripe_subscription_id == stripe_sub_id)
    )
    sub = result.scalar_one_or_none()
    if sub:
        status_map = {
            "active": SubscriptionStatus.ACTIVE,
            "past_due": SubscriptionStatus.PAST_DUE,
            "canceled": SubscriptionStatus.CANCELLED,
            "trialing": SubscriptionStatus.TRIALING,
        }
        sub.status = status_map.get(data.get("status"), SubscriptionStatus.ACTIVE)
        await db.commit()


async def _handle_subscription_deleted(db: AsyncSession, data: dict) -> None:
    """Mark subscription as cancelled."""
    stripe_sub_id = data.get("id")
    result = await db.execute(
        select(Subscription).where(Subscription.stripe_subscription_id == stripe_sub_id)
    )
    sub = result.scalar_one_or_none()
    if sub:
        sub.status = SubscriptionStatus.CANCELLED
        await db.commit()
        logger.info("Subscription cancelled: %s", stripe_sub_id)


async def _handle_payment_failed(db: AsyncSession, data: dict) -> None:
    """Handle failed payment."""
    customer_id = data.get("customer")
    result = await db.execute(
        select(Subscription).where(Subscription.stripe_customer_id == customer_id)
    )
    sub = result.scalar_one_or_none()
    if sub:
        sub.status = SubscriptionStatus.PAST_DUE
        await db.commit()
        logger.warning("Payment failed for customer: %s", customer_id)
