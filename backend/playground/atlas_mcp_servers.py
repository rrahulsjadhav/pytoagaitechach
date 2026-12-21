"""MCP servers for Atlas tickets (HTTP) and local files (stdio)."""

import argparse
import asyncio
import csv
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from mcp.server import MCPServer
from pydantic import BaseModel, Field

PLAYGROUND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = PLAYGROUND_DIR.parents[1]
DEFAULT_TICKETS_CSV = REPOSITORY_ROOT / "data" / "tickets.csv"
DEFAULT_FILES_ROOT = REPOSITORY_ROOT / "data"
CSV_FIELDS = (
    "id",
    "title",
    "priority",
    "category",
    "created_at",
    "closed_at",
    "customer_id",
    "tags",
)
MAX_FILE_BYTES = 1_000_000
LOGGER = logging.getLogger(__name__)
_CSV_LOCK = Lock()


def _ticket_rows(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"Ticket CSV was not found: {csv_path}")
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not set(CSV_FIELDS).issubset(reader.fieldnames):
            raise ValueError(
                f"Ticket CSV must contain these columns: {', '.join(CSV_FIELDS)}"
            )
        return [
            {
                key: (value or "").strip()
                for key, value in row.items()
                if key is not None
            }
            for row in reader
        ]


def _public_ticket(row: dict[str, str], row_number: int) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "priority": row["priority"],
        "category": row["category"],
        "created_at": row["created_at"],
        "closed_at": row["closed_at"],
        "status": "closed" if row["closed_at"] else "open",
        "tags": row["tags"],
        "csv_row": row_number,
    }


def get_ticket_status(csv_path: Path, ticket_id: str) -> dict[str, Any]:
    """Return all rows matching an ID because source IDs may be duplicated."""
    normalized_id = str(ticket_id).strip()
    if not normalized_id:
        raise ValueError("ticket_id must not be empty.")
    with _CSV_LOCK:
        rows = _ticket_rows(csv_path)
    matches = [
        _public_ticket(row, row_number)
        for row_number, row in enumerate(rows, start=2)
        if row["id"] == normalized_id
    ]
    return {"ticket_id": normalized_id, "matches": matches, "count": len(matches)}


def list_open_tickets(csv_path: Path, limit: int = 50) -> dict[str, Any]:
    if not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200.")
    with _CSV_LOCK:
        rows = _ticket_rows(csv_path)
    open_tickets = [
        _public_ticket(row, row_number)
        for row_number, row in enumerate(rows, start=2)
        if not row["closed_at"]
    ]
    return {
        "count": len(open_tickets),
        "returned": min(len(open_tickets), limit),
        "tickets": open_tickets[:limit],
    }


def create_ticket(
    csv_path: Path,
    *,
    title: str,
    priority: str,
    category: str,
    tags: str = "",
    customer_id: str = "",
) -> dict[str, Any]:
    title = title.strip()
    priority = priority.strip()
    category = category.strip()
    if not title:
        raise ValueError("title must not be empty.")
    if not priority:
        raise ValueError("priority must not be empty.")
    if not category:
        raise ValueError("category must not be empty.")
    with _CSV_LOCK:
        rows = _ticket_rows(csv_path)
        existing_ids = {row["id"] for row in rows}
        numeric_ids = [int(value) for value in existing_ids if value.isdecimal()]
        next_id = max(numeric_ids, default=1000) + 1
        while str(next_id) in existing_ids:
            next_id += 1
        created = {
            "id": str(next_id),
            "title": title,
            "priority": priority,
            "category": category,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "closed_at": "",
            "customer_id": customer_id.strip(),
            "tags": tags.strip(),
        }
        with csv_path.open("a", encoding="utf-8", newline="") as destination:
            writer = csv.DictWriter(destination, fieldnames=CSV_FIELDS)
            writer.writerow(created)
    return {
        **_public_ticket(created, len(rows) + 2),
        "customer_id": created["customer_id"],
    }


