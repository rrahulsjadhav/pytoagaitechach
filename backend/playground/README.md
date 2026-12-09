# Backend playground

Python lesson demos and standalone backend exercises live here. Their tests
are collected in `backend/tests/playground/`. Shared exercise datasets and
generated output live in the repository-level `data/` directory.

## Documents API and MCP

From the repository root:

```cmd
uv run --project backend uvicorn --app-dir backend/playground documents_api:app --reload --port 8000
```

The API stores documents in memory and exposes list, get, and create routes.
Open `http://127.0.0.1:8000/docs` for Swagger UI. The same service exposes
`http://127.0.0.1:8000/mcp` with list, get, and create document tools. The
store resets when the process restarts. Duplicate titles return `409 Conflict`.
The repository-level `.mcp.json` configures the MCP endpoint for VS Code.

## SSE stream service

Start the stream server on port 8001:

```cmd
uv run --project backend uvicorn --app-dir backend/playground stream_sse_demo:app --reload --port 8001
```

From another terminal, inspect normal and fail-mode frames:

```cmd
curl.exe -N "http://127.0.0.1:8001/stream"
curl.exe -N "http://127.0.0.1:8001/stream?fail=true"
```

Normal mode sends word frames followed by `done`; fail mode sends an `error`
event after partial output. To run its tests from the repository root:

```cmd
cd backend
uv run pytest tests/playground/test_stream_sse_demo.py
```

## Token budget

```cmd
cd backend
uv run python playground/token_budget.py
```

By default, the script reads `data/tickets.csv` from the repository root,
counts tokens locally, and estimates capacity from an 8,000-token budget with
500 tokens reserved for the reply. Override the defaults with `--csv`,
`--budget`, and `--reserve`.

## Cost control and caching

Configure `ATLAS_LLM_API_KEY` in `backend/.env`, then run:

```cmd
cd backend
uv run python playground/cost_control_demo.py
```

The exercise logs call metadata to `data/calls.jsonl`, uses pandas to report
cost, demonstrates a process-local cache, and verifies that the small budget
refuses an unaffordable call before sending it. The LLM call itself requires a
valid key; the tests use a fake client.
