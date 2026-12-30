"""Tunely server: REST API for the dashboard and IC Ops, plus the built dashboard itself.

The server never runs experiments; it reads the shared SQLite state and appends
IC Ops commands, which the engine (in the notebook process) applies between
tasks. That keeps the notebook in charge of user code (datasets, metric
functions) and lets either side restart independently.

This module only assembles the app. Endpoints live in ``routers/``, request
bodies in ``schemas.py``, read-side logic in ``services.py`` and settings in
``config.py``.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .. import __version__
from ..storage.store import Store
from .config import ServerSettings
from .routers import API_ROUTERS, dashboard

API_PREFIX = "/api"


def create_app(store: Store | None = None, settings: ServerSettings | None = None) -> FastAPI:
    app = FastAPI(title="Tunely", version=__version__)
    app.state.store = store or Store()
    app.state.settings = settings or ServerSettings()

    if app.state.settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=app.state.settings.cors_origins,
                           allow_methods=["*"], allow_headers=["*"])

    for router in API_ROUTERS:
        app.include_router(router, prefix=API_PREFIX)
    app.include_router(dashboard.router)  # catch-all, so it must come last
    return app