def create_tracker_server(csv_path: Path = DEFAULT_TICKETS_CSV) -> MCPServer:
    server = MCPServer(
        name="atlas-ticket-tracker",
        title="Atlas Ticket Tracker",
        instructions=(
            "Ticket CSV-backed tools for status lookup, ticket creation, and "
            "listing open tickets. The source CSV can contain repeated ticket IDs."
        ),
        version="1.0.0",
    )

    @server.tool(name="get_ticket_status")
    def mcp_get_ticket_status(ticket_id: str) -> dict[str, Any]:
        """Get status and details for a ticket ID; duplicate IDs return every match."""
        return get_ticket_status(csv_path, ticket_id)

    @server.tool(name="create_ticket")
    def mcp_create_ticket(
        title: str,
        priority: str,
        category: str,
        tags: str = "",
        customer_id: str = "",
    ) -> dict[str, Any]:
        """Create an open support ticket in the CSV and return its generated ID."""
        return create_ticket(
            csv_path,
            title=title,
            priority=priority,
            category=category,
            tags=tags,
            customer_id=customer_id,
        )

    @server.tool(name="list_open_tickets")
    def mcp_list_open_tickets(limit: int = 50) -> dict[str, Any]:
        """List open tickets; limit must be between 1 and 200."""
        return list_open_tickets(csv_path, limit)

    @server.prompt(
        name="atlas_ticket_assistant",
        title="Atlas ticket assistant",
        description=(
            "Reusable instructions for answering ticket questions, creating "
            "tickets, and listing open work."
        ),
    )
    def ticket_assistant(goal: str) -> list[dict[str, str]]:
        return [
            {
                "role": "user",
                "content": (
                    "Help the user with this ticket-management goal:\n"
                    f"{goal}\n\n"
                    "Choose the appropriate available MCP tool or tools. For "
                    "ticket status, use get_ticket_status and mention if there "
                    "are multiple CSV rows for the ID. For new issues, gather "
                    "missing title, priority, and category before calling "
                    "create_ticket; never claim it was created unless the tool "
                    "succeeds. For open tickets, use list_open_tickets and "
                    "summarize the returned records. Do not invent ticket data."
                ),
            }
        ]

    return server


def create_tracker_app(csv_path: Path = DEFAULT_TICKETS_CSV) -> FastAPI:
    server = create_tracker_server(csv_path)
    files_root = Path(os.getenv("ATLAS_FILES_ROOT", DEFAULT_FILES_ROOT))
    files_server = create_files_server(files_root)
    mcp_app = server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        async with server.session_manager.run():
            yield

    app = FastAPI(title="Atlas Ticket Tracker MCP", lifespan=lifespan)

    class ToolCallRequest(BaseModel):
        server: Literal["tracker", "files"]
        name: str
        arguments: dict[str, Any] = Field(default_factory=dict)

    class PromptRequest(BaseModel):
        name: str
        goal: str

    class ChatRequest(BaseModel):
        goal: str

    @app.get("/ui/inspect")
    async def inspect_mcp_servers() -> dict[str, Any]:
        inspected: dict[str, Any] = {}
        for name, mcp_server, transport in (
            ("tracker", server, "streamable-http"),
            ("files", files_server, "stdio"),
        ):
            inspected[name] = {
                "transport": transport,
                "tools": [
                    {
                        "name": tool.name,
                        "description": tool.description or "",
                        "inputSchema": tool.input_schema,
                    }
                    for tool in await mcp_server.list_tools()
                ],
                "prompts": [
                    {
                        "name": prompt.name,
                        "title": prompt.title or prompt.name,
                        "description": prompt.description or "",
                        "arguments": [
                            argument.model_dump(by_alias=True)
                            for argument in prompt.arguments or []
                        ],
                    }
                    for prompt in await mcp_server.list_prompts()
                ],
            }
        return inspected

    @app.post("/ui/prompt")
    async def load_mcp_prompt(request: PromptRequest) -> dict[str, Any]:
        try:
            result = await server.get_prompt(
                request.name,
                arguments={"goal": request.goal},
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not hasattr(result, "messages"):
            raise HTTPException(status_code=422, detail="Prompt needs more input.")
        return {
            "name": request.name,
            "messages": [
                {
                    "role": message.role,
                    "content": (
                        message.content.text
                        if getattr(message.content, "type", None) == "text"
                        else str(message.content)
                    ),
                }
                for message in result.messages
            ],
        }

    @app.post("/ui/tool-call")
    async def call_mcp_tool(request: ToolCallRequest) -> dict[str, Any]:
        target = server if request.server == "tracker" else files_server
        available = {tool.name for tool in await target.list_tools()}
        if request.name not in available:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown {request.server} MCP tool: {request.name}",
            )
        result = await target.call_tool(request.name, request.arguments)
        return {
            "isError": result.is_error,
            "content": [
                item.text
                for item in result.content
                if getattr(item, "type", None) == "text"
            ],
            "structuredContent": result.structured_content,
        }

    @app.post("/ui/chat")
    async def stream_agent_chat(request: ChatRequest) -> StreamingResponse:
        goal = request.goal.strip()
        if not goal:
            raise HTTPException(status_code=422, detail="Enter a goal.")
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def emit(event: dict[str, Any]) -> None:
            await queue.put(event)

        async def run_agent_request() -> None:
            try:
                load_dotenv(PLAYGROUND_DIR / ".env", override=False)
                load_dotenv(PLAYGROUND_DIR.parent / ".env", override=False)
                from atlas_mcp_agent import run_agent
                from llm_settings import LLMSettings

                settings = LLMSettings(_env_file=None)
                api_key = (
                    settings.llm_api_key.get_secret_value()
                    if settings.llm_api_key is not None
                    else ""
                )
                if not api_key:
                    raise RuntimeError(
                        "ATLAS_LLM_API_KEY is required in backend/playground/.env "
                        "or backend/.env."
                    )
                await run_agent(
                    goal=goal,
                    tracker_url=os.getenv(
                        "ATLAS_TRACKER_MCP_URL",
                        "http://127.0.0.1:8000/mcp",
                    ),
                    files_root=files_root,
                    model=settings.llm_model,
                    api_key=api_key,
                    base_url=settings.llm_base_url,
                    timeout=settings.llm_timeout_seconds,
                    max_retries=settings.llm_max_retries,
                    on_event=emit,
                )
                await emit({"type": "done"})
            except Exception as exc:
                LOGGER.exception("Atlas UI agent request failed.")
                await emit({"type": "error", "message": str(exc)})
            finally:
                await queue.put(None)

        async def event_stream():
            task = asyncio.create_task(run_agent_request())
            try:
                while True:
                    event = await queue.get()
                    if event is None:
                        break
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            finally:
                if not task.done():
                    task.cancel()

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    app.mount("/", app=mcp_app)
    return app


