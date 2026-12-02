"""Liveness/readiness endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db
from app.services.ado_connection import resolve_connection

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """Liveness — always cheap, no dependencies."""
    return {"status": "ok", "env": settings.env}


@router.get("/health/ready")
async def readiness(response: Response, db: AsyncSession = Depends(get_db)) -> dict:
    """Readiness — checks the DB (503 when it is unreachable) and reports ADO configuration."""
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
        response.status_code = 503
    # ADO is optional: a problem reading its settings never makes the API unready.
    ado_configured = False
    if db_ok:
        try:
            ado_configured = (await resolve_connection(db)).configured
        except Exception:
            logger.exception("Couldn't resolve the ADO connection for the readiness probe")
    return {
        "database": db_ok,
        "ado_configured": ado_configured,
        "oidc_enabled": settings.oidc_enabled,
        "saml_enabled": settings.saml_enabled,
    }
