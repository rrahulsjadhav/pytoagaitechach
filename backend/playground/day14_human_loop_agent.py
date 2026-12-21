"""LangGraph ticket assistant with SQLite checkpoints and human review."""

import argparse
import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Annotated, Any, TypedDict

from day14_handbuilt_agent import (
    REPOSITORY_ROOT,
    TICKETS,
    append_run_log,
)
from day14_handbuilt_agent import (
    calculator as calculate,
)
from day14_handbuilt_agent import (
    lookup_tickets as ticket_lookup,
)
from day14_handbuilt_agent import (
    search_kb as knowledge_search,
)
from dotenv import load_dotenv
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool, tool
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import InjectedState, ToolNode
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field, ValidationError

LOGGER = logging.getLogger(__name__)
DEFAULT_THREAD_DB = REPOSITORY_ROOT / "data" / "day14_human_loop_checkpoints.sqlite"
DEFAULT_LOG_PATH = REPOSITORY_ROOT / "data" / "day14_human_loop_runs.jsonl"
DEFAULT_GRAPH_HTML = REPOSITORY_ROOT / "data" / "day14_human_loop_graph.html"
SYSTEM_PROMPT = (
    "You are Atlas, an IT help-desk assistant. Use only ticket details supplied "
    "by the ticket lookup tool or the human. Use search_kb for support guidance "
    "and calculator for arithmetic. Never guess ticket details. If the ticket "
    "is not available, wait for the human-provided record. Give a concise answer "
    "and cite knowledge-base article IDs."
)


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    ticket_id: str
    ticket_data: dict[str, Any]
    ticket_found: bool
    approval_mode: str
    approval_outcome: str
    human_feedback: Any
    answer: str
    model_calls: int


class HumanTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(pattern=r"^T-\d{3,6}$")
    title: str = Field(min_length=1, max_length=300)
    status: str = Field(min_length=1, max_length=80)
    priority: str = Field(min_length=1, max_length=30)
    opened_min_ago: int = Field(ge=0, le=10_000_000)
    sla_h: int = Field(ge=1, le=10_000)


@tool
def calculator(expression: str) -> str:
    """Evaluate a basic arithmetic expression."""
    return calculate(expression)


@tool
def search_kb(query: str) -> str:
    """Search the help-desk knowledge base for how-to or policy guidance."""
    return knowledge_search(query)


@tool
def lookup_tickets(
    ticket_id: str,
    state: Annotated[AgentState, InjectedState],
) -> str:
    """Look up a ticket by ID, including any record supplied by a human."""
    human_record = state.get("ticket_data", {})
    if human_record.get("ticket_id") == ticket_id:
        return f"{ticket_id}: " + json.dumps(human_record, sort_keys=True)
    return ticket_lookup(ticket_id)


AGENT_TOOLS: list[BaseTool] = [search_kb, lookup_tickets, calculator]


def _parse_feedback(feedback: str) -> Any:
    try:
        return json.loads(feedback)
    except json.JSONDecodeError:
        # Windows PowerShell may remove embedded JSON quotes when passing a
        # single-quoted value through a native executable such as `uv`.
        if feedback.lstrip().startswith("{") and feedback.rstrip().endswith("}"):
            fields: dict[str, Any] = {}
            raw_fields = feedback.strip()[1:-1]
            items = re.split(
                r",\s*(?=(?:ticket_id|title|status|priority|opened_min_ago|sla_h)\s*:)",
                raw_fields,
            )
            for item in items:
                key, separator, value = item.partition(":")
                if not separator:
                    return feedback
                fields[key.strip().strip("'\"")] = value.strip().strip("'\"")
            if set(fields) == {
                "ticket_id",
                "title",
                "status",
                "priority",
                "opened_min_ago",
                "sla_h",
            }:
                try:
                    fields["opened_min_ago"] = int(fields["opened_min_ago"])
                    fields["sla_h"] = int(fields["sla_h"])
                except ValueError:
                    return feedback
                return fields
        return feedback


def _pending_interrupts(snapshot: Any) -> list[Any]:
    return [item.value for task in snapshot.tasks for item in task.interrupts]


def _requested_ticket_id(state: AgentState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, ToolMessage):
            match = re.search(
                r"No ticket found with ID (T-\d{3,6})", str(message.content)
            )
            if match:
                return match.group(1)
    return state.get("ticket_id", "unknown")


