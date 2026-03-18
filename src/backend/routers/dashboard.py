"""
Dashboard router.
Aggregated stats and recent activity for the tenant dashboard.
"""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.deps import get_current_user, get_db
from models.schemas import DashboardStats, VoiceCallResponse, LeadResponse
from models.tenant_models import GoogleReview, Lead, LeadStatus, VoiceCall

logger = logging.getLogger("moonlit.dashboard")
router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Get aggregated dashboard statistics."""
    total_leads = (await db.execute(
        select(func.count()).select_from(Lead)
    )).scalar() or 0

    total_bookings = (await db.execute(
        select(func.count()).where(Lead.status.in_([
            LeadStatus.BOOKED, LeadStatus.CONFIRMED,
            LeadStatus.COMPLETED, LeadStatus.CLOSED
        ]))
    )).scalar() or 0

    total_calls = (await db.execute(
        select(func.count()).select_from(VoiceCall)
    )).scalar() or 0

    total_reviews = (await db.execute(
        select(func.count()).select_from(GoogleReview)
    )).scalar() or 0

    avg_rating = (await db.execute(
        select(func.avg(GoogleReview.rating))
    )).scalar() or 0.0

    conversion_rate = (total_bookings / total_leads * 100) if total_leads > 0 else 0.0

    return DashboardStats(
        total_leads=total_leads,
        total_bookings=total_bookings,
        total_calls=total_calls,
        total_reviews=total_reviews,
        avg_rating=round(float(avg_rating), 2),
        conversion_rate=round(conversion_rate, 1),
        calls_this_month=total_calls,
        sms_this_month=0,
    )


@router.get("/recent-leads")
async def recent_leads(
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Get the 10 most recent leads."""
    result = await db.execute(
        select(Lead).order_by(Lead.created_at.desc()).limit(10)
    )
    leads = result.scalars().all()
    return [LeadResponse.model_validate(l) for l in leads]


@router.get("/recent-calls")
async def recent_calls(
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Get the 10 most recent voice calls."""
    result = await db.execute(
        select(VoiceCall).order_by(VoiceCall.started_at.desc()).limit(10)
    )
    calls = result.scalars().all()
    return [VoiceCallResponse.model_validate(c) for c in calls]
