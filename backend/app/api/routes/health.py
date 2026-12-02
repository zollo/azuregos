"""Liveness/readiness endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db
from app.services.ado_connection import resolve_connection

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """Liveness — always cheap, no dependencies."""
    return {"status": "ok", "env": settings.env}


@router.get("/health/ready")
async def readiness(response: Response, db: AsyncSession = Depends(get_db)) -> dict:
    """Readiness — checks the DB (503 when it is unreachable) and reports ADO configuration."""
    db_ok = True
    ado_configured = False
    try:
        await db.execute(text("SELECT 1"))
        ado_configured = (await resolve_connection(db)).configured
    except Exception:
        db_ok = False
    if not db_ok:
        response.status_code = 503
    return {
        "database": db_ok,
        "ado_configured": ado_configured,
        "oidc_enabled": settings.oidc_enabled,
        "saml_enabled": settings.saml_enabled,
    }
