import asyncio
import csv
from pathlib import Path
from types import SimpleNamespace

import pytest
from atlas_mcp_agent import _chat_turn, _format_tool_result, _function_tool_schema
from atlas_mcp_servers import (
    CSV_FIELDS,
    _safe_file_path,
    create_files_server,
    create_ticket,
    create_tracker_app,
    create_tracker_server,
    get_ticket_status,
    list_open_tickets,
)
from fastapi.testclient import TestClient


def _write_tickets_csv(path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(
            [
                {
                    "id": "T-1",
                    "title": "Open issue",
                    "priority": "high",
                    "category": "hardware",
                    "created_at": "2026-01-01",
                    "closed_at": "",
                    "customer_id": "",
                    "tags": "wifi",
                },
                {
                    "id": "T-2",
                    "title": "Closed issue",
                    "priority": "low",
                    "category": "software",
                    "created_at": "2026-01-02",
                    "closed_at": "2026-01-03",
                    "customer_id": "",
                    "tags": "",
                },
                {
                    "id": "T-1",
                    "title": "Duplicate ID row",
                    "priority": "medium",
                    "category": "network",
                    "created_at": "2026-01-04",
                    "closed_at": "",
                    "customer_id": "",
                    "tags": "vpn",
                },
            ]
        )


def test_tracker_returns_status_open_tickets_and_creates_ticket(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "tickets.csv"
    _write_tickets_csv(csv_path)

    status_result = get_ticket_status(csv_path, "T-1")
    open_result = list_open_tickets(csv_path, limit=1)
    created = create_ticket(
        csv_path,
        title="VPN keeps disconnecting",
        priority="high",
        category="hardware",
        tags="vpn; wifi",
    )

    assert status_result["count"] == 2
    assert {row["status"] for row in status_result["matches"]} == {"open"}
    assert open_result["count"] == 2
    assert open_result["returned"] == 1
    assert created["status"] == "open"
    assert created["id"] == "1001"
    assert get_ticket_status(csv_path, "1001")["count"] == 1


def test_tracker_tools_and_reusable_prompt_are_registered(tmp_path: Path) -> None:
    server = create_tracker_server(tmp_path / "tickets.csv")

    async def inspect_server() -> None:
        tools = await server.list_tools()
        prompts = await server.list_prompts()
        prompt = await server.get_prompt(
            "atlas_ticket_assistant",
            {"goal": "List all open tickets"},
        )
        assert {candidate.name for candidate in tools} == {
            "get_ticket_status",
            "create_ticket",
            "list_open_tickets",
        }
        assert [candidate.name for candidate in prompts] == ["atlas_ticket_assistant"]
        assert "List all open tickets" in prompt.messages[0].content.text

    asyncio.run(inspect_server())


def test_ui_bridge_inspects_mcp_and_invokes_registered_tools(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "tickets.csv"
    _write_tickets_csv(csv_path)
    app = create_tracker_app(csv_path)

    with TestClient(app) as client:
        inspect_response = client.get("/ui/inspect")
        status_response = client.post(
            "/ui/tool-call",
            json={
                "server": "tracker",
                "name": "get_ticket_status",
                "arguments": {"ticket_id": "T-1"},
            },
        )
        files_response = client.post(
            "/ui/tool-call",
            json={
                "server": "files",
                "name": "list_files",
                "arguments": {"path": "."},
            },
        )
        prompt_response = client.post(
            "/ui/prompt",
            json={
                "name": "atlas_ticket_assistant",
                "goal": "Check ticket T-1",
            },
        )

    inspector = inspect_response.json()
    assert inspect_response.status_code == 200
    assert {tool["name"] for tool in inspector["tracker"]["tools"]} == {
        "get_ticket_status",
        "create_ticket",
        "list_open_tickets",
    }
    assert {tool["name"] for tool in inspector["files"]["tools"]} == {
        "list_files",
        "read_file",
        "write_file",
    }
    assert status_response.status_code == 200
    assert status_response.json()["structuredContent"]["count"] == 2
    assert files_response.status_code == 200
    assert not files_response.json()["isError"]
    assert prompt_response.status_code == 200
    assert "Check ticket T-1" in prompt_response.json()["messages"][0]["content"]


def test_files_server_is_rooted_and_rejects_traversal(tmp_path: Path) -> None:
    root = tmp_path / "files"
    root.mkdir()
    server = create_files_server(root)

    assert server is not None
    assert _safe_file_path(root, "notes/ticket.txt") == root / "notes" / "ticket.txt"
    with pytest.raises(ValueError, match="inside"):
        _safe_file_path(root, "..\\outside.txt")
    with pytest.raises(ValueError, match="relative"):
        _safe_file_path(root, str(tmp_path / "absolute.txt"))


def test_agent_converts_discovered_mcp_tool_schema() -> None:
    class DiscoveredTool:
        def __init__(self) -> None:
            self.name = "get_ticket_status"
            self.description = "Get ticket status."
            self.input_schema = {
                "type": "object",
                "properties": {"ticket_id": {"type": "string"}},
                "required": ["ticket_id"],
            }

    discovered_tool = DiscoveredTool()
    schema = _function_tool_schema("tracker", discovered_tool)

    assert schema["type"] == "function"
    assert schema["function"]["name"] == "get_ticket_status"
    assert "tracker" in schema["function"]["description"]
    assert schema["function"]["parameters"] == discovered_tool.input_schema


def test_agent_formats_mcp_tool_errors() -> None:
    class TextBlock:
        type = "text"
        text = "Ticket not found"

    class ToolResult:
        def __init__(self) -> None:
            self.content = [TextBlock()]
            self.structured_content = None
            self.is_error = True

    assert _format_tool_result(ToolResult()) == (
        "MCP tool returned an error: Ticket not found"
    )


def test_agent_streams_text_and_collects_tool_call_deltas(capsys) -> None:
    class Completions:
        async def create(self, **kwargs):
            assert kwargs["stream"] is True

            async def chunks():
                yield SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            delta=SimpleNamespace(content="Checking", tool_calls=[])
                        )
                    ]
                )
                yield SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            delta=SimpleNamespace(
                                content=None,
                                tool_calls=[
                                    SimpleNamespace(
                                        index=0,
                                        id="call-1",
                                        function=SimpleNamespace(
                                            name="get_ticket_status",
                                            arguments='{"ticket_id":',
                                        ),
                                    )
                                ],
                            )
                        )
                    ]
                )
                yield SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            delta=SimpleNamespace(
                                content=None,
                                tool_calls=[
                                    SimpleNamespace(
                                        index=0,
                                        id=None,
                                        function=SimpleNamespace(
                                            name=None,
                                            arguments='"1205"}',
                                        ),
                                    )
                                ],
                            )
                        )
                    ]
                )

            return chunks()

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=Completions()),
    )
    message, has_tool_calls = asyncio.run(
        _chat_turn(client, model="test-model", messages=[], tools=[])
    )

    assert capsys.readouterr().out == "Checking\n"
    assert has_tool_calls
    assert message["content"] == "Checking"
    assert message["tool_calls"][0]["id"] == "call-1"
    assert message["tool_calls"][0]["function"] == {
        "name": "get_ticket_status",
        "arguments": '{"ticket_id":"1205"}',
    }
