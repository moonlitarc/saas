"""
Booking service.
Handles Calendly and Google Calendar availability checks and booking creation.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from core.config import get_settings

logger = logging.getLogger("moonlit.booking_service")
settings = get_settings()


@dataclass
class BookingRequest:
    date: str
    time: str
    service: str
    customer_name: str
    customer_phone: str
    customer_email: Optional[str] = None


async def check_availability(tenant, date_str: Optional[str], service: Optional[str]) -> list[dict]:
    """
    Check available slots from Calendly or Google Calendar.
    Returns a list of {time, provider} dicts.
    """
    slots = []

    if tenant.calendly_api_key and tenant.calendly_event_type_uri:
        calendly_slots = await _check_calendly_availability(
            tenant.calendly_api_key,
            tenant.calendly_event_type_uri,
            date_str,
        )
        slots.extend(calendly_slots)

    if tenant.google_calendar_id and tenant.google_access_token:
        gcal_slots = await _check_gcal_availability(
            tenant.google_access_token,
            tenant.google_calendar_id,
            date_str,
        )
        slots.extend(gcal_slots)

    return slots


async def create_booking(tenant, booking: BookingRequest) -> dict:
    """Create a booking via Calendly or Google Calendar API."""
    if tenant.calendly_api_key:
        return await _create_calendly_booking(tenant, booking)

    if tenant.google_calendar_id and tenant.google_access_token:
        return await _create_gcal_booking(tenant, booking)

    return {"success": False, "error": "No calendar integration configured"}


async def sync_google_calendar_events(tenant) -> None:
    """Sync recent Google Calendar events for a tenant."""
    if not tenant.google_access_token or not tenant.google_calendar_id:
        return

    logger.info("Syncing Google Calendar events for tenant: %s", tenant.name)
    # Implementation would use Google Calendar API to fetch recent events
    # and update corresponding leads


# ---- Calendly ----

async def _check_calendly_availability(
    api_key: str, event_type_uri: str, date_str: Optional[str]
) -> list[dict]:
    """Query Calendly API for available time slots."""
    try:
        if not date_str:
            date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        start = f"{date_str}T00:00:00.000000Z"
        end_date = (datetime.strptime(date_str, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        end = f"{end_date}T00:00:00.000000Z"

        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.calendly.com/event_type_available_times",
                params={
                    "event_type": event_type_uri,
                    "start_time": start,
                    "end_time": end,
                },
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()

        slots = []
        for item in data.get("collection", []):
            start_time = item.get("start_time", "")
            if start_time:
                dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
                slots.append({
                    "time": dt.strftime("%I:%M %p"),
                    "datetime": start_time,
                    "provider": "calendly",
                })
        return slots

    except Exception as e:
        logger.error("Calendly availability check failed: %s", e)
        return []


async def _create_calendly_booking(tenant, booking: BookingRequest) -> dict:
    """Create a Calendly scheduling link or one-off event."""
    try:
        # Calendly uses scheduling links; return the link for the customer
        link = f"https://calendly.com/{tenant.slug}"
        return {"success": True, "booking_url": link}
    except Exception as e:
        logger.error("Calendly booking failed: %s", e)
        return {"success": False, "error": str(e)}


# ---- Google Calendar ----

async def _check_gcal_availability(
    access_token: str, calendar_id: str, date_str: Optional[str]
) -> list[dict]:
    """Query Google Calendar API for free/busy slots."""
    try:
        if not date_str:
            date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        time_min = f"{date_str}T08:00:00Z"
        time_max = f"{date_str}T18:00:00Z"

        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://www.googleapis.com/calendar/v3/freeBusy",
                json={
                    "timeMin": time_min,
                    "timeMax": time_max,
                    "items": [{"id": calendar_id}],
                },
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()

        busy_periods = data.get("calendars", {}).get(calendar_id, {}).get("busy", [])

        # Generate available 30-min slots excluding busy periods
        slots = []
        current = datetime.strptime(time_min, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        end = datetime.strptime(time_max, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

        while current < end:
            is_busy = False
            for busy in busy_periods:
                busy_start = datetime.fromisoformat(busy["start"].replace("Z", "+00:00"))
                busy_end = datetime.fromisoformat(busy["end"].replace("Z", "+00:00"))
                if busy_start <= current < busy_end:
                    is_busy = True
                    break

            if not is_busy:
                slots.append({
                    "time": current.strftime("%I:%M %p"),
                    "datetime": current.isoformat(),
                    "provider": "google_calendar",
                })
            current += timedelta(minutes=30)

        return slots

    except Exception as e:
        logger.error("Google Calendar availability check failed: %s", e)
        return []


async def _create_gcal_booking(tenant, booking: BookingRequest) -> dict:
    """Create a Google Calendar event."""
    try:
        start_dt = f"{booking.date}T{booking.time}:00"
        end_dt_obj = datetime.strptime(start_dt, "%Y-%m-%dT%H:%M:%S") + timedelta(hours=1)
        end_dt = end_dt_obj.strftime("%Y-%m-%dT%H:%M:%S")

        event = {
            "summary": f"{booking.service} - {booking.customer_name}",
            "description": f"Phone: {booking.customer_phone}\nEmail: {booking.customer_email or 'N/A'}",
            "start": {"dateTime": start_dt, "timeZone": tenant.timezone},
            "end": {"dateTime": end_dt, "timeZone": tenant.timezone},
            "attendees": [],
        }

        if booking.customer_email:
            event["attendees"].append({"email": booking.customer_email})

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"https://www.googleapis.com/calendar/v3/calendars/{tenant.google_calendar_id}/events",
                json=event,
                headers={"Authorization": f"Bearer {tenant.google_access_token}"},
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()

        return {"success": True, "event_id": data.get("id"), "html_link": data.get("htmlLink")}

    except Exception as e:
        logger.error("Google Calendar booking failed: %s", e)
        return {"success": False, "error": str(e)}
