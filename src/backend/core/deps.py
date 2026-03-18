"""
FastAPI dependency injection functions.
Provides authenticated user, tenant session, and rate limiting.
"""
import logging
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.database import async_session_factory, get_master_session
from core.security import decode_token
from sqlalchemy import text

logger = logging.getLogger("moonlit.deps")
settings = get_settings()


async def get_db(request: Request) -> AsyncSession:
    """
    Provide a database session scoped to the tenant identified in the request.
    If no tenant schema is required (public routes), use the master session.
    """
    schema = getattr(request.state, "tenant_schema", None)
    async with async_session_factory() as session:
        if schema:
            await session.execute(text(f"SET search_path TO {schema}, public"))
        else:
            await session.execute(text("SET search_path TO public"))
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_current_user(
    request: Request,
    authorization: Annotated[str, Header()],
) -> dict:
    """
    Extract and validate the current user from the Authorization header.
    Returns the decoded JWT payload.
    """
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format",
        )
    token = authorization[7:]
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )

    return payload


async def require_admin(
    user: Annotated[dict, Depends(get_current_user)],
) -> dict:
    """Ensure the current user has admin role."""
    if user.get("role") not in ("admin", "super_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


async def require_super_admin(
    user: Annotated[dict, Depends(get_current_user)],
) -> dict:
    """Ensure the current user is a super admin (platform operator)."""
    if user.get("role") != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super admin access required",
        )
    return user


def validate_webhook_secret(
    x_vapi_secret: Annotated[str, Header(alias="x-vapi-secret")],
) -> str:
    """Validate Vapi webhook secret header."""
    from core.security import validate_vapi_secret

    if not validate_vapi_secret(x_vapi_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook secret",
        )
    return x_vapi_secret
