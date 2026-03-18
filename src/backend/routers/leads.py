"""
Leads router.
CRUD for lead management with status transitions and review trigger.
"""
import logging
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.deps import get_current_user, get_db
from models.schemas import (
    LeadCreateRequest,
    LeadResponse,
    LeadUpdateRequest,
    PaginatedResponse,
)
from models.tenant_models import Customer, Lead, LeadStatus

logger = logging.getLogger("moonlit.leads")
router = APIRouter(prefix="/api/v1/leads", tags=["Leads"])


@router.get("", response_model=PaginatedResponse)
async def list_leads(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    source_filter: Optional[str] = Query(None, alias="source"),
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """List leads with filtering, search, and pagination."""
    query = select(Lead)

    if status_filter:
        query = query.where(Lead.status == status_filter)
    if source_filter:
        query = query.where(Lead.source == source_filter)
    if search:
        search_term = f"%{search}%"
        query = query.where(
            (Lead.customer_name.ilike(search_term))
            | (Lead.customer_phone.ilike(search_term))
            | (Lead.customer_email.ilike(search_term))
        )

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Paginate
    query = query.order_by(Lead.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)

    result = await db.execute(query)
    leads = result.scalars().all()

    return PaginatedResponse(
        items=[LeadResponse.model_validate(l) for l in leads],
        total=total,
        page=page,
        per_page=per_page,
        pages=(total + per_page - 1) // per_page,
    )


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
async def create_lead(
    data: LeadCreateRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Create a new lead manually."""
    # Find or create customer
    customer = None
    if data.customer_phone or data.customer_email:
        customer_query = select(Customer)
        if data.customer_phone:
            customer_query = customer_query.where(Customer.phone == data.customer_phone)
        elif data.customer_email:
            customer_query = customer_query.where(Customer.email == data.customer_email)

        result = await db.execute(customer_query)
        customer = result.scalar_one_or_none()

        if not customer:
            name_parts = (data.customer_name or "Unknown").split(" ", 1)
            customer = Customer(
                first_name=name_parts[0],
                last_name=name_parts[1] if len(name_parts) > 1 else None,
                phone=data.customer_phone,
                email=data.customer_email,
            )
            db.add(customer)
            await db.flush()

    lead = Lead(
        customer_id=customer.id if customer else None,
        customer_name=data.customer_name,
        customer_phone=data.customer_phone,
        customer_email=data.customer_email,
        service_requested=data.service_requested,
        source=data.source,
        ai_summary=data.ai_summary,
        ai_intent=data.ai_intent,
    )
    db.add(lead)
    await db.flush()
    await db.refresh(lead)

    logger.info("Lead created: %s", lead.id)
    return LeadResponse.model_validate(lead)


@router.get("/{lead_id}", response_model=LeadResponse)
async def get_lead(
    lead_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Get a single lead by ID."""
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return LeadResponse.model_validate(lead)


@router.patch("/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: UUID,
    data: LeadUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """
    Update a lead. When status changes to CLOSED, triggers the review engine.
    """
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    old_status = lead.status
    update_data = data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(lead, field, value)

    await db.flush()
    await db.refresh(lead)

    # Trigger review engine when status changes to CLOSED
    new_status = update_data.get("status")
    if new_status == LeadStatus.CLOSED and old_status != LeadStatus.CLOSED:
        logger.info("Lead %s closed. Triggering review engine.", lead_id)
        await _trigger_review_engine(db, lead)

    return LeadResponse.model_validate(lead)


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(
    lead_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Delete a lead."""
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    await db.delete(lead)


async def _trigger_review_engine(db: AsyncSession, lead: Lead) -> None:
    """Create a review request when a lead is marked as closed."""
    from models.tenant_models import ReviewRequest, ReviewRequestStatus, TenantSettings

    if not lead.customer_id:
        logger.warning("Cannot trigger review for lead %s: no customer linked", lead.id)
        return

    # Get settings for delay config
    settings_result = await db.execute(select(TenantSettings).limit(1))
    settings = settings_result.scalar_one_or_none()

    channel = "sms" if lead.customer_phone else "email"

    review_request = ReviewRequest(
        customer_id=lead.customer_id,
        lead_id=lead.id,
        channel=channel,
        status=ReviewRequestStatus.PENDING,
    )
    db.add(review_request)
    logger.info("Review request created for lead %s, customer %s", lead.id, lead.customer_id)
