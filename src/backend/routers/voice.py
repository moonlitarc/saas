"""
Vapi voice AI webhook router.
Handles inbound call events and tool-use requests from the Vapi platform.
"""
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_tenant_session
from core.deps import validate_webhook_secret
from models.tenant_models import (
    BookingSource,
    CallStatus,
    Customer,
    Lead,
    LeadStatus,
    Message,
    TenantSettings,
    VoiceCall,
)

logger = logging.getLogger("moonlit.voice")
router = APIRouter(prefix="/api/v1/voice", tags=["Voice AI"])


@router.post("/webhook/{tenant_schema}")
async def vapi_webhook(
    tenant_schema: str,
    request: Request,
):
    """
    Handle Vapi server events.
    Events: assistant-request, function-call, status-update, end-of-call-report, hang, speech-update.
    """
    body = await request.json()
    message = body.get("message", {})
    event_type = message.get("type", "")

    logger.info("Vapi event: %s for tenant: %s", event_type, tenant_schema)

    handlers = {
        "assistant-request": _handle_assistant_request,
        "function-call": _handle_function_call,
        "status-update": _handle_status_update,
        "end-of-call-report": _handle_end_of_call,
    }

    handler = handlers.get(event_type)
    if handler:
        return await handler(tenant_schema, message)

    return {"status": "ok"}


async def _handle_assistant_request(tenant_schema: str, message: dict) -> dict:
    """Return assistant configuration with tenant-specific system prompt and tools."""
    async with get_tenant_session(tenant_schema) as db:
        result = await db.execute(select(TenantSettings).limit(1))
        settings = result.scalar_one_or_none()

    business_name = settings.business_name if settings else "our business"
    greeting = settings.ai_greeting if settings else "Hello! How can I help you today?"
    services = settings.services_and_pricing if settings else {}
    faq = settings.faq if settings else {}
    hours = settings.operating_hours if settings else {}

    system_prompt = f"""You are a professional AI receptionist for {business_name}.

Your responsibilities:
1. Greet callers warmly and identify their needs.
2. For appointment bookings: use the check_availability tool to find open slots, then use book_appointment to schedule.
3. For pricing questions: use get_pricing to retrieve service prices.
4. For general questions: use answer_faq or provide answers from the business knowledge base.
5. If the caller cannot book on this call, offer to send a booking link via SMS.

Business Information:
- Services and Pricing: {services}
- FAQ: {faq}
- Operating Hours: {hours}

Rules:
- Be professional, concise, and helpful.
- Never fabricate pricing or availability. Always use the provided tools.
- If unsure, offer to have someone call back.
- Confirm all bookings by reading back the date, time, and service.
"""

    return {
        "assistant": {
            "firstMessage": greeting,
            "model": {
                "provider": "google",
                "model": settings.ai_model if settings else "gemini-2.0-flash",
                "temperature": settings.ai_temperature if settings else 0.7,
                "systemMessage": system_prompt,
                "tools": _get_tools(),
            },
            "voice": {
                "provider": "11labs",
                "voiceId": settings.ai_voice if settings else "alloy",
            },
            "silenceTimeoutSeconds": 30,
            "maxDurationSeconds": 600,
        }
    }


async def _handle_function_call(tenant_schema: str, message: dict) -> dict:
    """Route tool calls to appropriate handlers."""
    function_call = message.get("functionCall", {})
    tool_name = function_call.get("name", "")
    params = function_call.get("parameters", {})

    logger.info("Tool call: %s with params: %s", tool_name, params)

    tool_handlers = {
        "check_availability": _tool_check_availability,
        "book_appointment": _tool_book_appointment,
        "get_pricing": _tool_get_pricing,
        "answer_faq": _tool_answer_faq,
        "send_booking_link": _tool_send_booking_link,
    }

    handler = tool_handlers.get(tool_name)
    if not handler:
        return {"result": f"Unknown tool: {tool_name}"}

    result = await handler(tenant_schema, params)
    return {"result": result}


