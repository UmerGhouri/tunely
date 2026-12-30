"""FastAPI dependencies shared by the routers, as ``Annotated`` aliases."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ..storage.store import Store
from .config import ServerSettings


def get_store(request: Request) -> Store:
    return request.app.state.store


def get_settings(request: Request) -> ServerSettings:
    return request.app.state.settings


StoreDep = Annotated[Store, Depends(get_store)]
SettingsDep = Annotated[ServerSettings, Depends(get_settings)]


def get_experiment(exp_id: int, store: StoreDep) -> dict:
    """The experiment named in the path, or a 404."""
    exp = store.get_experiment(exp_id)
    if exp is None:
        raise HTTPException(404, f"experiment {exp_id} not found")
    return exp


ExperimentDep = Annotated[dict, Depends(get_experiment)]
