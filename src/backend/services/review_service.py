"""
Review service.
Google Business review sync, auto-reply, review gating, and request sending.
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from models.tenant_models import (
    Customer,
    GoogleReview,
    ReviewRequest,
    ReviewRequestStatus,
    TenantSettings,
)

logger = logging.getLogger("moonlit.review_service")
settings = get_settings()


async def sync_google_reviews(db: AsyncSession, tenant_id: str) -> int:
    """Sync reviews from Google Business Profile."""
    from core.database import get_master_session
    from models.master_models import Tenant

    # Get tenant Google credentials
    async for master_db in get_master_session():
        result = await master_db.execute(select(Tenant).where(Tenant.id == tenant_id))
        tenant = result.scalar_one_or_none()
        break

    if not tenant or not tenant.google_access_token or not tenant.google_business_account_id:
        logger.warning("Google Business not configured for tenant %s", tenant_id)
        return 0

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://mybusiness.googleapis.com/v4/accounts/{tenant.google_business_account_id}/locations/-/reviews",
                headers={"Authorization": f"Bearer {tenant.google_access_token}"},
                timeout=15.0,
            )
            response.raise_for_status()
            data = response.json()

        new_count = 0
        for review_data in data.get("reviews", []):
            review_id = review_data.get("reviewId", "")

            existing = await db.execute(
                select(GoogleReview).where(GoogleReview.google_review_id == review_id)
            )
            if existing.scalar_one_or_none():
                continue

            review = GoogleReview(
                google_review_id=review_id,
                reviewer_name=review_data.get("reviewer", {}).get("displayName"),
                rating=_parse_rating(review_data.get("starRating", "FIVE")),
                comment=review_data.get("comment", ""),
                published_at=datetime.now(timezone.utc),
            )
            db.add(review)
            new_count += 1

            # Auto-reply if enabled
            settings_result = await db.execute(select(TenantSettings).limit(1))
            tenant_settings = settings_result.scalar_one_or_none()
            if tenant_settings and tenant_settings.auto_reply_enabled:
                reply = await _generate_auto_reply(review.rating, review.comment, tenant_settings)
                if reply:
                    success = await post_google_reply(review_id, reply, tenant_id)
                    if success:
                        review.reply = reply
                        review.replied_at = datetime.now(timezone.utc)
                        review.is_auto_replied = True

        await db.flush()
        logger.info("Synced %d new reviews for tenant %s", new_count, tenant_id)
        return new_count

    except Exception as e:
        logger.error("Google review sync failed: %s", e)
        return 0


async def post_google_reply(
    google_review_id: str, reply_text: str, tenant_id: str
) -> bool:
    """Post a reply to a Google review."""
    from core.database import get_master_session
    from models.master_models import Tenant

    async for db in get_master_session():
        result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
        tenant = result.scalar_one_or_none()
        break

    if not tenant or not tenant.google_access_token:
        return False

    try:
        async with httpx.AsyncClient() as client:
            response = await client.put(
                f"https://mybusiness.googleapis.com/v4/accounts/{tenant.google_business_account_id}"
                f"/locations/-/reviews/{google_review_id}/reply",
                json={"comment": reply_text},
                headers={"Authorization": f"Bearer {tenant.google_access_token}"},
                timeout=10.0,
            )
            response.raise_for_status()
            return True
    except Exception as e:
        logger.error("Failed to post Google reply: %s", e)
        return False


async def send_review_request(db: AsyncSession, review_req: ReviewRequest) -> bool:
    """Send a review request to a customer via SMS or email."""
    # Get customer details
    result = await db.execute(
        select(Customer).where(Customer.id == review_req.customer_id)
    )
    customer = result.scalar_one_or_none()
    if not customer:
        return False

    # Get settings for review link and gating
    settings_result = await db.execute(select(TenantSettings).limit(1))
    tenant_settings = settings_result.scalar_one_or_none()

    review_link = tenant_settings.google_review_link if tenant_settings else None

    if review_req.channel == "sms" and customer.phone:
        from services.twilio_service import send_sms

        # Review gating: ask for internal rating first
        gating_url = f"https://app.moonlitarc.com/review/{review_req.id}"
        message = (
            f"Hi {customer.first_name}, thank you for visiting us! "
            f"We would love your feedback. Please rate your experience: {gating_url}"
        )
        result = await send_sms(customer.phone, message)

        if result.get("success"):
            review_req.status = ReviewRequestStatus.SENT
            review_req.sent_at = datetime.now(timezone.utc)
            await db.flush()
            return True

    elif review_req.channel == "email" and customer.email:
        from services.email_service import send_review_email

        gating_url = f"https://app.moonlitarc.com/review/{review_req.id}"
        success = await send_review_email(
            customer.email,
            customer.first_name,
            gating_url,
        )
        if success:
            review_req.status = ReviewRequestStatus.SENT
            review_req.sent_at = datetime.now(timezone.utc)
            await db.flush()
            return True

    return False


async def handle_review_gating(
    db: AsyncSession, request_id: str, rating: int
) -> dict:
    """
    Process review gating response.
    4-5 stars -> redirect to Google review
    1-3 stars -> collect private feedback
    """
    result = await db.execute(
        select(ReviewRequest).where(ReviewRequest.id == request_id)
    )
    review_req = result.scalar_one_or_none()
    if not review_req:
        return {"error": "Review request not found"}

    review_req.internal_rating = rating
    review_req.status = ReviewRequestStatus.COMPLETED
    review_req.completed_at = datetime.now(timezone.utc)

    settings_result = await db.execute(select(TenantSettings).limit(1))
    tenant_settings = settings_result.scalar_one_or_none()
    threshold = tenant_settings.review_gating_threshold if tenant_settings else 4

    if rating >= threshold:
        # Redirect to Google review
        google_link = tenant_settings.google_review_link if tenant_settings else "#"
        await db.flush()
        return {"action": "redirect", "url": google_link}
    else:
        # Collect private feedback
        await db.flush()
        return {"action": "feedback", "message": "Thank you for your feedback. We will use it to improve."}


async def _generate_auto_reply(
    rating: int, comment: Optional[str], tenant_settings: TenantSettings
) -> Optional[str]:
    """Generate an AI-powered auto-reply for a Google review."""
    try:
        import google.generativeai as genai

        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel("gemini-2.0-flash")

        business_name = tenant_settings.business_name or "our business"

        if rating >= 4:
            tone = "grateful, warm, and professional"
        else:
            tone = "empathetic, apologetic, and solution-oriented"

        prompt = f"""Write a brief Google review reply for {business_name}.
Rating: {rating}/5 stars
Review: {comment or 'No comment provided'}
Tone: {tone}
Keep it under 200 characters. Do not use emojis. Be professional."""

        response = model.generate_content(prompt)
        return response.text.strip()[:500]

    except Exception as e:
        logger.error("Auto-reply generation failed: %s", e)
        return None


def _parse_rating(star_rating: str) -> int:
    """Convert Google API star rating string to integer."""
    mapping = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}
    return mapping.get(star_rating, 5)
