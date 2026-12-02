"""Personal API keys for the REST API and /mcp (managed only from a session, never a key)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session_user
from app.api.openapi import mcp_exclude
from app.db import get_db
from app.models.user import User
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyRead
from app.services import api_key_service

router = APIRouter(prefix="/api-keys", tags=["api-keys"])

_KEYS_NEED_A_SESSION = mcp_exclude("API keys can't manage API keys; use the web UI.")


@router.get("", response_model=list[ApiKeyRead], openapi_extra=_KEYS_NEED_A_SESSION)
async def list_api_keys(
    user: User = Depends(get_session_user), db: AsyncSession = Depends(get_db)
) -> list[ApiKeyRead]:
    """Your API keys, newest first (names and prefixes; never the keys themselves)."""
    return [ApiKeyRead.model_validate(k) for k in await api_key_service.list_keys(db, user)]


@router.post(
    "",
    response_model=ApiKeyCreated,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=_KEYS_NEED_A_SESSION,
)
async def create_api_key(
    payload: ApiKeyCreate,
    user: User = Depends(get_session_user),
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreated:
    """Create a key. The full key is returned once; only its hash is stored."""
    try:
        row, key = await api_key_service.create_key(db, user, payload.name)
    except api_key_service.ApiKeyLimitError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ApiKeyCreated(**ApiKeyRead.model_validate(row).model_dump(), key=key)


@router.delete(
    "/{key_id}", status_code=status.HTTP_204_NO_CONTENT, openapi_extra=_KEYS_NEED_A_SESSION
)
async def revoke_api_key(
    key_id: uuid.UUID,
    user: User = Depends(get_session_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Revoke a key. Anything using it stops working at once."""
    try:
        await api_key_service.revoke_key(db, user, key_id)
    except api_key_service.ApiKeyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
