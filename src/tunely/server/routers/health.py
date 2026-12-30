"""GET /api/health: liveness check used by Docker and the CLI."""

from __future__ import annotations

from fastapi import APIRouter

from ... import __version__
from ..deps import StoreDep

router = APIRouter(tags=["health"])


@router.get("/health")
def health(store: StoreDep):
    return {"ok": True, "version": __version__, "db": store.path}
