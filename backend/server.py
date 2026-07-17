"""AFVP — Automated File Validation & Project Management System.

Main FastAPI entrypoint. Auth is decoupled into `auth.py` so it can be swapped
with SSO later without touching business logic.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from fastapi import FastAPI  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

from auth import ensure_indexes, router as auth_router, seed_admin  # noqa: E402
from db import close_client, get_db  # noqa: E402
from routes.files import router as files_router  # noqa: E402
from routes.projects import router as projects_router  # noqa: E402


app = FastAPI(title="AFVP API")


@app.get("/api/health")
async def health():
    return {"status": "ok"}


# Include modular routers
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(files_router)


# CORS — internal preview environment; keep permissive but honor credentials
_cors_origins = os.environ.get("CORS_ORIGINS", "*").split(",")
_allow_credentials = "*" not in _cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_credentials=_allow_credentials,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("afvp")


@app.on_event("startup")
async def _on_startup():
    _ = get_db()
    await ensure_indexes()
    await seed_admin()
    logger.info("AFVP backend ready; admin seeded from env.")


@app.on_event("shutdown")
async def _on_shutdown():
    await close_client()
