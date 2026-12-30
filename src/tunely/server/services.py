"""Read-side logic behind the API: turns stored rows into the shapes the dashboard uses.

Kept free of FastAPI so it can be tested and reused without a web server.
"""

from __future__ import annotations

import time

from ..core.ranking import pareto_front, parse_goals, rank_runs
from ..storage.store import Store


def is_live(exp: dict, live_after_s: float) -> bool:
    return exp["status"] == "running" and (time.time() - (exp.get("heartbeat_at") or 0)) < live_after_s


def experiment_view(exp: dict, live_after_s: float) -> dict:
    exp = dict(exp)
    exp["live"] = is_live(exp, live_after_s)
    if exp["status"] == "running" and not exp["live"]:
        exp["status_note"] = "engine not responding (notebook kernel stopped?)"
    return exp


def experiment_detail(store: Store, exp: dict, live_after_s: float) -> dict:
    runs = store.list_runs(exp["id"])
    metrics: list[str] = []
    counts: dict[str, int] = {}
    for r in runs:
        r.pop("stats", None)
        for name in (r.get("estimates") or {}):
            if name not in metrics:
                metrics.append(name)
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"experiment": experiment_view(exp, live_after_s), "runs": runs, "metrics": metrics, "counts": counts}


def shared_work_summary(store: Store, exp_id: int) -> dict:
    rows = store.shared_work(exp_id)
    return {"rows": rows,
            "builds": sum(r["builds"] for r in rows),
            "reuses": sum(r["hits"] for r in rows),
            "duplicate_builds": sum(max(0, r["builds"] - 1) for r in rows),
            "seconds_built": sum(r["seconds"] for r in rows)}


def rerank(store: Store, exp: dict, goals: list[dict], pareto: dict[str, str], include_stopped: bool) -> dict:
    """Re-rank and compute the Pareto front from stored estimates, without re-running anything."""
    runs = [r for r in store.list_runs(exp["id"]) if r["chunks_done"] > 0]
    if not include_stopped:
        runs = [r for r in runs if r["status"] != "stopped"]
    parsed = parse_goals(goals or exp.get("goals") or [])
    ranking = [r["id"] for r in rank_runs(runs, parsed)] if parsed else [r["id"] for r in runs]
    front = pareto_front(runs, pareto) if pareto else []
    return {"ranking": ranking, "front": front}
