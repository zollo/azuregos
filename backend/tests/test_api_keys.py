"""Personal API keys: shown once, hashed at rest, usable as a bearer token, revocable."""
from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.models.api_key import ApiKey
from app.models.user import User
from app.services import api_key_service


def _create(client, headers, name="Claude"):
    resp = client.post("/api/api-keys", json={"name": name}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_list_use_and_revoke(client, make_user, live_db):
    email, alice = make_user()
    created = _create(client, alice)
    key = created["key"]
    assert key.startswith("azuregos_") and len(key) > 40
    assert created["prefix"] == key[:17]

    # Listed without the key itself.
    listed = client.get("/api/api-keys", headers=alice).json()
    assert [k["name"] for k in listed] == ["Claude"]
    assert "key" not in listed[0]
    assert listed[0]["last_used_at"] is None

    # Only a hash is stored.
    async def stored() -> list[ApiKey]:
        async with live_db() as db:
            return list((await db.execute(select(ApiKey))).scalars())

    rows = asyncio.run(stored())
    assert len(rows) == 1 and key not in (rows[0].key_hash, rows[0].prefix)

    # Works as a bearer token for the REST API, and records the use.
    as_key = {"Authorization": f"Bearer {key}"}
    me = client.get("/api/auth/me", headers=as_key)
    assert me.status_code == 200 and me.json()["email"] == email
    assert client.get("/api/api-keys", headers=alice).json()[0]["last_used_at"] is not None

    assert client.delete(f"/api/api-keys/{created['id']}", headers=alice).status_code == 204
    assert client.get("/api/auth/me", headers=as_key).status_code == 401
    assert client.get("/api/api-keys", headers=alice).json() == []


def test_keys_cannot_manage_keys(client, make_user):
    _, alice = make_user()
    created = _create(client, alice)
    as_key = {"Authorization": f"Bearer {created['key']}"}
    assert client.get("/api/api-keys", headers=as_key).status_code == 403
    assert client.post("/api/api-keys", json={"name": "x"}, headers=as_key).status_code == 403
    assert client.delete(f"/api/api-keys/{created['id']}", headers=as_key).status_code == 403
    # Everything else works with a key, within the owner's role.
    assert client.get("/api/tickets", headers=as_key).status_code == 200
    assert client.get("/api/users", headers=as_key).status_code == 403


def test_keys_act_with_their_owners_role(client, make_user):
    _, admin = make_user("admin")
    as_key = {"Authorization": f"Bearer {_create(client, admin)['key']}"}
    assert client.get("/api/users", headers=as_key).status_code == 200
    resp = client.post("/api/categories", json={"name": "Hardware"}, headers=as_key)
    assert resp.status_code == 201, resp.text


def test_keys_are_per_user(client, make_user):
    _, alice = make_user()
    _, bob = make_user()
    created = _create(client, alice)
    assert client.get("/api/api-keys", headers=bob).json() == []
    assert client.delete(f"/api/api-keys/{created['id']}", headers=bob).status_code == 404
    assert client.get("/api/api-keys", headers=alice).json()[0]["id"] == created["id"]


def test_bad_and_disabled_keys_are_rejected(client, make_user, live_db):
    email, alice = make_user()
    key = _create(client, alice)["key"]
    for token in ("azuregos_not-a-real-key", "azuregos_"):
        resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401
    assert client.post("/api/api-keys", json={"name": " "}, headers=alice).status_code == 422

    async def deactivate() -> None:
        async with live_db() as db:
            user = (await db.execute(select(User).where(User.email == email))).scalar_one()
            user.is_active = False
            await db.commit()

    asyncio.run(deactivate())
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 401


def test_key_limit(client, make_user, monkeypatch):
    monkeypatch.setattr(api_key_service, "MAX_KEYS_PER_USER", 2)
    _, alice = make_user()
    _create(client, alice, "one")
    _create(client, alice, "two")
    resp = client.post("/api/api-keys", json={"name": "three"}, headers=alice)
    assert resp.status_code == 400
    assert "at most 2" in resp.json()["detail"]


def test_keys_cannot_set_passwords(client, make_user):
    """A leaked key mustn't become a password sign-in that outlives revoking it."""
    _, admin = make_user("admin")
    as_key = {"Authorization": f"Bearer {_create(client, admin)['key']}"}
    me = client.get("/api/auth/me", headers=admin).json()
    new = {"email": "new@example.com", "password": "password123", "role": "end_user"}
    assert client.post("/api/users", json=new, headers=as_key).status_code == 403
    resp = client.patch(f"/api/users/{me['id']}", json={"password": "new-password-1"},
                        headers=as_key)
    assert resp.status_code == 403
    assert "session" in resp.json()["detail"]
    # Other changes are fine with a key, and passwords are fine with a session.
    renamed = client.patch(f"/api/users/{me['id']}", json={"display_name": "Ops"},
                           headers=as_key)
    assert renamed.status_code == 200 and renamed.json()["display_name"] == "Ops"
    assert client.post("/api/users", json=new, headers=admin).status_code == 201
