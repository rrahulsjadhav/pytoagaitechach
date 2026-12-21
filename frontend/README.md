# Atlas frontend

The React + TypeScript + Vite workspace. Lesson demos and Try it exercises
live in `playground/`; evolving Atlas UI code belongs in `src/`.

## Run locally

### Docker

From the repository root, build and start the full stack:

```cmd
docker compose up --build -d
```

The UI is at `http://localhost:8080`. It proxies `/api` to the documents API
and `/stream` to the SSE service inside the Docker network. API docs are at
`http://localhost:8100/docs`; the stream service is published on port 8101.
Stop with `docker compose down`.

### Local development

Open separate terminals at the repository root. Start the documents API:

```cmd
cd backend
uv sync
uv run uvicorn --app-dir playground documents_api:app --reload --port 8000
```

In another terminal, start the stream service:

```cmd
cd backend
uv run uvicorn --app-dir playground stream_sse_demo:app --reload --port 8001
```

In a third terminal, start the UI:

```cmd
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`). Vite
proxies `/api` and `/stream` to the services using
`ATLAS_API_PROXY_TARGET` and `ATLAS_STREAM_PROXY_TARGET` from `.env`. The
frontend `.env` contains only local proxy URLs, not secrets. Restore its
defaults with `copy .env.example .env`.

## Day 7 and Day 9 exercises

The Playground includes controlled forms, effects and cleanup, a reducer with
dispatch buttons, React Router routes, a fake sign-in guard, TanStack Query
load/create behavior, cancellable document requests, SSE streaming, lazy Chat
loading, and a virtualized 10,000-row list. The fake sign-in and bearer token
are for learning only, not production authentication.

Open routes directly, including `/documents`, `/documents/1`, and `/chat`.
When signed out, `/chat` redirects to sign-in and returns after the fake sign-in.
The Documents view includes query caching, creation, and the virtualized list.

## Atlas MCP agent and inspector

The `/atlas` playground route provides a streaming ticket-support agent and an
MCP inspector for the Atlas tracker and local-files servers. Start the combined
MCP and UI API service from the repository root:

```powershell
uv run --project backend uvicorn --app-dir backend\playground atlas_mcp_servers:tracker_app --host 127.0.0.1 --port 8000
```

Set `ATLAS_LLM_API_KEY` in `backend/playground/.env` or `backend/.env`, then
start Vite in another terminal:

```powershell
cd frontend
npm.cmd run dev
```

Open `/atlas` on the Vite URL. The inspector discovers tool schemas and the
reusable ticket prompt, lets you invoke tools with JSON arguments, and shows
recent calls made by the agent. The browser never receives the model API key.
The tracker service also exposes its MCP endpoint at `http://127.0.0.1:8000/mcp`.

## Split and measure

The Chat page is lazy-loaded and emitted as its own production chunk. Run the
bundle-size budget check:

```cmd
npm.cmd run size
```

It enforces a 125 KiB gzip budget for initial JavaScript and 15 KiB gzip for
the Chat chunk. The virtualized list keeps only viewport rows plus overscan in
the DOM; use React DevTools Profiler to record render durations.

## Validate and build

```cmd
npm.cmd test
npm.cmd run test:coverage
npm.cmd run lint
npm.cmd run build
```

Playground user-facing tests and MSW setup are in `playground/test/`. The
coverage command enforces branch, function, line, and statement thresholds.
Unhandled network requests fail tests so each exercised API/stream path must
have an explicit MSW handler. The current thresholds are 30% branches, 40%
functions, and 45% lines and statements.
