"""FastAPI + Uvicorn + SSE persistent background service (``clerkd``)."""

from __future__ import annotations

from .app import create_app

__all__ = ["create_app"]