def build_graph(model: Any, checkpointer: Any = None):
    """Build the ticket lookup, tool loop, and resumable human approval graph."""
    bound_model = model.bind_tools(AGENT_TOOLS)

    def lookup_record(state: AgentState) -> dict[str, Any]:
        ticket_id = state["ticket_id"]
        record = TICKETS.get(ticket_id)
        if record is None:
            return {
                "ticket_found": False,
                "approval_mode": "ticket_input",
                "messages": [
                    HumanMessage(
                        content=(
                            f"Requested ticket {ticket_id} was not found in the "
                            "local ticket records. Ask the human for its details."
                        )
                    )
                ],
            }
        return {
            "ticket_found": True,
            "ticket_data": {"ticket_id": ticket_id, **record},
            "messages": [
                HumanMessage(
                    content=(
                        "Verified ticket record: "
                        + json.dumps({"ticket_id": ticket_id, **record}, sort_keys=True)
                    )
                )
            ],
        }

    def call_model(state: AgentState) -> dict[str, Any]:
        messages = list(state["messages"])
        ticket_data = state.get("ticket_data")
        if ticket_data:
            record_message = HumanMessage(
                content=(
                    "Verified ticket details: "
                    + json.dumps(ticket_data, sort_keys=True)
                )
            )
            if not any(
                message.content == record_message.content for message in messages
            ):
                messages.append(record_message)
        response: AIMessage = bound_model.invoke(messages)
        update: dict[str, Any] = {
            "messages": [response],
            "model_calls": state.get("model_calls", 0) + 1,
        }
        if not response.tool_calls:
            update["answer"] = str(response.content)
            update["approval_mode"] = "review"
        return update

    def route_after_lookup(state: AgentState) -> str:
        return "agent" if state.get("ticket_found") else "approve"

    def route_after_agent(state: AgentState) -> str:
        last_message = state["messages"][-1]
        if isinstance(last_message, AIMessage) and last_message.tool_calls:
            return "tools"
        return "approve"

    def route_after_tools(state: AgentState) -> str:
        last_message = state["messages"][-1]
        if isinstance(last_message, ToolMessage) and "No ticket found with ID" in str(
            last_message.content
        ):
            return "approve"
        return "agent"

    def approve(state: AgentState) -> dict[str, Any]:
        mode = state.get("approval_mode", "review")
        if mode == "ticket_input":
            ticket_id = _requested_ticket_id(state)
            feedback = interrupt(
                {
                    "kind": "ticket_details",
                    "node": "approve",
                    "ticket_id": ticket_id,
                    "prompt": (
                        f"Ticket {ticket_id} was not found. Provide its details "
                        "as JSON to continue."
                    ),
                    "required_fields": [
                        "ticket_id",
                        "title",
                        "status",
                        "priority",
                        "opened_min_ago",
                        "sla_h",
                    ],
                    "example": {
                        "ticket_id": ticket_id,
                        "title": "VPN drops every hour",
                        "status": "open",
                        "priority": "P2",
                        "opened_min_ago": 200,
                        "sla_h": 8,
                    },
                }
            )
            if isinstance(feedback, str):
                feedback = _parse_feedback(feedback)
            if not isinstance(feedback, dict):
                raise ValueError(
                    "Human ticket feedback must be a JSON object containing "
                    "ticket_id, title, status, priority, opened_min_ago, and "
                    "sla_h. In PowerShell, embedded JSON quotes may be removed; "
                    "pass the complete ticket object in the documented field "
                    "order."
                )
            try:
                human_ticket = HumanTicket.model_validate(feedback)
            except ValidationError as exc:
                raise ValueError(
                    "Human ticket feedback must include valid ticket_id, title, "
                    "status, priority, opened_min_ago, and sla_h fields."
                ) from exc
            if human_ticket.ticket_id != ticket_id:
                raise ValueError(
                    f"Human ticket ID {human_ticket.ticket_id} does not match "
                    f"the requested ticket {ticket_id}."
                )
            ticket_data = human_ticket.model_dump()
            return {
                "ticket_data": ticket_data,
                "ticket_found": True,
                "approval_mode": "review",
                "approval_outcome": "ticket_supplied",
                "human_feedback": feedback,
                "messages": [
                    HumanMessage(
                        content=(
                            "The human supplied this ticket record: "
                            + json.dumps(ticket_data, sort_keys=True)
                        )
                    )
                ],
            }

        feedback = interrupt(
            {
                "kind": "answer_approval",
                "node": "approve",
                "ticket_id": state.get("ticket_id"),
                "prompt": (
                    "Review the proposed answer. Resume with 'approve', 'reject', "
                    "or feedback describing what should change."
                ),
                "draft_answer": state.get("answer", ""),
            }
        )
        if isinstance(feedback, dict):
            action = str(feedback.get("action", "")).strip().lower()
            review_text = str(feedback.get("feedback", "")).strip()
        else:
            action = str(feedback).strip().lower()
            review_text = str(feedback).strip()

        if action in {"approve", "approved", "yes"}:
            LOGGER.info("Human reviewer approved the proposed answer.")
            return {
                "approval_outcome": "approved",
                "human_feedback": feedback,
            }
        if action in {"reject", "rejected", "no"}:
            LOGGER.info("Human reviewer rejected the proposed answer.")
            return {
                "approval_outcome": "rejected",
                "human_feedback": feedback,
                "answer": "A human reviewer rejected the proposed answer.",
            }
        if not review_text:
            raise ValueError(
                "Review feedback must be 'approve', 'reject', or a correction."
            )
        LOGGER.info("Human reviewer requested an answer revision.")
        return {
            "approval_outcome": "revise",
            "human_feedback": feedback,
            "messages": [
                HumanMessage(
                    content=(
                        "Human feedback on your draft; revise the answer accordingly: "
                        + review_text
                    )
                )
            ],
        }

    def route_after_approval(state: AgentState) -> str:
        outcome = state.get("approval_outcome")
        if outcome == "ticket_supplied" or outcome == "revise":
            return "agent"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("lookup_record", lookup_record)
    graph.add_node("agent", call_model)
    graph.add_node("tools", ToolNode(AGENT_TOOLS))
    graph.add_node("approve", approve)
    graph.add_edge(START, "lookup_record")
    graph.add_conditional_edges(
        "lookup_record",
        route_after_lookup,
        {"agent": "agent", "approve": "approve"},
    )
    graph.add_conditional_edges(
        "agent",
        route_after_agent,
        {"tools": "tools", "approve": "approve"},
    )
    graph.add_conditional_edges(
        "tools",
        route_after_tools,
        {"agent": "agent", "approve": "approve"},
    )
    graph.add_conditional_edges(
        "approve",
        route_after_approval,
        {"agent": "agent", END: END},
    )
    return graph.compile(checkpointer=checkpointer)


