# Atlas backend

The evolving Python project lives in `src/atlas/`. Individual course exercises
and standalone demos are in `playground/`; tests are in `tests/`. Shared
datasets are kept in the repository-level `..\data` directory.

## Set up

From the repository root:

```cmd
uv sync --project backend
```

## Run the evolving Atlas package

```cmd
uv run --project backend atlas --version
```

## Run the backend playground services

From the repository root, start each service in its own terminal for local
development:

```cmd
uv run --project backend uvicorn --app-dir backend/playground documents_api:app --reload --port 8000
uv run --project backend uvicorn --app-dir backend/playground stream_sse_demo:app --reload --port 8001
```

For the full Docker stack, run `docker compose up --build -d` from the
repository root. The API and SSE endpoints are published on ports 8100 and
8101 to avoid conflicts with local development servers.

The documents API provides Swagger UI at `http://127.0.0.1:8000/docs` and an
MCP endpoint at `http://127.0.0.1:8000/mcp`. The SSE service streams at
`http://127.0.0.1:8001/stream`.

## Test and lint

From the repository root, enter `backend` first:

```cmd
cd backend
uv run pytest
uv run ruff check src tests
```

## LLM configuration

Copy `.env.example` to `.env` in this directory and configure
`ATLAS_LLM_API_KEY` before running exercises that call an LLM. Keep `.env`
private; token counting and tests do not require a key.
