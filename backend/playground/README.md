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

## Day 10: versioned Jinja triage prompt

The standalone script loads the severity/team context from
`playground/triage_context.json`, renders a strict Jinja prompt version from
`playground/templates/triage/`, and classifies five reproducibly sampled rows
from the first 30,000 records in `data/tickets_export.csv`. The supplied export
contains 199,999 generated rows; its first 30,000 are used as the sample pool.
Version `v3` adds examples to `v2`, and each call reports a hash-based prompt ID.

Put `ATLAS_LLM_API_KEY` and any model/base URL overrides in
`backend/playground/.env`. From the repository root, run:

```cmd
cd backend\playground
uv run --project .. python day10_triage_demo.py --dry-run
uv run --project .. python day10_triage_demo.py
```

The first command renders the five prompts without network requests. The second
makes five live calls using version `v3` by default. Choose version `v2`, a
different deterministic sample size/seed, or another input CSV with:

```cmd
uv run --project .. python day10_triage_demo.py --version v2 --sample-size 5 --seed 10
uv run --project .. python day10_triage_demo.py --csv ..\..\data\tickets.csv --pool-size 1000
```

Run the offline tests from `backend`:

```cmd
uv run pytest tests\playground\test_day10_triage_demo.py
```

## Day 11: embed and compare

This exercise follows Day 11 Try it 1: it embeds the ten ticket titles from the
lesson plus the `VPN works` / `VPN does not work` pair using OpenAI
`text-embedding-3-small`. It prints the normalized cosine-similarity matrix,
each title's nearest neighbour, and whether the unnormalized dot-product
neighbour rankings match. The embeddings are pickled under
`data/embeddings/day11_try1_embeddings.pkl`, then loaded into memory for the
comparison and explicitly unloaded at the end. The generated pickle is ignored
by Git. Only load pickle files created by this exercise; unpickling untrusted
files can execute code.

Configure `ATLAS_LLM_API_KEY` in `backend/playground/.env`, then run from the
repository root:

```cmd
cd backend\playground
uv run --project .. python day11_embed_compare.py
```

Reuse the saved vectors without making another API request:

```cmd
uv run --project .. python day11_embed_compare.py --reuse
```

Inspect what is stored in the pickle, without making an API request:

```cmd
uv run --project .. python inspect_day11_embeddings.py
```

By default, this prints the model, vector shape and dtype, each input text, and
the first eight values of each vector. To print all vector coordinates:

```cmd
uv run --project .. python inspect_day11_embeddings.py --full-vectors
```

You can inspect a different trusted pickle with `--pickle path\to\file.pkl`.
Never load a pickle from an untrusted source.

Run the offline tests from `backend`:

```cmd
uv run pytest tests\playground\test_day11_embed_compare.py
uv run pytest tests\playground\test_inspect_day11_embeddings.py
```

## Day 11: store and filter

This exercise follows Try it 3. It reads Markdown articles and YAML metadata
from the shared `data/kb/` folder, chunks by heading with the article and
section title prefixed, and embeds each chunk and query with
`text-embedding-3-small`. It upserts the same stable chunk IDs into two
persistent Chroma collections: `atlas_kb` configured for cosine and
`atlas_kb_l2` using Chroma's default L2 metric. Their data lives under
`data/chroma_day11_try3/`, ignored by Git.

The script compares the top results and their score scales for
`VPN keeps dropping at home`. It then searches for `How do I reset it?` with
and without the default `team=network` filter. The filter is applied by Chroma
before the top-k limit. The final output contrasts this with the incorrect
approach of filtering only after retrieving the global top-k. A smaller top-2
example highlights how late filtering can lose eligible records.

Configure `ATLAS_LLM_API_KEY` in `backend/playground/.env`, then run from the
repository root:

```cmd
cd backend\playground
uv run --project .. python day11_store_filter.py
```

Options include `--top-k 5`, `--filter-team network`, `--kb-dir ..\..\data\kb`,
and `--store-dir ..\..\data\chroma_day11_try3`. The indexing operation removes
the previous records for this exercise marker and upserts current chunks, so
re-running does not duplicate them. This makes an embedding API request for
the current chunks and queries each time.

Run the offline tests from `backend`:

```cmd
uv run pytest tests\playground\test_day11_store_filter.py
```
