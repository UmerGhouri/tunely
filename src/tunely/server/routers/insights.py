"""What an experiment learned: the audit log, shared-work stats and re-ranking / Pareto view."""

from __future__ import annotations

from fastapi import APIRouter

from .. import services
from ..deps import ExperimentDep, StoreDep
from ..schemas import RankRequest

router = APIRouter(prefix="/experiments/{exp_id}", tags=["insights"])


@router.get("/audit")
def audit_log(exp: ExperimentDep, store: StoreDep):
    return store.audit_log(exp["id"])


@router.get("/shared-work")
def shared_work(exp: ExperimentDep, store: StoreDep):
    return services.shared_work_summary(store, exp["id"])


@router.post("/rank")
def rank(req: RankRequest, exp: ExperimentDep, store: StoreDep):
    """Re-rank and compute the Pareto front from stored estimates, without re-running."""
    return services.rerank(store, exp, [g.model_dump() for g in req.goals], req.pareto, req.include_stopped)
