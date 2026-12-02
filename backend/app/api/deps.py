"""Shared FastAPI dependencies: authentication (zollo_platform.auth) + role checks."""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from zollo_platform.auth import BearerAuth

from app.core.security import is_api_key
from app.db import get_db
from app.models.user import User
from app.services import user_service

auth = BearerAuth(
    get_db=get_db,
    resolve_token=user_service.resolve_token,
    is_api_key=is_api_key,
    description=(
        "A session token from POST /api/auth/login or a federated sign-in, "
        "or a personal API key (azuregos_…)."
    ),
)

# The caller; 401 without a valid session token or API key.
get_current_user = auth.get_current_user
# The caller signed in with a session: API keys are refused, so a leaked key can't
# mint more keys or change the account's password.
get_session_user = auth.get_session_user


async def signed_in_with_api_key(
    creds: HTTPAuthorizationCredentials | None = Depends(auth.scheme),
) -> bool:
    """Whether the caller sent an API key rather than a session token."""
    return creds is not None and is_api_key(creds.credentials)


def refuse_password_from_api_key(via_key: bool) -> None:
    """Setting a password with an API key would turn a leaked key into a sign-in that
    outlives revoking it, so passwords are only set from a session."""
    if via_key:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Setting a password needs a session sign-in, not an API key",
        )


def _forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


async def get_current_staff(user: User = Depends(get_current_user)) -> User:
    """Any admin role, portal admins included. Routes using this must still
    scope portal admins to their portals (``User.can_manage_portal``)."""
    if not user.is_staff:
        raise _forbidden("Administrator privileges required")
    return user


async def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """An admin or super admin."""
    if not user.is_admin:
        raise _forbidden("Administrator privileges required")
    return user


async def get_current_super_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_super_admin:
        raise _forbidden("Super administrator privileges required")
    return user
