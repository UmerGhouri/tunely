"""Experiments and their runs: list, detail, per-chunk history, one run."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import services
from ..deps import ExperimentDep, SettingsDep, StoreDep

router = APIRouter(prefix="/experiments", tags=["experiments"])


@router.get("")
def list_experiments(store: StoreDep, settings: SettingsDep):
    return [services.experiment_view(e, settings.live_after_s) for e in store.list_experiments()]


@router.get("/{exp_id}")
def experiment_detail(exp: ExperimentDep, store: StoreDep,
                      settings: SettingsDep):
    return services.experiment_detail(store, exp, settings.live_after_s)


@router.get("/{exp_id}/history")
def experiment_history(exp: ExperimentDep, store: StoreDep):
    return {str(k): v for k, v in store.experiment_history(exp["id"]).items()}


@router.get("/{exp_id}/runs/{run_id}")
def run_detail(run_id: int, exp: ExperimentDep, store: StoreDep):
    r = store.get_run(run_id)
    if r is None or r["experiment_id"] != exp["id"]:
        raise HTTPException(404, "run not found")
    r.pop("stats", None)
    return {"run": r, "history": store.chunk_history(run_id)}
