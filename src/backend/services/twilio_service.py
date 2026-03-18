"""
Twilio service.
SMS, WhatsApp messaging, and booking link delivery.
"""
import logging
from typing import Optional

import httpx

from core.config import get_settings

logger = logging.getLogger("moonlit.twilio_service")
settings = get_settings()


async def send_sms(to: str, body: str) -> dict:
    """Send an SMS via Twilio REST API."""
    if not settings.TWILIO_ACCOUNT_SID or not settings.TWILIO_AUTH_TOKEN:
        logger.warning("Twilio not configured. SMS not sent.")
        return {"success": False, "error": "Twilio not configured"}

    try:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                data={
                    "From": settings.TWILIO_PHONE_NUMBER,
                    "To": to,
                    "Body": body,
                },
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()
            logger.info("SMS sent to %s: SID=%s", to, data.get("sid"))
            return {"success": True, "sid": data.get("sid")}
    except Exception as e:
        logger.error("Failed to send SMS to %s: %s", to, e)
        return {"success": False, "error": str(e)}


async def send_whatsapp(to: str, body: str) -> dict:
    """Send a WhatsApp message via Twilio."""
    if not settings.TWILIO_WHATSAPP_NUMBER:
        return await send_sms(to, body)

    try:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                data={
                    "From": f"whatsapp:{settings.TWILIO_WHATSAPP_NUMBER}",
                    "To": f"whatsapp:{to}",
                    "Body": body,
                },
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()
            logger.info("WhatsApp sent to %s: SID=%s", to, data.get("sid"))
            return {"success": True, "sid": data.get("sid")}
    except Exception as e:
        logger.error("Failed to send WhatsApp to %s: %s", to, e)
        return {"success": False, "error": str(e)}


async def send_booking_link(tenant, phone: str) -> dict:
    """Send a booking link to a customer via SMS."""
    booking_url = None

    if tenant.calendly_event_type_uri:
        booking_url = f"https://calendly.com/{tenant.slug}"
    elif tenant.google_calendar_id:
        booking_url = f"https://calendar.google.com/calendar/appointments/schedules/{tenant.google_calendar_id}"

    if not booking_url:
        booking_url = f"https://app.moonlitarc.com/{tenant.slug}/book"

    message = (
        f"Thank you for calling {tenant.name}! "
        f"Book your appointment here: {booking_url}"
    )

    result = await send_sms(phone, message)

    # Also create/update lead with booking URL
    if result.get("success"):
        from core.database import get_tenant_session
        from sqlalchemy import select
        from models.tenant_models import Lead, LeadStatus

        async with get_tenant_session(tenant.schema_name) as db:
            lead_result = await db.execute(
                select(Lead)
                .where(Lead.customer_phone == phone)
                .order_by(Lead.created_at.desc())
                .limit(1)
            )
            lead = lead_result.scalar_one_or_none()
            if lead:
                lead.booking_url = booking_url
                lead.status = LeadStatus.BOOKING_SENT

    return result


async def handle_inbound_sms(tenant, from_number: str, body: str) -> str:
    """Process an inbound SMS and generate a response."""
    from core.database import get_tenant_session
    from sqlalchemy import select
    from models.tenant_models import Lead, Message, TenantSettings

    async with get_tenant_session(tenant.schema_name) as db:
        # Find existing lead
        result = await db.execute(
            select(Lead)
            .where(Lead.customer_phone == from_number)
            .order_by(Lead.created_at.desc())
            .limit(1)
        )
        lead = result.scalar_one_or_none()

        if lead:
            # Log inbound message
            msg = Message(
                lead_id=lead.id,
                role="user",
                content=body,
                channel="sms",
            )
            db.add(msg)

        # Get tenant settings for AI response
        settings_result = await db.execute(select(TenantSettings).limit(1))
        tenant_settings = settings_result.scalar_one_or_none()

    # Generate AI response
    ai_response = await _generate_sms_response(body, tenant_settings)

    # Send response
    await send_sms(from_number, ai_response)

    # Log outbound message
    if lead:
        async with get_tenant_session(tenant.schema_name) as db:
            msg = Message(
                lead_id=lead.id,
                role="assistant",
                content=ai_response,
                channel="sms",
            )
            db.add(msg)

    return f'<Response><Message>{ai_response}</Message></Response>'


async def _generate_sms_response(message: str, tenant_settings) -> str:
    """Use Gemini to generate an SMS response."""
    try:
        import google.generativeai as genai

        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel("gemini-2.0-flash")

        business_name = tenant_settings.business_name if tenant_settings else "our office"
        prompt = (
            f"You are a helpful SMS assistant for {business_name}. "
            f"Reply concisely (under 160 chars) to: {message}"
        )
        response = model.generate_content(prompt)
        return response.text[:160]
    except Exception as e:
        logger.error("AI SMS response failed: %s", e)
        return "Thank you for your message. We will get back to you shortly."
