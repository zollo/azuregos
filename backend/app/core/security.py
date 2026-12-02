"""Password hashing, JWT, and secret-encryption helpers (zollo_platform)."""
from __future__ import annotations

import uuid
from typing import Any

from zollo_platform.secretbox import SecretBox
from zollo_platform.security import ApiKeys, TokenIssuer, hash_password, verify_password

from app.config import settings

__all__ = [
    "API_KEY_PREFIX",
    "SecretDecryptionError",
    "create_access_token",
    "decode_access_token",
    "decrypt_secret",
    "encrypt_secret",
    "generate_api_key",
    "hash_api_key",
    "hash_password",
    "is_api_key",
    "verify_password",
]

_tokens = TokenIssuer(
    settings.secret_key,
    algorithm=settings.jwt_algorithm,
    expire_minutes=settings.access_token_expire_minutes,
)

# Personal API keys: "azuregos_" + random, stored as SHA-256 (shown once at creation).
API_KEY_PREFIX = "azuregos_"
api_keys = ApiKeys(API_KEY_PREFIX)
generate_api_key = api_keys.generate
hash_api_key = api_keys.hash
is_api_key = api_keys.is_key


def create_access_token(subject: str | uuid.UUID, extra: dict[str, Any] | None = None) -> str:
    return _tokens.create(subject, extra)


def decode_access_token(token: str) -> dict[str, Any]:
    return _tokens.decode(token)


# ── Secrets at rest ───────────────────────────────────────────────────────
class SecretDecryptionError(Exception):
    """A stored secret can't be decrypted (usually SECRET_KEY was rotated)."""


# Same key derivation as before the platform switch ("azuregos-secret"), so the saved ADO
# PAT and SSO secrets stay readable. Rotating SECRET_KEY invalidates them.
_box = SecretBox(settings.secret_key, context="azuregos-secret")


def encrypt_secret(plain: str) -> str:
    return _box.encrypt(plain)


def decrypt_secret(token: str) -> str:
    plain = _box.decrypt(token)
    if plain is None:
        raise SecretDecryptionError("Stored secret could not be decrypted")
    return plain
