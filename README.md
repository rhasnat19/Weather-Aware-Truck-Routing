# Weather-Aware Truck Routing

Plan the safest truck route. For a trip, the app finds three route options and samples time-aware weather at checkpoints along each one. It scores risk with load-weight rules, recommends the best route, and shows a 0–48 h weather heatmap along the corridor.

> **Status:** project foundation is in place; features are in progress.

## Stack

- **Backend:** Python 3.13, Django 6.0, Django REST Framework, drf-spectacular (OpenAPI), uv
- **Frontend:** React 19 (React Compiler), TypeScript, Vite, MUI, TanStack Query, openapi-fetch
- **Quality:** ruff, mypy (strict), pytest · ESLint, Prettier, tsc (strict), Vitest · GitHub Actions CI

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Node 22.12+.

```bash
make setup   # install dependencies, create backend/.env
make dev     # Django on :8000, Vite on :5173
```

Open http://localhost:5173. API docs are at http://127.0.0.1:8000/api/docs/.

## Commands

| Command          | What it does                                      |
| ---------------- | ------------------------------------------------- |
| `make check`     | every quality gate CI runs                        |
| `make test`      | backend and frontend tests                        |
| `make fmt`       | format both apps                                  |
| `make api-types` | regenerate the OpenAPI schema and frontend types  |

## Layout

```
backend/    Django API: config/ (settings, urls), apps/ (feature apps)
frontend/   React app: src/api (typed client), src/features (UI by feature)
```
