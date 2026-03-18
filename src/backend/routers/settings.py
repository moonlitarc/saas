"""
Settings router.
Per-tenant configuration management.
"""
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.deps import get_current_user, get_db, require_admin
from models.schemas import TenantSettingsRequest, TenantSettingsResponse
from models.tenant_models import TenantSettings

logger = logging.getLogger("moonlit.settings")
router = APIRouter(prefix="/api/v1/settings", tags=["Settings"])


@router.get("", response_model=TenantSettingsResponse)
async def get_settings(
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Get current tenant settings."""
    result = await db.execute(select(TenantSettings).limit(1))
    settings = result.scalar_one_or_none()
    if not settings:
        raise HTTPException(status_code=404, detail="Settings not found")
    return TenantSettingsResponse.model_validate(settings)


@router.patch("", response_model=TenantSettingsResponse)
async def update_settings(
    data: TenantSettingsRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_admin),
):
    """Update tenant settings. Admin only."""
    result = await db.execute(select(TenantSettings).limit(1))
    settings = result.scalar_one_or_none()
    if not settings:
        raise HTTPException(status_code=404, detail="Settings not found")

    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(settings, field, value)

    await db.flush()
    await db.refresh(settings)
    logger.info("Settings updated by user %s", user.get("sub"))
    return TenantSettingsResponse.model_validate(settings)
