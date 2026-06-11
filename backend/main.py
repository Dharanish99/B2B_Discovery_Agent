"""
FastAPI application entry point.

Initializes the app, registers all API routers under /api/v1/, and validates
settings at startup. The application follows a modular monolith pattern —
all modules (auth, profiles, searches, leads, ai, exports) live in a single
process, separated by folder structure rather than separate services.

Run:
    uvicorn main:app --reload
"""

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

# ── Settings validation at startup ──────────────────────────────────────────
try:
    from config.settings import get_settings
    settings = get_settings()
except ValidationError as exc:
    # Surface a clear, developer-friendly error listing each missing field.
    missing = []
    for error in exc.errors():
        field = " → ".join(str(loc) for loc in error["loc"])
        missing.append(f"  • {field}: {error['msg']}")
    print(
        "\n❌ Configuration Error — Backend cannot start.\n"
        "The following required environment variables are missing or invalid:\n"
        + "\n".join(missing)
        + "\n\nCopy backend/.env.example to backend/.env and fill in the missing values.\n",
        file=sys.stderr,
    )
    sys.exit(1)

# ── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Routers ─────────────────────────────────────────────────────────────────
from routes import health, auth, profiles, searches, leads, ai, exports
from routes import ask_ai_routes
from routes import export_routes


# ── Lifespan ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info(
        "Starting B2B Lead Intelligence API — environment=%s debug=%s",
        settings.ENVIRONMENT,
        settings.DEBUG,
    )
    yield
    logger.info("Shutting down B2B Lead Intelligence API")


# ── Application factory ──────────────────────────────────────────────────────
app = FastAPI(
    title="B2B Local Lead Intelligence API",
    description=(
        "AI-powered platform for discovering, profiling, and qualifying "
        "local B2B leads targeting Indian businesses."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS ────────────────────────────────────────────────────────────────────
# In development, allow all origins. Lock this down in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"] if not settings.DEBUG else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Route registration ───────────────────────────────────────────────────────
API_V1 = "/api/v1"

app.include_router(health.router,   prefix=f"{API_V1}/health",            tags=["Health"])
app.include_router(auth.router,     prefix=f"{API_V1}/auth",              tags=["Auth"])
app.include_router(profiles.router, prefix=f"{API_V1}",                   tags=["Business Profiles"])
app.include_router(searches.router, prefix=f"{API_V1}",                   tags=["Searches"])
app.include_router(leads.router,    prefix=f"{API_V1}/leads",              tags=["Leads"])
app.include_router(ai.router,       prefix=f"{API_V1}/ai",                 tags=["AI"])
app.include_router(exports.router,  prefix=f"{API_V1}/exports",            tags=["Exports"])
app.include_router(ask_ai_routes.router, prefix=f"{API_V1}/searches",      tags=["Ask AI"])
app.include_router(export_routes.router, prefix=f"{API_V1}/searches",      tags=["Export"])

