# Contributing to Guardians AI

## Prerequisites

- Python **3.12** (see `.python-version`; `backend/runtime.txt` pins the deploy runtime)
- Node.js **20+** and npm
- Docker (only for the PostgreSQL smoke test)
- Optional: `make` — every task below also works directly through the Python runner

## Quick start

```bash
# 1. Environment files
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
# fill in DATABASE_URL, GATEWAY_API_KEY, and the Supabase values

# 2. Dependencies
uv venv && uv pip install -r backend/requirements-dev.txt
npm --prefix frontend install

# 3. Check the environment before debugging a mysterious 503
python scripts/dev.py doctor

# 4. Run both servers
python scripts/dev.py dev
```

`doctor` validates the env files, the toolchain versions, and database reachability. When the
Supabase direct host is only resolvable over IPv6, it tells you to switch `DATABASE_URL` to the
pooler host on port `6543`.

## Tasks

| Command | What it does |
| --- | --- |
| `python scripts/dev.py doctor` | env files, Python/Node versions, database reachability |
| `python scripts/dev.py dev` | FastAPI on `:8000` + Next.js on `:3000` |
| `python scripts/dev.py test` | backend `pytest` and frontend `vitest` |
| `python scripts/dev.py test-pg` | starts compose Postgres and runs the migration/JSON smoke test |
| `python scripts/dev.py lint` | `ruff check` and `eslint` |
| `python scripts/dev.py format` | `ruff format` for the backend |
| `python scripts/dev.py typecheck` | `tsc --noEmit` |
| `python scripts/dev.py check` | lint, typecheck, tests, production build |

`make <task>` delegates to the same runner when `make` is installed.

## Before opening a pull request

1. `python scripts/dev.py check` passes.
2. `python scripts/dev.py test-pg` passes if you touched models or migrations.
3. The PR template's test plan is filled in.

CI runs the same commands on Python 3.12 and Node 20 against a real PostgreSQL service. `main` is
protected: changes land through a pull request with the backend and frontend checks green.

## Commit style

Conventional prefixes, matching the existing history:

```
feat(intercept): ...
fix(auth): ...
test(frontend): ...
ci: ...
chore(repo): ...
```

Keep each commit to one concern; the gateway's rule engine, persistence, and control-plane auth
each have focused tests, so a change that touches behavior should extend them.

## Project layout

- `backend/app/services/rule_engine.py` — deterministic sanitizer (no LLM, no network)
- `backend/app/api/v1/endpoints/intercept.py` — public interception path and audit reads
- `backend/app/services/config_store.py` — DB-backed policies, integrations, keys, settings
- `frontend/app/api/guardians/[...path]/route.ts` — authenticated proxy that holds the admin key
- `backend/migrations/` — idempotent SQL applied on startup
