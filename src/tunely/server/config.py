"""Server settings, read from environment variables so the same image runs locally and on a VPS.

    TUNELY_HOME            state folder (SQLite DB, MLflow, checkpoints); see tunely.settings
    TUNELY_CORS_ORIGINS    comma-separated origins allowed to call the API from a browser
                           (default: the Vite dev server). Not needed when the dashboard
                           is served by this server or behind the same reverse proxy.
    TUNELY_LIVE_AFTER_S    an experiment counts as live if its engine wrote a heartbeat
                           within this many seconds (default 10)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

STATIC_DIR = Path(__file__).parent / "static"
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def _origins() -> list[str]:
    raw = os.environ.get("TUNELY_CORS_ORIGINS")
    if raw is None:
        return list(DEV_ORIGINS)
    return [o.strip() for o in raw.split(",") if o.strip()]


@dataclass(frozen=True)
class ServerSettings:
    cors_origins: list[str] = field(default_factory=_origins)
    live_after_s: float = field(default_factory=lambda: float(os.environ.get("TUNELY_LIVE_AFTER_S", "10")))
    static_dir: Path = STATIC_DIR
