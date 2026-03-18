"""
HTTP middleware for request processing.
- Request timing
- Global error handling
- Tenant schema resolution
"""
import logging
import time
from typing import Optional

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

logger = logging.getLogger("moonlit.middleware")


class RequestTimingMiddleware(BaseHTTPMiddleware):
    """Add X-Response-Time header and log slow requests."""

    SLOW_THRESHOLD_MS = 2000

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Response-Time"] = f"{duration_ms}ms"
        if duration_ms > self.SLOW_THRESHOLD_MS:
            logger.warning(
                "Slow request: %s %s completed in %sms",
                request.method,
                request.url.path,
                duration_ms,
            )
        return response


class GlobalErrorMiddleware(BaseHTTPMiddleware):
    """Catch unhandled exceptions and return a clean JSON response."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            logger.error(
                "Unhandled error on %s %s: %s",
                request.method,
                request.url.path,
                exc,
                exc_info=True,
            )
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error"},
            )


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Resolve tenant from JWT claims and set PostgreSQL search_path.

    Routes that don't require tenant context (e.g. /health, /docs, /api/v1/auth/*)
    are skipped. For all other routes, the tenant_id claim in the JWT is used
    to look up the schema name from the master DB.
    """

    EXCLUDED_PREFIXES = (
        "/health",
        "/docs",
        "/openapi.json",
        "/api/v1/auth",
        "/api/v1/admin",
        "/api/v1/voice/webhook",
        "/api/v1/webhooks",
    )

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        path = request.url.path

        # Skip tenant resolution for public routes
        if any(path.startswith(prefix) for prefix in self.EXCLUDED_PREFIXES):
            request.state.tenant_schema = None
            return await call_next(request)

        # Extract tenant from Authorization header
        tenant_schema = await self._resolve_tenant(request)
        if tenant_schema is None and not path.startswith("/api/v1/auth"):
            return JSONResponse(
                status_code=401,
                content={"detail": "Tenant context required"},
            )

        request.state.tenant_schema = tenant_schema
        return await call_next(request)

    async def _resolve_tenant(self, request: Request) -> Optional[str]:
        """Extract tenant_schema from JWT claims."""
        from core.security import decode_token

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None

        try:
            token = auth_header[7:]
            payload = decode_token(token)
            return payload.get("tenant_schema")
        except Exception:
            return None
