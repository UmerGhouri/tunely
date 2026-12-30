# Contributing to Tunely

Thanks for helping. The [developer guide](../docs/development.md) explains the repository layout, how the
engine and server fit together, where to make common changes, and how to run the tests.

Quick start:

```bash
python -m venv .venv && .venv/Scripts/pip install -e ".[dev,rag,tracking]"   # .venv/bin on Linux/macOS
pytest && ruff check src tests benchmarks
```

Before opening a pull request:

- `pytest` and `ruff check src tests benchmarks` pass.
- New behaviour has a test (`tests/`), and user-facing changes are reflected in `docs/`.
- If you changed the dashboard, you ran `npm run build` in `frontend/dashboard` and committed
  `src/tunely/server/static`.
