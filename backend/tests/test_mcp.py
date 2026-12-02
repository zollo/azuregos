"""The in-app MCP server at /mcp: API-key auth, tools generated from the OpenAPI schema,
and an AI client working through real calls with its owner's role."""
from __future__ import annotations

import json

from app.api.openapi import MCP_EXTENSION
from app.main import app, mcp
from app.mcp_server import excluded_operations

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def _api_key(client, headers) -> str:
    return client.post("/api/api-keys", json={"name": "test"}, headers=headers).json()["key"]


def _key(client, headers) -> dict[str, str]:
    return {**MCP_HEADERS, "Authorization": f"Bearer {_api_key(client, headers)}"}


def _rpc(client, headers, method, params=None, id_=1, url="/mcp"):
    body = {"jsonrpc": "2.0", "id": id_, "method": method}
    if params is not None:
        body["params"] = params
    resp = client.post(url, headers=headers, content=json.dumps(body))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _initialize(client, headers, url="/mcp"):
    params = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "1"},
    }
    return _rpc(client, headers, "initialize", params, url=url)


def _call(client, headers, name, arguments):
    return _rpc(client, headers, "tools/call", {"name": name, "arguments": arguments})["result"]


# ---------------------------------------------------------------- drift checks


def test_every_operation_is_a_tool_unless_marked():
    """New routes become tools automatically; `mcp_exclude` routes don't."""
    spec = app.openapi()
    ops = {op["operationId"]: op for item in spec["paths"].values() for op in item.values()}
    marked = {name for name, op in ops.items() if MCP_EXTENSION in op}
    assert set(mcp.excluded) == marked == set(excluded_operations(spec))
    assert {t.name for t in mcp.tools()} == set(ops) - marked
    assert {"login", "create_api_key", "oidc_callback", "root"} <= marked


def test_tool_schemas_and_descriptions():
    tools = {t.name: t for t in mcp.tools()}
    assert all(t.description for t in tools.values())
    assert tools["list_my_tickets"].annotations.read_only_hint is True
    assert tools["delete_portal"].annotations.destructive_hint is True
    # The JSON body's fields are flattened into arguments.
    create = tools["create_ticket"].input_schema
    assert {"portal_id", "title"} <= set(create["properties"])


# ---------------------------------------------------------------- endpoint


def test_mcp_requires_a_key(client):
    assert client.post("/mcp", headers=MCP_HEADERS, content="{}").status_code == 401
    bad = {**MCP_HEADERS, "Authorization": "Bearer azuregos_nope"}
    resp = client.post("/mcp", headers=bad, content="{}")
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"
    assert "azuregos_" in resp.json()["detail"]


def test_mcp_tools_list(client, make_user):
    _, alice = make_user()
    headers = _key(client, alice)
    init = _initialize(client, headers)
    assert init["result"]["serverInfo"]["name"] == "azuregos"
    assert "portal_catalog" in init["result"]["instructions"]
    tools = _rpc(client, headers, "tools/list", {}, id_=2)["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"portal_catalog", "create_ticket", "list_my_tickets", "me"} <= names
    assert not names & {"login", "create_api_key", "oidc_login", "root"}


def test_key_in_the_url(client, make_user):
    """For clients that only take a URL (claude.ai connectors)."""
    email, alice = make_user()
    url = f"/mcp?key={_api_key(client, alice)}"
    _initialize(client, MCP_HEADERS, url=url)
    result = _rpc(
        client, MCP_HEADERS, "tools/call", {"name": "me", "arguments": {}}, id_=2, url=url
    )["result"]
    assert result["structuredContent"]["email"] == email


def test_tools_act_with_the_owners_role(client, make_user):
    _, admin = make_user("admin")
    _, end_user = make_user()
    admin_mcp = _key(client, admin)
    user_mcp = _key(client, end_user)
    _initialize(client, admin_mcp)
    _initialize(client, user_mcp)

    created = _call(client, admin_mcp, "create_category", {"name": "Hardware"})
    assert not created.get("isError"), created
    assert created["structuredContent"]["slug"] == "hardware"

    denied = _call(client, user_mcp, "create_category", {"name": "Nope"})
    assert denied["isError"] is True

    # The same state shows in the REST API.
    names = [c["name"] for c in client.get("/api/categories").json()]
    assert names == ["Hardware"]
