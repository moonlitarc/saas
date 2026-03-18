"""
Tenant-scoped database models.
Each tenant schema contains these tables for leads, bookings,
voice calls, reviews, customers, and settings.
"""
import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class TenantBase(DeclarativeBase):
    """Separate base for tenant-scoped tables."""
    pass


# ---- Enums ----

class LeadStatus(str, PyEnum):
    NEW = "new"
    CONTACTED = "contacted"
    BOOKING_SENT = "booking_sent"
    BOOKED = "booked"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CLOSED = "closed"
    NO_SHOW = "no_show"
    CANCELLED = "cancelled"


class BookingSource(str, PyEnum):
    VAPI_CALL = "vapi_call"
    SMS = "sms"
    WHATSAPP = "whatsapp"
    CALENDLY = "calendly"
    GOOGLE_CALENDAR = "google_calendar"
    MANUAL = "manual"


class CallStatus(str, PyEnum):
    RINGING = "ringing"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    MISSED = "missed"
    FAILED = "failed"


class ReviewRating(int, PyEnum):
    ONE = 1
    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5


class ReviewRequestStatus(str, PyEnum):
    PENDING = "pending"
    SENT = "sent"
    OPENED = "opened"
    COMPLETED = "completed"
    EXPIRED = "expired"


# ---- Models ----

class Customer(TenantBase):
    """Customer record within a tenant."""
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    leads = relationship("Lead", back_populates="customer")
    review_requests = relationship("ReviewRequest", back_populates="customer")


class Lead(TenantBase):
    """Lead and booking lifecycle record."""
    __tablename__ = "leads"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=True
    )
    status: Mapped[LeadStatus] = mapped_column(
        Enum(LeadStatus), default=LeadStatus.NEW, index=True
    )
    source: Mapped[BookingSource] = mapped_column(
        Enum(BookingSource), default=BookingSource.VAPI_CALL
    )

    # Customer contact info (denormalized for quick access)
    customer_name: Mapped[str] = mapped_column(String(200), nullable=True)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=True)
    customer_email: Mapped[str] = mapped_column(String(255), nullable=True)

    # Booking details
    service_requested: Mapped[str] = mapped_column(String(255), nullable=True)
    appointment_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    booking_url: Mapped[str] = mapped_column(Text, nullable=True)

    # External IDs
    calendly_event_id: Mapped[str] = mapped_column(String(255), nullable=True)
    google_event_id: Mapped[str] = mapped_column(String(255), nullable=True)

    # AI interaction summary
    ai_summary: Mapped[str] = mapped_column(Text, nullable=True)
    ai_intent: Mapped[str] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    customer = relationship("Customer", back_populates="leads")
    messages = relationship("Message", back_populates="lead", cascade="all, delete-orphan")
    voice_call = relationship("VoiceCall", back_populates="lead", uselist=False)


class Message(TenantBase):
    """Conversation messages (SMS, WhatsApp, AI chat)."""
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # system | assistant | user
    content: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="sms")  # sms | whatsapp | voice | web
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    lead = relationship("Lead", back_populates="messages")


class VoiceCall(TenantBase):
    """Vapi voice call records."""
    __tablename__ = "voice_calls"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id"), nullable=True
    )
    vapi_call_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    caller_phone: Mapped[str] = mapped_column(String(20), nullable=True)
    status: Mapped[CallStatus] = mapped_column(Enum(CallStatus), default=CallStatus.RINGING)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    recording_url: Mapped[str] = mapped_column(Text, nullable=True)
    transcript: Mapped[str] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[str] = mapped_column(Text, nullable=True)
    tool_calls: Mapped[dict] = mapped_column(JSONB, nullable=True)
    cost: Mapped[float] = mapped_column(Float, default=0.0)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    lead = relationship("Lead", back_populates="voice_call")


class GoogleReview(TenantBase):
    """Google Business reviews synced for the tenant."""
    __tablename__ = "google_reviews"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    google_review_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    reviewer_name: Mapped[str] = mapped_column(String(255), nullable=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=True)
    reply: Mapped[str] = mapped_column(Text, nullable=True)
    replied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    is_auto_replied: Mapped[bool] = mapped_column(Boolean, default=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class ReviewRequest(TenantBase):
    """Outbound review requests sent to customers after booking completion."""
    __tablename__ = "review_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id"), nullable=True
    )
    status: Mapped[ReviewRequestStatus] = mapped_column(
        Enum(ReviewRequestStatus), default=ReviewRequestStatus.PENDING
    )
    channel: Mapped[str] = mapped_column(String(20), default="sms")  # sms | email
    internal_rating: Mapped[int] = mapped_column(Integer, nullable=True)  # 1-5 from gating
    google_review_url: Mapped[str] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    customer = relationship("Customer", back_populates="review_requests")


class TenantSettings(TenantBase):
    """Per-tenant configurable settings."""
    __tablename__ = "tenant_settings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # AI Agent
    ai_greeting: Mapped[str] = mapped_column(
        Text, default="Hello! Thank you for calling. How can I help you today?"
    )
    ai_model: Mapped[str] = mapped_column(String(50), default="gemini-2.0-flash")
    ai_voice: Mapped[str] = mapped_column(String(50), default="alloy")
    ai_temperature: Mapped[float] = mapped_column(Float, default=0.7)

    # Business info for AI
    business_name: Mapped[str] = mapped_column(String(255), nullable=True)
    business_description: Mapped[str] = mapped_column(Text, nullable=True)
    services_and_pricing: Mapped[dict] = mapped_column(JSONB, nullable=True)
    faq: Mapped[dict] = mapped_column(JSONB, nullable=True)
    operating_hours: Mapped[dict] = mapped_column(JSONB, nullable=True)

    # Review settings
    review_gating_threshold: Mapped[int] = mapped_column(Integer, default=4)
    review_delay_hours: Mapped[int] = mapped_column(Integer, default=2)
    auto_reply_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    google_review_link: Mapped[str] = mapped_column(Text, nullable=True)

    # Notification preferences
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_sms: Mapped[bool] = mapped_column(Boolean, default=True)
    notification_phone: Mapped[str] = mapped_column(String(20), nullable=True)
    notification_email: Mapped[str] = mapped_column(String(255), nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class AuditLog(TenantBase):
    """Audit trail for important tenant actions."""
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=True)
    resource_id: Mapped[str] = mapped_column(String(255), nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[str] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
