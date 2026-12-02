"""Azuregos FastAPI application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from zollo_platform.observability import install_observability

from app.api.openapi import mcp_exclude, operation_id
from app.api.routes import api_router
from app.config import settings
from app.db import AsyncSessionLocal
from app.mcp_server import MCP_PATH, create_mcp
from app.models.user import UserRole
from app.services import user_service

logger = logging.getLogger("azuregos")


async def _bootstrap_admin() -> None:
    """Create the initial super admin account if it does not exist yet."""
    async with AsyncSessionLocal() as db:
        existing = await user_service.get_by_email(db, settings.bootstrap_admin_email)
        if existing:
            return
        await user_service.create_local_user(
            db,
            email=settings.bootstrap_admin_email,
            password=settings.bootstrap_admin_password,
            display_name="Administrator",
            role=UserRole.super_admin,
        )
        logger.info("Bootstrapped admin user %s", settings.bootstrap_admin_email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await _bootstrap_admin()
    except Exception:  # noqa: BLE001
        # Don't crash the API if bootstrap fails (e.g. migrations not yet run).
        logger.exception("Admin bootstrap failed; continuing")
    async with mcp.lifespan():
        yield


app = FastAPI(
    title="Azuregos",
    description="A service-desk front end for Azure DevOps.",
    version=settings.app_version,
    lifespan=lifespan,
    generate_unique_id_function=operation_id,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# JSON logs with request ids, Prometheus metrics at /metrics; ?key= is redacted.
install_observability(app, service="azuregos")

app.include_router(api_router)


@app.get("/", openapi_extra=mcp_exclude("Service banner; use health and build_info."))
async def root() -> dict:
    return {"name": "Azuregos", "version": app.version, "docs": "/docs", "mcp": MCP_PATH}


# After every route: the tools (and their exclusions) come from them.
mcp = create_mcp(app)
mcp.mount()