async def _handle_status_update(tenant_schema: str, message: dict) -> dict:
    """Track call status changes."""
    status_data = message.get("status", {})
    call_status = status_data.get("status", "")
    call_id = message.get("call", {}).get("id", "")

    if call_status == "in-progress" and call_id:
        phone = message.get("call", {}).get("customer", {}).get("number", "")
        async with get_tenant_session(tenant_schema) as db:
            voice_call = VoiceCall(
                vapi_call_id=call_id,
                caller_phone=phone,
                status=CallStatus.IN_PROGRESS,
            )
            db.add(voice_call)

    return {"status": "ok"}


async def _handle_end_of_call(tenant_schema: str, message: dict) -> dict:
    """Process end-of-call report: save transcript, summary, and create/update lead."""
    call_data = message.get("call", {})
    call_id = call_data.get("id", "")
    transcript = message.get("transcript", "")
    summary = message.get("summary", "")
    duration = call_data.get("duration", 0)
    cost = message.get("cost", 0.0)
    phone = call_data.get("customer", {}).get("number", "")

    async with get_tenant_session(tenant_schema) as db:
        # Update voice call record
        result = await db.execute(
            select(VoiceCall).where(VoiceCall.vapi_call_id == call_id)
        )
        voice_call = result.scalar_one_or_none()

        if voice_call:
            voice_call.status = CallStatus.COMPLETED
            voice_call.duration_seconds = int(duration)
            voice_call.transcript = transcript
            voice_call.ai_summary = summary
            voice_call.cost = float(cost)
            voice_call.tool_calls = message.get("toolCalls", [])
        else:
            voice_call = VoiceCall(
                vapi_call_id=call_id,
                caller_phone=phone,
                status=CallStatus.COMPLETED,
                duration_seconds=int(duration),
                transcript=transcript,
                ai_summary=summary,
                cost=float(cost),
            )
            db.add(voice_call)
            await db.flush()

        # Create lead if phone number captured
        if phone:
            existing_lead = await db.execute(
                select(Lead).where(Lead.customer_phone == phone)
                .order_by(Lead.created_at.desc()).limit(1)
            )
            lead = existing_lead.scalar_one_or_none()

            if not lead:
                # Find or create customer
                cust_result = await db.execute(
                    select(Customer).where(Customer.phone == phone)
                )
                customer = cust_result.scalar_one_or_none()
                if not customer:
                    customer = Customer(first_name="Caller", phone=phone)
                    db.add(customer)
                    await db.flush()

                lead = Lead(
                    customer_id=customer.id,
                    customer_phone=phone,
                    source=BookingSource.VAPI_CALL,
                    status=LeadStatus.CONTACTED,
                    ai_summary=summary,
                )
                db.add(lead)
                await db.flush()

            voice_call.lead_id = lead.id

    logger.info("End-of-call processed for call %s", call_id)
    return {"status": "ok"}


# ---- Tool Implementations ----

async def _tool_check_availability(tenant_schema: str, params: dict) -> str:
    """Check calendar availability via Calendly or Google Calendar."""
    from services.booking_service import check_availability
    from core.database import get_master_session as _get_master
    from models.master_models import Tenant
    from sqlalchemy import select as _select

    # Get tenant config
    async for db in _get_master():
        result = await db.execute(_select(Tenant).where(Tenant.schema_name == tenant_schema))
        tenant = result.scalar_one_or_none()
        break

    if not tenant:
        return "I am unable to check availability at this time. Let me have someone call you back."

    slots = await check_availability(tenant, params.get("date"), params.get("service"))
    if not slots:
        return "I do not see any available slots for that date. Would you like to try a different day?"

    formatted = ", ".join([f"{s['time']} ({s['provider']})" for s in slots[:5]])
    return f"I have these available times: {formatted}. Which one works best for you?"


async def _tool_book_appointment(tenant_schema: str, params: dict) -> str:
    """Create a booking through Calendly or Google Calendar."""
    from services.booking_service import create_booking, BookingRequest
    from core.database import get_master_session as _get_master
    from models.master_models import Tenant
    from sqlalchemy import select as _select

    async for db in _get_master():
        result = await db.execute(_select(Tenant).where(Tenant.schema_name == tenant_schema))
        tenant = result.scalar_one_or_none()
        break

    if not tenant:
        return "I am unable to complete the booking right now. Can I send you a link to book online?"

    booking = BookingRequest(
        date=params.get("date"),
        time=params.get("time"),
        service=params.get("service"),
        customer_name=params.get("customer_name"),
        customer_phone=params.get("customer_phone"),
        customer_email=params.get("customer_email"),
    )

    result = await create_booking(tenant, booking)
    if result.get("success"):
        return f"Your appointment is confirmed for {params.get('date')} at {params.get('time')}. You will receive a confirmation shortly."
    return "I was unable to complete the booking. Would you like me to send you a link to book online instead?"


