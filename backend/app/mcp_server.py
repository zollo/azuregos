"""MCP server, served over streamable HTTP at /mcp.

The tools are generated from the REST API's own OpenAPI schema (zollo_platform.mcp):
every operation becomes a tool named after its `operationId` (the route function's
name), and a call runs the real REST route in-process with the caller's bearer token,
so the API enforces the caller's role exactly as it does in the web app. A new route is
a new tool with no extra code. Routes that make no sense for an AI client carry
`openapi_extra=mcp_exclude("<reason>")` (see `app/api/openapi.py`); `EXCLUDED` is
collected from them. `docs/mcp-tools.json` is the published tool list
(`scripts/export_openapi.py` writes it; CI fails if it is stale).

Auth: `Authorization: Bearer <API key>` (a session token works too), or `?key=<API
key>` on the URL for clients that only take a URL. The transport is stateless, so
any number of backend replicas can serve it.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from zollo_platform.mcp import MCP_PATH, OpenAPIMCP, tools_document

from app.api.openapi import MCP_EXTENSION
from app.config import settings
from app.db import AsyncSessionLocal
from app.models.user import User
from app.services import user_service

__all__ = ["INSTRUCTIONS", "MCP_PATH", "SERVER_NAME", "create_mcp", "excluded_operations",
           "tools_document"]

SERVER_NAME = "azuregos"

INSTRUCTIONS = """\
Azuregos is a service desk in front of Azure DevOps: users submit tickets through
admin-defined portals and each ticket becomes an ADO work item. These tools are the
Azuregos REST API, one per endpoint, acting as the user who owns the API key. Every
tool is listed for everyone, but the API enforces that user's role: staff tools
(portals, categories, users, the ADO connection, SSO) answer 403 to end users.

To raise a ticket: portal_catalog to find a portal, get_portal for its form fields, then
create_ticket. "My tickets" is list_my_tickets; staff can pass all_tickets=true for the
queue. add_ticket_comment replies on a ticket's discussion.
"""

UNAUTHORIZED = (
    "An API key is required: send 'Authorization: Bearer azuregos_…'. "
    "Create one in Azuregos under Integrations."
)


def excluded_operations(spec: dict[str, Any]) -> dict[str, str]:
    """Operations marked with `mcp_exclude` in an OpenAPI spec, with their reasons."""
    return {
        op["operationId"]: op[MCP_EXTENSION]["exclude"]
        for item in spec["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and op.get(MCP_EXTENSION, {}).get("exclude")
    }


async def _resolve_user(token: str) -> User | None:
    async with AsyncSessionLocal() as db:
        return await user_service.resolve_token(db, token)


def create_mcp(app: FastAPI) -> OpenAPIMCP:
    """Azuregos's MCP server for `app`. Call it once every route is added: the exclusions
    are read from `app.openapi()`, which FastAPI then caches. Then `.mount()` it."""
    return OpenAPIMCP(
        app,
        name=SERVER_NAME,
        title="Azuregos",
        version=settings.app_version,
        instructions=INSTRUCTIONS,
        # The SPA's address (the first CORS origin, as for federated sign-in redirects).
        website_url=next(iter(settings.cors_origin_list), None),
        excluded=excluded_operations(app.openapi()),
        resolve_user=_resolve_user,
        unauthorized_detail=UNAUTHORIZED,
    )
