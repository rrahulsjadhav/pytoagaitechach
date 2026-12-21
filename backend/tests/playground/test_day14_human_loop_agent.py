import asyncio
from pathlib import Path
from typing import Any

from day14_human_loop_agent import (
    AGENT_TOOLS,
    GraphOnlyModel,
    _parse_feedback,
    build_graph,
    run_thread,
    write_graph_html,
)
from langchain_core.messages import AIMessage, ToolMessage


class FakeModel:
    def __init__(self, ticket_id: str = "T-9999") -> None:
        self.calls = 0
        self.ticket_id = ticket_id

    def bind_tools(self, tools: list[Any]) -> "FakeModel":
        assert {candidate.name for candidate in tools} == {
            "calculator",
            "lookup_tickets",
            "search_kb",
        }
        return self

    def invoke(self, messages: list[Any]) -> AIMessage:
        self.calls += 1
        if self.calls == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "lookup_tickets",
                        "args": {"ticket_id": self.ticket_id},
                        "id": "ticket-call",
                        "type": "tool_call",
                    },
                    {
                        "name": "search_kb",
                        "args": {"query": "VPN drops every 10 minutes"},
                        "id": "kb-call",
                        "type": "tool_call",
                    },
                    {
                        "name": "calculator",
                        "args": {"expression": "8*60-200"},
                        "id": "calc-call",
                        "type": "tool_call",
                    },
                ],
            )
        assert any(
            "Verified ticket details" in str(message.content) for message in messages
        )
        ticket_observation = next(
            message
            for message in messages
            if isinstance(message, ToolMessage) and message.name == "lookup_tickets"
        )
        assert self.ticket_id in str(ticket_observation.content)
        assert "No ticket found" not in str(ticket_observation.content)
        return AIMessage(
            content=(
                "Allow UDP 500 and 4500 [vpn-ike-rekey]. 280 minutes remain in the SLA."
            )
        )


def test_parse_feedback_handles_quotes_stripped_by_powershell() -> None:
    feedback = (
        "{ticket_id:T-9999,title:VPN drops every hour,status:open,priority:P2,"
        "opened_min_ago:200,sla_h:8}"
    )

    assert _parse_feedback(feedback) == {
        "ticket_id": "T-9999",
        "title": "VPN drops every hour",
        "status": "open",
        "priority": "P2",
        "opened_min_ago": 200,
        "sla_h": 8,
    }


def test_unknown_ticket_pauses_and_resumes_across_saver_connections(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        database = tmp_path / "checkpoints.sqlite"
        thread_id = "random-ticket-thread"
        model = FakeModel()

        first = await run_thread(
            model,
            thread_id=thread_id,
            ticket_id="T-9999",
            question="Please investigate ticket T-9999.",
            database_path=database,
        )
        assert first["status"] == "paused"
        assert first["interrupts"][0]["kind"] == "ticket_details"
        assert first["interrupts"][0]["node"] == "approve"

        resumed = await run_thread(
            model,
            thread_id=thread_id,
            ticket_id="T-9999",
            question="This is ignored during resume.",
            database_path=database,
            feedback=(
                "{ticket_id:T-9999,title:VPN drops every hour,status:open,"
                "priority:P2,opened_min_ago:200,sla_h:8}"
            ),
        )
        assert resumed["status"] == "paused"
        assert resumed["interrupts"][0]["kind"] == "answer_approval"
        assert "280 minutes remain" in resumed["interrupts"][0]["draft_answer"]
        assert model.calls == 2

        approved = await run_thread(
            model,
            thread_id=thread_id,
            ticket_id="T-9999",
            question="This is ignored during resume.",
            database_path=database,
            feedback="approve",
        )
        assert approved["status"] == "approved"
        assert "280 minutes remain" in approved["answer"]

    asyncio.run(scenario())


def test_known_ticket_still_pauses_for_human_approval(tmp_path: Path) -> None:
    async def scenario() -> None:
        result = await run_thread(
            FakeModel("T-1042"),
            thread_id="known-ticket-thread",
            ticket_id="T-1042",
            question="Check the VPN ticket and calculate remaining SLA.",
            database_path=tmp_path / "known.sqlite",
        )
        assert result["status"] == "paused"
        assert result["interrupts"][0]["kind"] == "answer_approval"

    asyncio.run(scenario())


def test_mermaid_graph_contains_human_approval_and_tool_nodes() -> None:
    assert {candidate.name for candidate in AGENT_TOOLS} == {
        "calculator",
        "lookup_tickets",
        "search_kb",
    }
    mermaid = build_graph(GraphOnlyModel()).get_graph().draw_mermaid()

    assert "lookup_record" in mermaid
    assert "agent" in mermaid
    assert "tools" in mermaid
    assert "approve" in mermaid


def test_graph_html_contains_mermaid_source_and_renderer(tmp_path: Path) -> None:
    graph = build_graph(GraphOnlyModel())
    output_path = write_graph_html(graph, tmp_path / "view" / "agent-graph.html")
    html = output_path.read_text(encoding="utf-8")

    assert output_path.is_file()
    assert "mermaid@11" in html
    assert "mermaid.run" in html
    assert "lookup_record" in html
    assert "approve" in html