async def _tool_get_pricing(tenant_schema: str, params: dict) -> str:
    """Retrieve pricing information from tenant settings."""
    async with get_tenant_session(tenant_schema) as db:
        result = await db.execute(select(TenantSettings).limit(1))
        settings = result.scalar_one_or_none()

    if not settings or not settings.services_and_pricing:
        return "Let me have someone from the office provide you with pricing details. Can I take your name and number?"

    service = params.get("service", "").lower()
    pricing = settings.services_and_pricing

    if service and service in {k.lower(): k for k in pricing}:
        key = {k.lower(): k for k in pricing}[service]
        return f"The cost for {key} is {pricing[key]}."

    # Return all pricing
    formatted = ". ".join([f"{k}: {v}" for k, v in pricing.items()])
    return f"Here are our services and pricing: {formatted}"


async def _tool_answer_faq(tenant_schema: str, params: dict) -> str:
    """Answer frequently asked questions from tenant settings."""
    async with get_tenant_session(tenant_schema) as db:
        result = await db.execute(select(TenantSettings).limit(1))
        settings = result.scalar_one_or_none()

    if not settings or not settings.faq:
        return "I do not have that information on hand. Let me have someone from the office get back to you."

    question = params.get("question", "").lower()
    for q, a in settings.faq.items():
        if any(word in question for word in q.lower().split()):
            return a

    return "I do not have a specific answer for that. Would you like me to have someone call you back with more details?"


async def _tool_send_booking_link(tenant_schema: str, params: dict) -> str:
    """Send a booking link via SMS/WhatsApp."""
    phone = params.get("phone")
    if not phone:
        return "I need your phone number to send the booking link. Could you provide it?"

    from services.twilio_service import send_booking_link
    from core.database import get_master_session as _get_master
    from models.master_models import Tenant
    from sqlalchemy import select as _select

    async for db in _get_master():
        result = await db.execute(_select(Tenant).where(Tenant.schema_name == tenant_schema))
        tenant = result.scalar_one_or_none()
        break

    if tenant:
        await send_booking_link(tenant, phone)
        return "I have sent a booking link to your phone. You can use it to select a convenient time."
    return "I was unable to send the link at this time. Please visit our website to book online."


def _get_tools() -> list[dict]:
    """Return Vapi tool definitions."""
    return [
        {
            "type": "function",
            "function": {
                "name": "check_availability",
                "description": "Check available appointment slots for a given date and service",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "date": {"type": "string", "description": "Date to check in YYYY-MM-DD format"},
                        "service": {"type": "string", "description": "Service type requested"},
                    },
                    "required": ["date"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "book_appointment",
                "description": "Book an appointment for the caller",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "date": {"type": "string", "description": "Appointment date YYYY-MM-DD"},
                        "time": {"type": "string", "description": "Appointment time HH:MM"},
                        "service": {"type": "string", "description": "Service to book"},
                        "customer_name": {"type": "string", "description": "Customer full name"},
                        "customer_phone": {"type": "string", "description": "Customer phone number"},
                        "customer_email": {"type": "string", "description": "Customer email if provided"},
                    },
                    "required": ["date", "time", "service", "customer_name", "customer_phone"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_pricing",
                "description": "Get pricing information for services",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "service": {"type": "string", "description": "Specific service to get pricing for, or empty for all"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "answer_faq",
                "description": "Answer a frequently asked question",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string", "description": "The question to answer"},
                    },
                    "required": ["question"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "send_booking_link",
                "description": "Send a booking link to the caller via SMS when they cannot book on the call",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "phone": {"type": "string", "description": "Phone number to send link to"},
                    },
                    "required": ["phone"],
                },
            },
        },
    ]
