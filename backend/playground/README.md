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

## Day 14: hand-built agent and budget stop

Set `ATLAS_LLM_API_KEY` in `backend/playground/.env` or `backend/.env`, then
run the standalone OpenAI-SDK agent from the repository root:

```cmd
uv sync --project backend
uv run --project backend python backend\playground\day14_handbuilt_agent.py
```

The default goal asks the agent to look up ticket `T-1042`, find the VPN fix
and calculate the remaining SLA minutes. Its hand-written tool loop provides
`calculator`, `search_kb` and `lookup_tickets`. The default one-call model
budget requires a tool call, then stops before the next model call; it logs
`stop_reason=budget_exceeded` and returns a fallback with any tool results
already found. Run with a higher budget to let the model synthesize a final
answer:

```cmd
uv run --project backend python backend\playground\day14_handbuilt_agent.py --max-model-calls 4
```

The run reason and partial tool results are appended to
`data/day14_agent_runs.jsonl`. Pass a different goal, model, or log path with
`"goal text"`, `--model`, and `--log-file`.

### Day 14: LangGraph version

This separate script builds an explicit `StateGraph` with `model`, `tools`, and
`budget_stop` nodes. It uses LangGraph's `ToolNode` for tool execution and
conditional graph edges for the model/tool loop and budget fallback:

```cmd
uv sync --project backend
uv run --project backend python backend\playground\day14_langgraph_agent.py
```

The same default goal, tools, sample ticket/knowledge base, one-call budget,
fallback, and dotenv locations are used. LangGraph runs are appended to
`data/day14_langgraph_agent_runs.jsonl`. Increase the budget to allow another
model call and a final response with:

```cmd
uv run --project backend python backend\playground\day14_langgraph_agent.py --max-model-calls 4
```

### Day 14: LangGraph human-in-the-loop ticket assistant

This graph looks up a ticket, uses the `search_kb`, `lookup_tickets`, and
`calculator` tools, then pauses at the `approve` node for a human review. An
unknown ticket ID always pauses first and asks the human to provide a ticket
record. The async SQLite checkpointer stores graph state in
`data/day14_human_loop_checkpoints.sqlite`, so a later process can resume using
the same thread ID.

Start a run with a stable thread ID. A known ticket proceeds to answer review:

```cmd
uv sync --project backend
uv run --project backend python backend\playground\day14_human_loop_agent.py --thread-id vpn-review-1 --ticket-id T-1042
```

Resume the pending answer review in a new invocation:

```cmd
uv run --project backend python backend\playground\day14_human_loop_agent.py --thread-id vpn-review-1 --feedback approve
```

For an unknown/random ticket, the first invocation pauses and prints the fields
it needs. Supply those ticket details as JSON on the next invocation with the
same thread ID:

```cmd
uv run --project backend python backend\playground\day14_human_loop_agent.py --thread-id random-ticket-1 --ticket-id T-9999
uv run --project backend python backend\playground\day14_human_loop_agent.py --thread-id random-ticket-1 --feedback "{\"ticket_id\":\"T-9999\",\"title\":\"VPN drops every hour\",\"status\":\"open\",\"priority\":\"P2\",\"opened_min_ago\":200,\"sla_h\":8}"
```

In Windows PowerShell, quoting for native commands may strip the JSON quotes.
The CLI accepts the resulting unquoted fields for this ticket schema, so the
command above can be entered as shown. Keep the ticket fields in the displayed
order.

The graph then researches and drafts an answer, and pauses again for approval.
Resume with `--feedback approve`, `--feedback reject`, or correction text; a
correction is sent back through the agent for a revised draft. Use a new thread
ID for a new conversation. To generate a browser-viewable graph without
configuring a model key:

```cmd
uv run --project backend python backend\playground\day14_human_loop_agent.py --thread-id graph-only --show-graph
```

This writes `data/day14_human_loop_graph.html`. Open that file in a browser
(internet access is needed to load Mermaid from its CDN). Choose a different
output path with `--graph-output`:

```cmd
uv run --project backend python backend\playground\day14_human_loop_agent.py --thread-id graph-only --show-graph --graph-output data\agent-graph.html
```

The graph flow is:

```mermaid
flowchart TD
    START --> lookup_record
    lookup_record -- ticket found --> agent
    lookup_record -- unknown ticket --> approve
    agent -- tool calls --> tools
    agent -- answer draft --> approve
    tools -- continue --> agent
    tools -- unknown ticket --> approve
    approve -- human ticket data or revision --> agent
    approve -- approved or rejected --> END
```

The run log is `data/day14_human_loop_runs.jsonl`. Checkpoint and run files are
local generated data and should not be committed.

## Atlas MCP ticket copilot

