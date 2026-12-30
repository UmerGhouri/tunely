"""API routers, one per area. ``API_ROUTERS`` are mounted under /api; the dashboard router goes last."""

from . import dashboard, experiments, health, insights, ops

API_ROUTERS = [health.router, experiments.router, ops.router, insights.router]

__all__ = ["API_ROUTERS", "dashboard"]
