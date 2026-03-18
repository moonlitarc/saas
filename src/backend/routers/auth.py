"""
Authentication router.
Handles registration, login, token refresh, and password management.
"""
import logging
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import create_tenant_schema, get_master_session, get_tenant_session
from core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from models.master_models import Subscription, SubscriptionPlan, SubscriptionStatus, Tenant, User
from models.schemas import LoginRequest, RegisterRequest, RefreshRequest, TokenResponse, UserResponse
from models.tenant_models import TenantSettings

logger = logging.getLogger("moonlit.auth")

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _slugify(name: str) -> str:
    """Convert business name to a URL-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:80]


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_master_session),
):
    """Register a new tenant with an admin user."""
    # Check unique email
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # Generate unique slug and schema name
    base_slug = _slugify(data.business_name)
    slug = base_slug
    schema_name = f"tenant_{base_slug.replace('-', '_')}"

    existing_tenant = await db.execute(select(Tenant).where(Tenant.slug == slug))
    if existing_tenant.scalar_one_or_none():
        suffix = uuid.uuid4().hex[:6]
        slug = f"{base_slug}-{suffix}"
        schema_name = f"tenant_{slug.replace('-', '_')}"

    # Create tenant
    tenant = Tenant(
        name=data.business_name,
        slug=slug,
        schema_name=schema_name,
        business_type=data.business_type,
        phone_number=data.phone_number,
        email=data.email,
        timezone=data.timezone,
    )
    db.add(tenant)
    await db.flush()

    # Create admin user
    user = User(
        tenant_id=tenant.id,
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role="admin",
    )
    db.add(user)

    # Create subscription (trial)
    subscription = Subscription(
        tenant_id=tenant.id,
        plan=SubscriptionPlan.STARTER,
        status=SubscriptionStatus.TRIALING,
        max_calls=100,
        max_sms=200,
        max_reviews=50,
    )
    db.add(subscription)
    await db.commit()

    # Create tenant schema with tables
    await create_tenant_schema(schema_name)

    # Create default settings in tenant schema
    async with get_tenant_session(schema_name) as tenant_db:
        settings = TenantSettings(
            business_name=data.business_name,
        )
        tenant_db.add(settings)

    # Generate tokens
    access_token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "tenant_id": str(tenant.id),
        "tenant_schema": schema_name,
    })
    refresh_token = create_refresh_token(str(user.id))

    from core.config import get_settings
    config = get_settings()

    logger.info("Registered tenant '%s' with schema '%s'", data.business_name, schema_name)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=config.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    db: AsyncSession = Depends(get_master_session),
):
    """Authenticate a user and return tokens."""
    result = await db.execute(select(User).where(User.email == data.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    # Get tenant schema
    tenant_result = await db.execute(select(Tenant).where(Tenant.id == user.tenant_id))
    tenant = tenant_result.scalar_one_or_none()
    if not tenant or not tenant.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account is disabled",
        )

    # Update last login
    user.last_login = datetime.now(timezone.utc)
    await db.commit()

    access_token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "tenant_id": str(tenant.id),
        "tenant_schema": tenant.schema_name,
    })
    refresh_token = create_refresh_token(str(user.id))

    from core.config import get_settings
    config = get_settings()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=config.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_master_session),
):
    """Exchange a refresh token for new access and refresh tokens."""
    try:
        payload = decode_token(data.refresh_token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or disabled",
        )

    tenant_result = await db.execute(select(Tenant).where(Tenant.id == user.tenant_id))
    tenant = tenant_result.scalar_one_or_none()

    access_token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "tenant_id": str(tenant.id),
        "tenant_schema": tenant.schema_name,
    })
    new_refresh = create_refresh_token(str(user.id))

    from core.config import get_settings
    config = get_settings()

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=config.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    user: dict = Depends(lambda: None),
    db: AsyncSession = Depends(get_master_session),
):
    """Get current authenticated user profile."""
    from core.deps import get_current_user
    # This dependency is injected at the router level
    pass
