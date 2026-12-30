"""Interactive Control (IC Ops): queue stop / resume / clone / delete commands for a live experiment.

The server only appends to the queue; the engine applies each op between tasks
and records the outcome, which the dashboard polls via GET /api/ops/{op_id}.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import services
from ..deps import ExperimentDep, SettingsDep, StoreDep
from ..schemas import OpRequest

router = APIRouter(tags=["ic-ops"])


@router.post("/experiments/{exp_id}/ops")
def enqueue_op(req: OpRequest, exp: ExperimentDep, store: StoreDep,
               settings: SettingsDep):
    if not services.is_live(exp, settings.live_after_s):
        raise HTTPException(409, "this experiment is not running, so there is nothing to steer")
    if req.op != "stop_experiment":
        if req.run_id is None:
            raise HTTPException(422, "run_id is required")
        r = store.get_run(req.run_id)
        if r is None or r["experiment_id"] != exp["id"]:
            raise HTTPException(404, "run not found")
    payload = {"overrides": req.overrides, "warm_start": req.warm_start} if req.op == "clone" else {}
    op_id = store.enqueue_op(exp["id"], req.op, req.run_id, payload, source="user")
    return {"op_id": op_id, "status": "pending"}


@router.get("/experiments/{exp_id}/ops")
def list_ops(exp: ExperimentDep, store: StoreDep):
    return store.list_ops(exp["id"])


@router.get("/ops/{op_id}")
def get_op(op_id: int, store: StoreDep):
    op = store.get_op(op_id)
    if op is None:
        raise HTTPException(404, "op not found")
    return op
