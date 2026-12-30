"""Serves the built React dashboard (single-page app) for every path outside /api."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from ..deps import SettingsDep

router = APIRouter(include_in_schema=False)

NOT_BUILT = (
    "<h1>Tunely server is running</h1><p>The dashboard has not been built. "
    "Run <code>npm install &amp;&amp; npm run build</code> in <code>frontend/dashboard/</code>, "
    "or use the API at <a href='/docs'>/docs</a>.</p>"
)


@router.get("/{path:path}")
def spa(path: str, settings: SettingsDep):
    if path.startswith("api/"):
        raise HTTPException(404)
    static = settings.static_dir.resolve()
    target = (static / path).resolve()
    if path and target.is_file() and static in target.parents:
        return FileResponse(target)
    index = static / "index.html"
    if index.is_file():
        return FileResponse(index)
    return HTMLResponse(NOT_BUILT)
