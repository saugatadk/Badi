"""Operator authentication for endpoints that change state or spend money."""

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend import config

_bearer = HTTPBearer(auto_error=False, description="The BADI_OPERATOR_TOKEN configured on the server")


def require_operator(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> None:
    """Rejects the request unless it carries the operator token."""
    if not config.OPERATOR_TOKEN:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Write access is disabled. Set BADI_OPERATOR_TOKEN on the server to enable it.",
        )
    supplied = credentials.credentials if credentials else ""
    if not secrets.compare_digest(supplied.encode(), config.OPERATOR_TOKEN.encode()):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "A valid operator token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
