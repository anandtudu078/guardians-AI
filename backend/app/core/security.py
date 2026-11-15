"""Authentication for the privileged Guardians management plane.

Agents authenticate to ``/v1/intercept`` with their own ``gkey_`` tokens. Operators
authenticate to the control plane (credentials, policies, integrations, settings and
audit data) with the single admin key held in ``GATEWAY_API_KEY``.
"""

import secrets
from typing import Optional

from fastapi import Header, HTTPException, status

from app.core.config import settings

API_KEY_HEADER = "x-api-key"


def require_admin_key(x_api_key: Optional[str] = Header(default=None, alias=API_KEY_HEADER)) -> None:
    """Reject unauthenticated callers before a control-plane route runs."""
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Missing required '{API_KEY_HEADER}' header for the Guardians control plane.",
            headers={"WWW-Authenticate": API_KEY_HEADER},
        )

    if not secrets.compare_digest(x_api_key, settings.GATEWAY_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Invalid '{API_KEY_HEADER}' token.",
        )