def write_graph_html(graph: Any, output_path: Path) -> Path:
    """Write an HTML page that renders a compiled graph's Mermaid definition."""
    mermaid_source = graph.get_graph().draw_mermaid()
    safe_source = (
        json.dumps(mermaid_source)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Day 14 Human-in-the-Loop Agent Graph</title>
  <script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem; }}
    main {{ max-width: 1200px; margin: auto; }}
    .mermaid {{ overflow-x: auto; }}
    .mermaid svg {{ max-width: 100%; height: auto; }}
  </style>
</head>
<body>
  <main>
    <h1>Ticket Assistant — LangGraph</h1>
    <p>Model/tool flow with resumable human approval and ticket-input interrupts.</p>
    <div id="graph" class="mermaid"></div>
    <noscript>Enable JavaScript to render the Mermaid graph.</noscript>
  </main>
  <script>
    mermaid.initialize({{ startOnLoad: false, securityLevel: "strict", theme: "default" }});
    const graphDefinition = {safe_source};
    const graphElement = document.getElementById("graph");
    graphElement.textContent = graphDefinition;
    mermaid.run({{ nodes: [graphElement] }});
  </script>
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path


async def run_thread(
    model: Any,
    *,
    thread_id: str,
    ticket_id: str,
    question: str,
    database_path: Path = DEFAULT_THREAD_DB,
    feedback: str | None = None,
) -> dict[str, Any]:
    """Start or resume one persistent thread using an async SQLite saver."""
    if not thread_id.strip():
        raise ValueError("thread_id must not be empty.")
    database_path.parent.mkdir(parents=True, exist_ok=True)
    config = {"configurable": {"thread_id": thread_id}}

    async with AsyncSqliteSaver.from_conn_string(str(database_path)) as saver:
        graph = build_graph(model, checkpointer=saver)
        snapshot = await graph.aget_state(config)
        pending = _pending_interrupts(snapshot)

        if feedback is not None:
            if not pending:
                raise ValueError(
                    "This thread has no pending human input to resume. "
                    "Use a new --thread-id to start another run."
                )
            result = await graph.ainvoke(
                Command(resume=_parse_feedback(feedback)),
                config=config,
            )
        elif pending:
            return {
                "status": "paused",
                "thread_id": thread_id,
                "interrupts": pending,
                "reason": "This thread is waiting for human feedback.",
            }
        elif snapshot.values:
            raise ValueError(
                "This thread already has a checkpoint and is not waiting for "
                "human feedback. Use a new --thread-id to start another run."
            )
        else:
            result = await graph.ainvoke(
                {
                    "messages": [
                        SystemMessage(content=SYSTEM_PROMPT),
                        HumanMessage(content=question),
                    ],
                    "ticket_id": ticket_id,
                    "ticket_found": False,
                    "model_calls": 0,
                },
                config=config,
            )

        interrupts = [item.value for item in result.get("__interrupt__", ())]
        if interrupts:
            return {
                "status": "paused",
                "thread_id": thread_id,
                "interrupts": interrupts,
                "reason": "Graph paused for human input.",
                "model_calls": result.get("model_calls", 0),
            }

        approved = result.get("approval_outcome") == "approved"
        rejected = result.get("approval_outcome") == "rejected"
        return {
            "status": "rejected"
            if rejected
            else ("approved" if approved else "completed"),
            "thread_id": thread_id,
            "answer": result.get("answer", ""),
            "reason": result.get("approval_outcome", "completed"),
            "model_calls": result.get("model_calls", 0),
        }


