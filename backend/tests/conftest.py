"""Fixtures for tests that drive the whole app (REST and /mcp) against a throwaway
SQLite database, with real sign-in instead of dependency overrides."""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import NullPool


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(element, compiler, **kw):
    return "JSON"


@pytest.fixture
def live_db(tmp_path, monkeypatch):
    """A fresh SQLite database wired into the app, the MCP server and startup."""
    import app.main
    import app.mcp_server
    from app import models  # noqa: F401  (registers every table)
    from app.db import Base, get_db

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/app.db", poolclass=NullPool)
    sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _create() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())

    async def _db():
        async with sessions() as session:
            yield session

    from app.config import settings

    # The default (admin@azuregos.local) isn't a deliverable address, and UserRead's
    # EmailStr refuses it in GET /api/users.
    monkeypatch.setattr(settings, "bootstrap_admin_email", "bootstrap@example.com")
    monkeypatch.setattr(app.main, "AsyncSessionLocal", sessions)
    monkeypatch.setattr(app.mcp_server, "AsyncSessionLocal", sessions)
    app.main.app.dependency_overrides[get_db] = _db
    yield sessions
    app.main.app.dependency_overrides.clear()
    asyncio.run(engine.dispose())


@pytest.fixture
def client(live_db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(client, live_db):
    """``make_user(role)`` creates a local account and returns (email, session headers)."""
    from app.models.user import UserRole
    from app.services import user_service

    count = 0

    def make(role: str = "end_user") -> tuple[str, dict[str, str]]:
        nonlocal count
        count += 1
        email = f"{role.replace('_', '-')}-{count}@example.com"

        async def _create() -> None:
            async with live_db() as db:
                await user_service.create_local_user(
                    db, email=email, password="password123", role=UserRole(role)
                )

        asyncio.run(_create())
        token = client.post(
            "/api/auth/login", json={"email": email, "password": "password123"}
        ).json()["access_token"]
        return email, {"Authorization": f"Bearer {token}"}

    return make
