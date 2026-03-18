"""
MoonLIT Arc - Unified SaaS Platform
Main FastAPI application.
"""
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import get_settings
from core.database import init_master_db
from core.middleware import GlobalErrorMiddleware, RequestTimingMiddleware, TenantMiddleware

settings = get_settings()

# ---- Logging ----

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("moonlit")


# ---- Lifespan ----

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("Starting MoonLIT Arc v%s [%s]", settings.APP_VERSION, settings.ENVIRONMENT)
    await init_master_db()
    logger.info("Database initialized")
    yield
    logger.info("Shutting down MoonLIT Arc")


# ---- Application ----

app = FastAPI(
    title="MoonLIT Arc API",
    description="Unified AI receptionist, booking, and review management platform for MedSpas and Dental Clinics.",
    version=settings.APP_VERSION,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)

# ---- Middleware (order matters: last added = first executed) ----

app.add_middleware(TenantMiddleware)
app.add_middleware(RequestTimingMiddleware)
app.add_middleware(GlobalErrorMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Routers ----

from routers.auth import router as auth_router
from routers.dashboard import router as dashboard_router
from routers.leads import router as leads_router
from routers.voice import router as voice_router
from routers.billing import router as billing_router
from routers.reviews import router as reviews_router
from routers.settings import router as settings_router
from routers.webhooks import router as webhooks_router

app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(leads_router)
app.include_router(voice_router)
app.include_router(billing_router)
app.include_router(reviews_router)
app.include_router(settings_router)
app.include_router(webhooks_router)


# ---- Health Check ----

@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }
