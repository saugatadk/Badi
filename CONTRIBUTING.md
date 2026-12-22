# Contributing

Follow the install steps in the [README](README.md#install) first.

## Working on it

Run these in two terminals. Both reload when you save.

```bash
uv run uvicorn backend.main:app --reload
npm --prefix frontend run dev              # http://localhost:5173, forwards /api to port 8000
```

## Checks

CI runs all of these on every pull request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov

cd frontend
npm run lint
npm test
npm run build                              # includes the type check
```

`uv run ruff format .` and `npm run format` fix formatting.

Integration tests need FalkorDB (`docker compose up -d`). Set `BADI_TEST_FALKORDB_HOST` and `BADI_TEST_FALKORDB_PORT` to use a different one. The tests ignore your `.env`, so they never use your graph or your Gemini key.

## Before you change these

- **Status rules** in `backend/services/observations.py` decide when a road counts as safe. Explain the reasoning in the pull request and extend `tests/unit/test_status_policy.py`.
- **New POST endpoints** need `dependencies=OPERATOR`. A test fails without it.
- **Response models** in `backend/models.py` are mirrored in `frontend/src/types.ts`.
- **Dependencies**: use `uv add` or `npm install` so that the lock file changes too.

Add notable changes to [CHANGELOG.md](CHANGELOG.md).
