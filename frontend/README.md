# Atlas frontend

The React + TypeScript + Vite workspace. Lesson demos and Try it exercises
live in `playground/`; evolving Atlas UI code belongs in `src/`.

## Run locally

Open separate terminals at the repository root. In the first terminal, start
the documents API:

```cmd
cd backend
uv sync
uv run uvicorn --app-dir playground documents_api:app --reload --port 8000
```

In a second terminal, start the SSE service for the streaming exercise:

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
npm.cmd run lint
npm.cmd run build
```
