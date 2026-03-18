"""
Reviews router.
Google Business review sync, review gating, auto-reply, and review request management.
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.deps import get_current_user, get_db
from models.schemas import (
    GoogleReviewResponse,
    PaginatedResponse,
    ReviewReplyRequest,
    ReviewRequestResponse,
)
from models.tenant_models import GoogleReview, ReviewRequest, ReviewRequestStatus

logger = logging.getLogger("moonlit.reviews")
router = APIRouter(prefix="/api/v1/reviews", tags=["Reviews"])


# ---- Google Reviews ----

@router.get("", response_model=PaginatedResponse)
async def list_reviews(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    rating: Optional[int] = Query(None, ge=1, le=5),
    has_reply: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """List Google reviews with filtering."""
    query = select(GoogleReview)

    if rating is not None:
        query = query.where(GoogleReview.rating == rating)
    if has_reply is True:
        query = query.where(GoogleReview.reply.isnot(None))
    elif has_reply is False:
        query = query.where(GoogleReview.reply.is_(None))

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(GoogleReview.published_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)

    result = await db.execute(query)
    reviews = result.scalars().all()

    return PaginatedResponse(
        items=[GoogleReviewResponse.model_validate(r) for r in reviews],
        total=total,
        page=page,
        per_page=per_page,
        pages=(total + per_page - 1) // per_page,
    )


@router.get("/stats")
async def review_stats(
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Get review statistics."""
    total = (await db.execute(
        select(func.count()).select_from(GoogleReview)
    )).scalar() or 0

    avg_rating = (await db.execute(
        select(func.avg(GoogleReview.rating))
    )).scalar() or 0.0

    replied = (await db.execute(
        select(func.count()).where(GoogleReview.reply.isnot(None))
    )).scalar() or 0

    by_rating = {}
    for i in range(1, 6):
        count = (await db.execute(
            select(func.count()).where(GoogleReview.rating == i)
        )).scalar() or 0
        by_rating[str(i)] = count

    return {
        "total_reviews": total,
        "average_rating": round(float(avg_rating), 2),
        "replied_count": replied,
        "unreplied_count": total - replied,
        "rating_distribution": by_rating,
    }


@router.post("/{review_id}/reply")
async def reply_to_review(
    review_id: UUID,
    data: ReviewReplyRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Post a reply to a Google review."""
    result = await db.execute(
        select(GoogleReview).where(GoogleReview.id == review_id)
    )
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    # Post reply to Google Business API
    from services.review_service import post_google_reply
    success = await post_google_reply(
        review.google_review_id,
        data.reply_text,
        user.get("tenant_id"),
    )

    if success:
        review.reply = data.reply_text
        review.replied_at = datetime.now(timezone.utc)
        review.is_auto_replied = False
        await db.flush()
        return {"status": "replied", "review_id": str(review_id)}

    raise HTTPException(status_code=502, detail="Failed to post reply to Google")


@router.post("/sync")
async def sync_reviews(
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Manually trigger Google review sync."""
    from services.review_service import sync_google_reviews
    count = await sync_google_reviews(db, user.get("tenant_id"))
    return {"status": "synced", "new_reviews": count}


# ---- Review Requests ----

@router.get("/requests", response_model=PaginatedResponse)
async def list_review_requests(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """List outbound review requests."""
    query = select(ReviewRequest)

    if status_filter:
        query = query.where(ReviewRequest.status == status_filter)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(ReviewRequest.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)

    result = await db.execute(query)
    requests = result.scalars().all()

    return PaginatedResponse(
        items=[ReviewRequestResponse.model_validate(r) for r in requests],
        total=total,
        page=page,
        per_page=per_page,
        pages=(total + per_page - 1) // per_page,
    )


@router.post("/requests/{request_id}/send")
async def send_review_request(
    request_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Manually send a pending review request."""
    result = await db.execute(
        select(ReviewRequest).where(ReviewRequest.id == request_id)
    )
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Review request not found")

    if req.status != ReviewRequestStatus.PENDING:
        raise HTTPException(status_code=400, detail="Request already processed")

    from services.review_service import send_review_request as _send
    success = await _send(db, req)
    if success:
        return {"status": "sent", "request_id": str(request_id)}
    raise HTTPException(status_code=502, detail="Failed to send review request")
