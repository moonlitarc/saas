"""
Email service.
Sends transactional emails via Resend API.
"""
import logging

import httpx

from core.config import get_settings

logger = logging.getLogger("moonlit.email_service")
settings = get_settings()


async def send_email(to: str, subject: str, html: str) -> bool:
    """Send an email via Resend."""
    if not settings.RESEND_API_KEY:
        logger.warning("Resend not configured. Email not sent.")
        return False

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.resend.com/emails",
                json={
                    "from": settings.SENDER_EMAIL,
                    "to": [to],
                    "subject": subject,
                    "html": html,
                },
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                timeout=10.0,
            )
            response.raise_for_status()
            logger.info("Email sent to %s: %s", to, subject)
            return True
    except Exception as e:
        logger.error("Failed to send email to %s: %s", to, e)
        return False


async def send_review_email(to: str, customer_name: str, review_url: str) -> bool:
    """Send a review request email."""
    html = f"""
    <div style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
        <h2 style="color: #0f172a; margin-bottom: 16px;">How was your visit?</h2>
        <p style="color: #475569; font-size: 16px; line-height: 1.6;">
            Hi {customer_name},
        </p>
        <p style="color: #475569; font-size: 16px; line-height: 1.6;">
            Thank you for choosing us. We would love to hear about your experience.
            Your feedback helps us serve you better.
        </p>
        <div style="text-align: center; margin: 32px 0;">
            <a href="{review_url}"
               style="background-color: #0f172a; color: #ffffff; padding: 14px 32px;
                      text-decoration: none; border-radius: 8px; font-size: 16px;
                      font-weight: 500; display: inline-block;">
                Share Your Feedback
            </a>
        </div>
        <p style="color: #94a3b8; font-size: 13px; text-align: center;">
            This email was sent by MoonLIT Arc on behalf of your provider.
        </p>
    </div>
    """
    return await send_email(to, "How was your visit? We value your feedback", html)


async def send_booking_confirmation_email(
    to: str, customer_name: str, service: str, date: str, time: str
) -> bool:
    """Send a booking confirmation email."""
    html = f"""
    <div style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
        <h2 style="color: #0f172a; margin-bottom: 16px;">Appointment Confirmed</h2>
        <p style="color: #475569; font-size: 16px; line-height: 1.6;">
            Hi {customer_name},
        </p>
        <p style="color: #475569; font-size: 16px; line-height: 1.6;">
            Your appointment has been confirmed:
        </p>
        <div style="background: #f8fafc; border-radius: 12px; padding: 24px; margin: 24px 0;">
            <p style="margin: 8px 0; color: #0f172a;"><strong>Service:</strong> {service}</p>
            <p style="margin: 8px 0; color: #0f172a;"><strong>Date:</strong> {date}</p>
            <p style="margin: 8px 0; color: #0f172a;"><strong>Time:</strong> {time}</p>
        </div>
        <p style="color: #475569; font-size: 16px; line-height: 1.6;">
            If you need to reschedule, please call us or reply to this email.
        </p>
    </div>
    """
    return await send_email(to, f"Appointment Confirmed - {service}", html)
