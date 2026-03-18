"""
Pydantic request/response schemas for the API.
"""
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


# ---- Auth ----

class RegisterRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=255)
    business_type: str = Field(..., pattern=r"^(medspa|dental)$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=255)
    phone_number: Optional[str] = None
    timezone: str = "America/New_York"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


# ---- Users ----

class UserResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    tenant_id: UUID
    created_at: datetime
    last_login: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = None


# ---- Tenants ----

class TenantResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    business_type: str
    phone_number: Optional[str] = None
    email: Optional[str] = None
    timezone: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TenantUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone_number: Optional[str] = None
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    timezone: Optional[str] = None


# ---- Leads ----

class LeadCreateRequest(BaseModel):
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_email: Optional[EmailStr] = None
    service_requested: Optional[str] = None
    source: str = "manual"
    ai_summary: Optional[str] = None
    ai_intent: Optional[str] = None


class LeadUpdateRequest(BaseModel):
    status: Optional[str] = None
    service_requested: Optional[str] = None
    appointment_date: Optional[datetime] = None
    ai_summary: Optional[str] = None
    notes: Optional[str] = None


class LeadResponse(BaseModel):
    id: UUID
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    status: str
    source: str
    service_requested: Optional[str] = None
    appointment_date: Optional[datetime] = None
    booking_url: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_intent: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---- Voice Calls ----

class VoiceCallResponse(BaseModel):
    id: UUID
    vapi_call_id: str
    caller_phone: Optional[str] = None
    status: str
    duration_seconds: int
    ai_summary: Optional[str] = None
    cost: float
    started_at: datetime
    ended_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---- Reviews ----

class GoogleReviewResponse(BaseModel):
    id: UUID
    google_review_id: str
    reviewer_name: Optional[str] = None
    rating: int
    comment: Optional[str] = None
    reply: Optional[str] = None
    is_auto_replied: bool
    published_at: Optional[datetime] = None
    synced_at: datetime

    model_config = {"from_attributes": True}


class ReviewRequestResponse(BaseModel):
    id: UUID
    customer_id: UUID
    status: str
    channel: str
    internal_rating: Optional[int] = None
    sent_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ReviewReplyRequest(BaseModel):
    reply_text: str = Field(..., min_length=1, max_length=4096)


# ---- Settings ----

class TenantSettingsRequest(BaseModel):
    ai_greeting: Optional[str] = None
    ai_model: Optional[str] = None
    ai_voice: Optional[str] = None
    ai_temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    business_name: Optional[str] = None
    business_description: Optional[str] = None
    services_and_pricing: Optional[dict] = None
    faq: Optional[dict] = None
    operating_hours: Optional[dict] = None
    review_gating_threshold: Optional[int] = Field(None, ge=1, le=5)
    review_delay_hours: Optional[int] = Field(None, ge=0, le=168)
    auto_reply_enabled: Optional[bool] = None
    google_review_link: Optional[str] = None
    notify_email: Optional[bool] = None
    notify_sms: Optional[bool] = None
    notification_phone: Optional[str] = None
    notification_email: Optional[EmailStr] = None


class TenantSettingsResponse(BaseModel):
    id: UUID
    ai_greeting: str
    ai_model: str
    ai_voice: str
    ai_temperature: float
    business_name: Optional[str] = None
    business_description: Optional[str] = None
    services_and_pricing: Optional[dict] = None
    faq: Optional[dict] = None
    operating_hours: Optional[dict] = None
    review_gating_threshold: int
    review_delay_hours: int
    auto_reply_enabled: bool
    google_review_link: Optional[str] = None
    notify_email: bool
    notify_sms: bool
    notification_phone: Optional[str] = None
    notification_email: Optional[str] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---- Billing ----

class PlanDetails(BaseModel):
    plan: str
    name: str
    price: float
    features: list[str]
    limits: dict[str, int]


class SubscriptionResponse(BaseModel):
    id: UUID
    plan: str
    status: str
    monthly_calls: int
    monthly_sms: int
    monthly_reviews: int
    max_calls: int
    max_sms: int
    max_reviews: int
    current_period_start: Optional[datetime] = None
    current_period_end: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ChangePlanRequest(BaseModel):
    plan: str = Field(..., pattern=r"^(starter|professional|enterprise)$")


class CreateCheckoutRequest(BaseModel):
    plan: str = Field(..., pattern=r"^(starter|professional|enterprise)$")
    success_url: str
    cancel_url: str


# ---- Dashboard ----

class DashboardStats(BaseModel):
    total_leads: int = 0
    total_bookings: int = 0
    total_calls: int = 0
    total_reviews: int = 0
    avg_rating: float = 0.0
    conversion_rate: float = 0.0
    calls_this_month: int = 0
    sms_this_month: int = 0


# ---- Pagination ----

class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    per_page: int
    pages: int
