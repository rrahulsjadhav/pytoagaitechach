# Documents API playground

This standalone FastAPI example stores documents in an in-memory dictionary.
It supports listing (with a `limit` from 1 to 100), getting by ID, and creating
documents. Titles are unique; creating a duplicate returns `409 Conflict`.

Run from this directory:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s . -p "test_*.py"
```

Start the API with `python -m uvicorn documents_api:app --reload`, then open
`http://127.0.0.1:8000/docs` for Swagger UI or
`http://127.0.0.1:8000/redoc` for ReDoc.

## Use the MCP server

The same process also exposes the MCP Streamable HTTP endpoint at
`http://localhost:8000/mcp`. Its `list_documents`, `get_document`, and
`create_document` tools share the REST API's in-memory store.

To connect it in VS Code Copilot:

1. Open this `playground` folder as the VS Code workspace.
2. Start the server using the command above.
3. Use **Chat: Open Customizations** > **MCP Servers** > **Add Server**, choose
   **HTTP**, and enter `http://localhost:8000/mcp`; or use the workspace
   `.mcp.json` example in this folder.
4. Approve/start the server, then ask Copilot to list, retrieve, or create a
   document using the `playground-documents` tools.

For example: “Use the playground-documents MCP server to create a document titled
`Guide` with content `Getting started`, then list the documents.”

MCP tool calls follow the same rules as the REST API: IDs must exist, list
limits must be between 1 and 100, and duplicate titles are rejected. The
in-memory data is cleared when the API process restarts.

## Estimate ticket token budgets

Install the requirements if you have not already, then run:

```powershell
python token_budget.py
```

By default this reads `..\pytoagaitechach\data\tickets.csv`, encodes text with
the `o200k_base` tokenizer used by the GPT-4o family, and keeps 500 tokens
available for the reply from an 8,000-token budget. For CSVs with a `text`
column it tokenizes that column; otherwise it tokenizes each full row encoded
as JSON. Override the defaults with `--csv`, `--budget`, and `--reserve`.
Token counting runs locally and does not send ticket text to an LLM.

## Summarize with cost logging and caching

With `ATLAS_LLM_API_KEY` set in `.env`, run:

```powershell
python cost_control_demo.py
```

The standalone `TicketSummaryCostDemo` sends ten fictional example tickets to
the configured OpenAI-compatible model, logs actual token usage and cost as
JSON Lines in `data/calls.jsonl`, and uses pandas to print per-call and total
cost. It runs the same prompts twice in one process: the first pass makes ten
paid calls, and the second uses the in-memory cache and adds no cost-log rows.
`Budget(cap_usd=0.0001)` is also checked with a 400-token output reservation;
it must refuse before sending that request.

The cache is in-memory and only caches deterministic (`temperature=0`) calls.
Running the script again starts a fresh cache. Costs use the illustrative
`gpt-4o-mini` rates from the Day 5 lesson; review the provider's current pricing
before relying on cost estimates. The default spending cap for the ten-call
demo is $0.05.

## Configure LLM access

The sample settings support OpenAI and OpenAI-compatible endpoints. Copy
`.env.example` to `.env`, then set `ATLAS_LLM_API_KEY` to your provider key.
Keep `.env` private and never commit the key. `ATLAS_LLM_MODEL` defaults to
`gpt-4o-mini`; `ATLAS_LLM_BASE_URL`, `ATLAS_LLM_TIMEOUT_SECONDS`, and
`ATLAS_LLM_MAX_RETRIES` are also configurable. The token-budget exercise only
needs the tokenizer and does not make an LLM request.
