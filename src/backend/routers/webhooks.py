"""
Webhooks router.
Handles inbound webhooks from Calendly, Google Calendar, and Twilio.
"""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from core.database import get_master_session, get_tenant_session
from models.master_models import Tenant
from models.tenant_models import (
    BookingSource,
    Customer,
    Lead,
    LeadStatus,
)

logger = logging.getLogger("moonlit.webhooks")
router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhooks"])


@router.post("/calendly/{tenant_slug}")
async def calendly_webhook(tenant_slug: str, request: Request):
    """
    Handle Calendly webhook events.
    On invitee.created, update the corresponding lead to BOOKED status
    and notify the client.
    """
    body = await request.json()
    event = body.get("event", "")
    payload = body.get("payload", {})

    logger.info("Calendly webhook: %s for tenant: %s", event, tenant_slug)

    if event != "invitee.created":
        return {"status": "ignored"}

    # Find tenant
    async for db in get_master_session():
        result = await db.execute(select(Tenant).where(Tenant.slug == tenant_slug))
        tenant = result.scalar_one_or_none()
        break

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    # Extract booking details
    invitee = payload.get("invitee", {})
    scheduled_event = payload.get("scheduled_event", {})
    invitee_email = invitee.get("email", "")
    invitee_name = invitee.get("name", "")
    event_start = scheduled_event.get("start_time", "")
    calendly_event_id = scheduled_event.get("uri", "").split("/")[-1]

    async with get_tenant_session(tenant.schema_name) as db:
        # Find existing lead by email or phone
        lead = None
        if invitee_email:
            result = await db.execute(
                select(Lead)
                .where(Lead.customer_email == invitee_email)
                .order_by(Lead.created_at.desc())
                .limit(1)
            )
            lead = result.scalar_one_or_none()

        if not lead:
            # Create customer and lead
            name_parts = invitee_name.split(" ", 1)
            customer = Customer(
                first_name=name_parts[0],
                last_name=name_parts[1] if len(name_parts) > 1 else None,
                email=invitee_email,
            )
            db.add(customer)
            await db.flush()

            lead = Lead(
                customer_id=customer.id,
                customer_name=invitee_name,
                customer_email=invitee_email,
                source=BookingSource.CALENDLY,
                status=LeadStatus.BOOKED,
                calendly_event_id=calendly_event_id,
            )
            db.add(lead)
        else:
            lead.status = LeadStatus.BOOKED
            lead.calendly_event_id = calendly_event_id
            lead.customer_name = lead.customer_name or invitee_name

        if event_start:
            try:
                lead.appointment_date = datetime.fromisoformat(event_start.replace("Z", "+00:00"))
            except (ValueError, TypeError):
                pass

    # Notify client
    await _notify_client_booking(tenant, invitee_name, event_start)

    logger.info("Calendly booking processed for tenant %s", tenant_slug)
    return {"status": "processed"}


@router.post("/google-calendar/{tenant_slug}")
async def google_calendar_webhook(tenant_slug: str, request: Request):
    """
    Handle Google Calendar push notification.
    Syncs calendar changes and updates lead status.
    """
    body = await request.json()
    logger.info("Google Calendar webhook for tenant: %s", tenant_slug)

    # Find tenant
    async for db in get_master_session():
        result = await db.execute(select(Tenant).where(Tenant.slug == tenant_slug))
        tenant = result.scalar_one_or_none()
        break

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    from services.booking_service import sync_google_calendar_events
    await sync_google_calendar_events(tenant)

    return {"status": "synced"}


@router.post("/twilio/sms/{tenant_slug}")
async def twilio_sms_webhook(tenant_slug: str, request: Request):
    """Handle inbound SMS messages from Twilio."""
    form_data = await request.form()
    from_number = form_data.get("From", "")
    body = form_data.get("Body", "")

    logger.info("SMS from %s to tenant %s: %s", from_number, tenant_slug, body[:50])

    # Find tenant
    async for db in get_master_session():
        result = await db.execute(select(Tenant).where(Tenant.slug == tenant_slug))
        tenant = result.scalar_one_or_none()
        break

    if not tenant:
        return '<Response><Message>Thank you for your message.</Message></Response>'

    from services.twilio_service import handle_inbound_sms
    response = await handle_inbound_sms(tenant, from_number, body)

    return response


async def _notify_client_booking(tenant: Tenant, customer_name: str, event_start: str) -> None:
    """Send notification to tenant about new booking."""
    try:
        from services.twilio_service import send_sms

        message = (
            f"New booking: {customer_name} has booked an appointment"
            f" for {event_start}. View details in your dashboard."
        )

        if tenant.phone_number:
            await send_sms(tenant.phone_number, message)

        logger.info("Client notified about booking: %s", tenant.name)
    except Exception as e:
        logger.error("Failed to notify client: %s", e)