def _safe_file_path(root: Path, relative_path: str) -> Path:
    relative = Path(relative_path)
    if relative.is_absolute():
        raise ValueError("File paths must be relative to the configured files root.")
    resolved_root = root.resolve()
    resolved_path = (resolved_root / relative).resolve()
    try:
        resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(
            "File path must remain inside the configured files root."
        ) from exc
    if resolved_path == resolved_root:
        raise ValueError("A file path is required.")
    return resolved_path


def create_files_server(root: Path = DEFAULT_FILES_ROOT) -> MCPServer:
    resolved_root = root.resolve()
    resolved_root.mkdir(parents=True, exist_ok=True)
    server = MCPServer(
        name="atlas-local-files",
        title="Atlas Local Files",
        instructions=(
            "Read and write text files using paths relative to the configured "
            "files root. Paths outside that root are rejected."
        ),
        version="1.0.0",
    )

    @server.tool(name="list_files")
    def mcp_list_files(path: str = ".") -> list[str]:
        """List files under a relative directory inside the configured files root."""
        directory = (
            resolved_root if path == "." else _safe_file_path(resolved_root, path)
        )
        if not directory.is_dir():
            raise ValueError(f"Directory does not exist: {path}")
        return sorted(
            str(child.relative_to(resolved_root))
            for child in directory.iterdir()
            if child.is_file()
        )

    @server.tool(name="read_file")
    def mcp_read_file(path: str) -> str:
        """Read a UTF-8 text file inside the configured files root (1 MB max)."""
        target = _safe_file_path(resolved_root, path)
        if not target.is_file():
            raise FileNotFoundError(f"File does not exist: {path}")
        if target.stat().st_size > MAX_FILE_BYTES:
            raise ValueError("File exceeds the 1 MB read limit.")
        return target.read_text(encoding="utf-8")

    @server.tool(name="write_file")
    def mcp_write_file(path: str, content: str) -> dict[str, str | int]:
        """Write a UTF-8 text file inside the configured files root (1 MB max)."""
        target = _safe_file_path(resolved_root, path)
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError("Content exceeds the 1 MB write limit.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(encoded)
        return {
            "path": str(target.relative_to(resolved_root)),
            "bytes_written": len(encoded),
        }

    return server


def run_files_stdio(root: Path = DEFAULT_FILES_ROOT) -> None:
    create_files_server(root).run(transport="stdio")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--files-stdio",
        action="store_true",
        help="Run the local-files server over stdio (used by the agent client).",
    )
    parser.add_argument(
        "--files-root",
        type=Path,
        default=Path(os.getenv("ATLAS_FILES_ROOT", DEFAULT_FILES_ROOT)),
    )
    args = parser.parse_args(argv)
    if not args.files_stdio:
        parser.error("Use --files-stdio to run the local-files MCP server.")
    run_files_stdio(args.files_root)


tracker_app = create_tracker_app(
    Path(os.getenv("ATLAS_TICKETS_CSV", DEFAULT_TICKETS_CSV))
)


if __name__ == "__main__":
    main()
