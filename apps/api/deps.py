"""Shared FastAPI dependencies."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request

from apps.api.auth.security import current_user
from apps.api.services import owns


def graphs(request: Request):
    return request.app.state.graphs


def owned_thread(thread_id: str, user: dict = Depends(current_user)) -> str:
    """Tenant scoping: a user can only touch threads whose id starts with their user id."""
    if not owns(user, thread_id):
        raise HTTPException(404, "thread not found")
    return thread_id
