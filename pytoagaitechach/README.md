%%writefile README.md
# Atlas Copilot

An enterprise support-and-knowledge copilot: ingests tickets and documents,
answers questions with citations, and will act through a team of agents.

## Setup
```bash
git clone https://github.com/<you>/atlas-copilot && cd atlas-copilot
uv sync            # creates .venv from uv.lock, dev tools included
```

## Run
```bash
uv run atlas --version
```

## Test and lint
```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

## Architecture
_Placeholder._ `src/atlas/` holds one package; modules arrive as the project grows:
`models/` (Day 2), `ingest/` (Day 3), `api/` (Day 4), `agents/` (later).

## LLM configuration

`src/atlas/llm_settings.py` provides optional settings for OpenAI-compatible
LLM clients. Copy `.env.example` to `.env` and set `ATLAS_LLM_API_KEY` before
making a model request. The model defaults to `gpt-4o-mini`; base URL, timeout,
and retry count can also be configured with the `ATLAS_LLM_*` environment
variables. Keep `.env` private and never commit API keys.

## Frontend

The standalone React + TypeScript frontend lives in `src/atlasUi/`. From that
directory, install dependencies and start Vite with:

```cmd
npm.cmd install
npm.cmd run dev
```

See `src/atlasUi/README.md` for build and lint commands.