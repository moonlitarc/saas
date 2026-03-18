# MoonLIT Arc

> AI Receptionist, Booking Automation, and Reputation Management for MedSpas and Dental Clinics.

---

## Overview

MoonLIT Arc is a unified SaaS platform that combines voice AI (Vapi), booking automation (Calendly/Google Calendar), and review management (Google Business) into a single multi-tenant application.

**Target verticals:** MedSpas and Dental Clinics.

### Core Capabilities

| Feature | Description |
|---------|-------------|
| AI Voice Agent | Vapi-powered receptionist handles calls, books appointments, answers pricing/FAQ queries |
| Booking Pipeline | Calendly + Google Calendar availability checks, SMS/WhatsApp booking link fallback |
| Review Engine | Google Business review sync, AI auto-reply via Gemini, review gating (4-5 to Google, 1-3 private) |
| Multi-Tenant | Schema-per-tenant PostgreSQL isolation |
| Billing | Stripe subscription with 3 tiers: Starter ($99), Professional ($249), Enterprise ($499) |

---

## Architecture

```
moonlit-arc-monorepo/
├── docker-compose.yml      # PostgreSQL 16, Redis 7, API
├── nginx.conf              # Reverse proxy (API + frontend)
└── src/
    └── backend/
        ├── main.py             # FastAPI entry point
        ├── Dockerfile          # Multi-stage, non-root
        ├── requirements.txt
        ├── .env.example
        ├── alembic/            # Multi-tenant migrations
        ├── core/               # Config, security, middleware, database, deps
        ├── models/             # Master + tenant SQLAlchemy models, Pydantic schemas
        ├── routers/            # Auth, leads, voice, billing, reviews, settings, webhooks, dashboard
        └── services/           # Booking, Twilio, review, email
```

---

## Quick Start

```bash
# 1. Configure
cp src/backend/.env.example src/backend/.env
# Fill in API keys

# 2. Run
docker-compose up --build

# API: http://localhost:8000
# Docs: http://localhost:8000/docs
```

---

## Tech Stack

- **Backend:** FastAPI, SQLAlchemy (async), Pydantic
- **Database:** PostgreSQL 16 (schema-per-tenant), Redis 7
- **AI:** Vapi (voice), Gemini 2.0 Flash (text/replies)
- **Integrations:** Twilio (SMS/WhatsApp), Stripe, Calendly, Google Calendar, Google Business API
- **Email:** Resend
- **Deployment:** Docker, Nginx, Hostinger VPS

---

Built by **Alfred** for **Sani** -- MoonLIT Arc 2026
