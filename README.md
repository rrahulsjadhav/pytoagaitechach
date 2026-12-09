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

Open three terminals at the repository root. Start the documents API in the
first terminal:

```cmd
cd backend
uv sync
uv run uvicorn --app-dir playground documents_api:app --reload --port 8000
```

Start the stream service in the second terminal:

```cmd
cd backend
uv run uvicorn --app-dir playground stream_sse_demo:app --reload --port 8001
```

Start the frontend in the third terminal:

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