The standalone terminal client discovers tools and the reusable prompt from an
Atlas tracker MCP server over Streamable HTTP. It starts the local-files MCP
server over stdio itself. The tracker server uses `data/tickets.csv` as its
database and provides `get_ticket_status`, `create_ticket`, and
`list_open_tickets`. Ticket status is derived from `closed_at`; rows with no
closed timestamp are open. If IDs are duplicated in the CSV, the status tool
returns every matching row.

Start the tracker in one terminal from the repository root:

```powershell
uv sync --project backend
uv run --project backend uvicorn --app-dir backend\playground atlas_mcp_servers:tracker_app --host 127.0.0.1 --port 8000
```

In another terminal, set `ATLAS_LLM_API_KEY` in `backend/playground/.env` or
`backend/.env`, then give the copilot a goal:

```powershell
uv run --project backend python backend\playground\atlas_mcp_agent.py "Get status for ticket 1205"
uv run --project backend python backend\playground\atlas_mcp_agent.py "Create a high priority hardware ticket for VPN disconnects"
uv run --project backend python backend\playground\atlas_mcp_agent.py "List all open tickets"
```

The agent fetches the ticket tools from HTTP and file tools (`list_files`,
`read_file`, `write_file`) from its stdio child server. File access is restricted
to the configured root, which defaults to the repository's `data` directory.
Use `--files-root` to select another directory, or set `ATLAS_FILES_ROOT`.
The reusable `atlas_ticket_assistant` prompt is discovered from the tracker
server and loaded for the current goal; the model selects the relevant tools.
Terminal output streams as the model generates it. Set `ATLAS_TRACKER_MCP_URL`
or pass `--tracker-url` if the server is hosted elsewhere.

Run the offline tests from `backend`:

```cmd
uv run pytest tests\playground\test_atlas_mcp_servers.py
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

## Ticket RAG v2 with reranking

`tickets_rag.py` loads every record from `data/tickets.csv` into a persistent
Chroma vector store, embeds with normalized
`sentence-transformers/all-MiniLM-L6-v2` vectors, and uses cosine similarity
for candidate retrieval. It then reranks the top candidates with the Hugging
Face `cross-encoder/ms-marco-MiniLM-L-6-v2` model before LangChain sends the
selected tickets and query to the configured chat model. Answers are instructed
to use ticket citations.

Every runnable step has a descriptive trace name. The answer model is tagged
`answer`, and the CLI uses `astream_events` to print only that model's tokens;
retrieved sources are displayed separately after generation. A `CostLogger`
appends one JSONL record per chat-model call, including model, tags, latency,
and token usage when the provider supplies it. The default log is
`data/tickets_rag_costs.jsonl`; use `--cost-log` to choose another path.
The CLI also prints the runnable graph as Mermaid text. Add `--debug` to enable
LangChain's execution debug trace for that run; the setting is restored after
the request.

Ticket IDs in the CSV are not unique, so vector IDs also include the CSV row
number; no row is dropped. Missing titles are preserved as `(missing title)`.
Customer identifiers are excluded from embedded text. The persistent index is
cached under `data/chroma_tickets_rag/` and reused when the CSV contents and
embedding model match. Pass `--rebuild-index` to force a fresh index.

Install the requirements and set `ATLAS_LLM_API_KEY` in
`backend/playground/.env`. The Hugging Face embedding and cross-encoder models
are downloaded on first use. From the repository root, sync the backend
environment and pass the question as a quoted command-line argument:

```cmd
uv sync --project backend
cd backend\playground
uv run --project .. python tickets_rag.py "How many tickets mention VPN?" --debug
```

The CLI loads dotenv values from `backend/playground/.env` and then
`backend/.env` (existing process environment variables take precedence).
For LangSmith traces, configure `LANGSMITH_TRACING=true`,
`LANGSMITH_API_KEY`, and optionally `LANGSMITH_PROJECT` in either file or in
the process environment. These are separate from the `ATLAS_LLM_*` settings
used to call the model. At startup, the CLI prints whether tracing is enabled
and the selected project, without displaying the API key. The `--debug` output
is local LangChain logging; it does not confirm that a trace was uploaded.
The offline test uses LangChain's `collect_runs` tracer to inspect the complete
run tree without needing to send a request to LangSmith.

Options include `--csv ..\..\data\clean\tickets.csv`, `--candidate-k 20`,
`--top-k 5`, `--embedding-model sentence-transformers/all-MiniLM-L6-v2`, and
`--reranker-model cross-encoder/ms-marco-MiniLM-L-6-v2`. The cost log can be
redirected, for example, with `--cost-log ..\..\data\my_rag_calls.jsonl`.

Run the offline tests from `backend`:

```cmd
uv run pytest tests\playground\test_tickets_rag.py
```
