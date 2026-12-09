# Python to Agentic AI

Learning workspace for the Atlas project and its Python and React course
exercises.

## Repository layout

- `backend/playground/` — Python lesson demos and standalone services.
- `backend/src/` — evolving Atlas Python package.
- `backend/tests/` — Atlas and playground tests.
- `frontend/playground/` — React lesson demos and Try it exercises.
- `frontend/src/` — evolving Atlas frontend source.
- `data/` — shared datasets and generated exercise output.
- `docs/` — course PDFs and documentation.

## Run the playground

### With Docker

From the repository root, build and start the frontend, documents API, and SSE
service:

```cmd
docker compose up --build -d
```

Open the UI at `http://localhost:8080`, the API docs at
`http://localhost:8100/docs`, and the SSE stream at `http://localhost:8101/stream`.
The UI container proxies API and stream requests over the Compose network.
Stop the containers with:

```cmd
docker compose down
```

View service logs with `docker compose logs -f`.

### Run directly in CMD

Open three terminals at the repository root. In the first:

```cmd
cd backend
uv sync
uv run uvicorn --app-dir playground documents_api:app --reload --port 8000
```

In the second terminal:

```cmd
cd backend
uv run uvicorn --app-dir playground stream_sse_demo:app --reload --port 8001
```

In the third terminal:

```cmd
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the URL Vite prints (normally `http://localhost:5173`). See
`frontend/README.md` for the Day 7–9 UI exercises and
`backend/playground/README.md` for the Python examples.
The frontend proxy targets are in `frontend/.env`; copy
`frontend/.env.example` to restore the defaults. Backend LLM exercises use
`backend/.env`; no backend API key is needed to run the services.

## Validate

```cmd
cd backend
uv sync
uv run pytest
uv run ruff check src tests
cd ..\frontend
npm.cmd run lint
npm.cmd run build
```
