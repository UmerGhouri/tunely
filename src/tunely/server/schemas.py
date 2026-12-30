"""Request bodies accepted by the API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class OpRequest(BaseModel):
    op: Literal["stop", "resume", "clone", "delete", "stop_experiment"]
    run_id: int | None = None
    overrides: dict = Field(default_factory=dict)
    warm_start: bool = False


class GoalIn(BaseModel):
    metric: str
    direction: Literal["max", "min"] = "max"


class RankRequest(BaseModel):
    goals: list[GoalIn] = Field(default_factory=list)
    pareto: dict[str, Literal["max", "min"]] = Field(default_factory=dict)
    include_stopped: bool = True