class GraphOnlyModel:
    """Placeholder model used to render the graph without an API key."""

    def bind_tools(self, tools: list[BaseTool]) -> "GraphOnlyModel":
        LOGGER.debug("Rendering graph with %d tools.", len(tools))
        return self

    def invoke(self, messages: list[AnyMessage]) -> AIMessage:
        LOGGER.error(
            "Graph-only model was asked to generate an answer with %d messages.",
            len(messages),
        )
        raise RuntimeError("GraphOnlyModel is only for rendering the graph.")


async def _run_cli(args: argparse.Namespace) -> dict[str, Any]:
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)
    from langchain_openai import ChatOpenAI
    from llm_settings import LLMSettings

    settings = LLMSettings(_env_file=None)
    settings.create_client()
    model = ChatOpenAI(
        model=args.model or settings.llm_model,
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        temperature=0,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
    question = args.question or (
        f"Look into ticket {args.ticket_id} and give the user an appropriate "
        "answer with the recommended next step."
    )
    result = await run_thread(
        model,
        thread_id=args.thread_id,
        ticket_id=args.ticket_id,
        question=question,
        database_path=args.database,
        feedback=args.feedback,
    )
    append_run_log(
        args.log_file,
        {
            "thread_id": args.thread_id,
            "ticket_id": args.ticket_id,
            "status": result["status"],
            "reason": result["reason"],
            "model_calls": result.get("model_calls", 0),
        },
    )
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--thread-id", required=True)
    parser.add_argument("--ticket-id", default="T-1042")
    parser.add_argument("--question")
    parser.add_argument(
        "--feedback",
        help=(
            "Human response to a pending interrupt: ticket JSON, 'approve', "
            "'reject', or revision text."
        ),
    )
    parser.add_argument("--model")
    parser.add_argument("--database", type=Path, default=DEFAULT_THREAD_DB)
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_PATH)
    parser.add_argument(
        "--show-graph",
        action="store_true",
        help="Generate a browser-viewable graph without needing an API key.",
    )
    parser.add_argument(
        "--graph-output",
        type=Path,
        default=DEFAULT_GRAPH_HTML,
        help="HTML path used with --show-graph.",
    )
    args = parser.parse_args(argv)

    if args.show_graph:
        graph = build_graph(GraphOnlyModel())
        output_path = write_graph_html(graph, args.graph_output)
        print(f"Graph visualization written to: {output_path.resolve()}")
        print(
            "Open this HTML file in a browser. Internet access is needed for Mermaid."
        )
        return

    result = asyncio.run(_run_cli(args))
    print(f"status={result['status']}")
    print(f"thread_id={result['thread_id']}")
    if result["status"] == "paused":
        for prompt in result["interrupts"]:
            print(json.dumps(prompt, indent=2, ensure_ascii=False))
        print(
            "\nResume this checkpoint with the same --thread-id and supply "
            "human feedback using --feedback."
        )
    else:
        print(f"approval={result['reason']}")
        print(f"\nAnswer:\n{result['answer']}")
    print(f"\nCheckpoint database: {args.database}")
    print(f"Run log: {args.log_file}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    main()
