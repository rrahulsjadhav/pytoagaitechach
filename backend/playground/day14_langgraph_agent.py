"""Answer the Day 14 help-desk goal with an explicit LangGraph agent graph."""

import argparse
import logging
from pathlib import Path
from typing import Annotated, Any, TypedDict

from day14_handbuilt_agent import (
    DEFAULT_GOAL,
    DEFAULT_LOG_PATH,
    MODEL_CALL_BUDGET,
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
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

LOGGER = logging.getLogger(__name__)
LANGGRAPH_LOG_PATH = DEFAULT_LOG_PATH.with_name("day14_langgraph_agent_runs.jsonl")


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int
    max_model_calls: int
    stop_reason: str
    reason: str
    answer: str


@tool
def calculator(expression: str) -> str:
    """Evaluate a basic arithmetic expression."""
    return calculate(expression)


@tool
def search_kb(query: str) -> str:
    """Search the local help-desk knowledge base for how-to or policy guidance."""
    return knowledge_search(query)


@tool
def lookup_tickets(ticket_id: str) -> str:
    """Look up a support ticket by its ID."""
    return ticket_lookup(ticket_id)


AGENT_TOOLS: list[BaseTool] = [calculator, search_kb, lookup_tickets]


def _tool_results(messages: list[AnyMessage]) -> list[tuple[str, str]]:
    return [
        (message.name or "tool", str(message.content))
        for message in messages
        if isinstance(message, ToolMessage)
    ]


def _fallback_text(messages: list[AnyMessage], budget: int) -> str:
    results = _tool_results(messages)
    partial = (
        "\n".join(f"- {name}: {result}" for name, result in results)
        if results
        else "- No tool results were available."
    )
    return (
        f"I reached the model-call budget ({budget}) before I could synthesize "
        "a complete answer. Here is what I found so far:\n"
        f"{partial}\n"
        "Run again with a higher --max-model-calls value to let me finish."
    )


def build_agent_graph(model: Any):
    """Build an explicit model → tools → model graph with a budget stop route."""
    required_tools_model = model.bind_tools(AGENT_TOOLS, tool_choice="required")
    normal_tools_model = model.bind_tools(AGENT_TOOLS)

    def call_model(state: AgentState) -> dict[str, Any]:
        model_calls = state.get("model_calls", 0)
        selected_model = (
            required_tools_model if model_calls == 0 else normal_tools_model
        )
        response: AIMessage = selected_model.invoke(state["messages"])
        update: dict[str, Any] = {
            "messages": [response],
            "model_calls": model_calls + 1,
        }
        if not response.tool_calls:
            update["answer"] = str(response.content)
            update["stop_reason"] = "final"
            update["reason"] = "The model returned a final answer."
        return update

    def route_after_model(state: AgentState) -> str:
        last_message = state["messages"][-1]
        if isinstance(last_message, AIMessage) and last_message.tool_calls:
            return "tools"
        return END

    def route_after_tools(state: AgentState) -> str:
        if state["model_calls"] >= state["max_model_calls"]:
            return "budget_stop"
        return "model"

    def budget_stop(state: AgentState) -> dict[str, str]:
        model_calls = state["model_calls"]
        budget = state["max_model_calls"]
        reason = (
            f"Model-call budget exceeded: used {model_calls} of {budget} allowed "
            "calls; another call was needed to produce a final answer."
        )
        LOGGER.warning("stop_reason=budget_exceeded | %s", reason)
        return {
            "stop_reason": "budget_exceeded",
            "reason": reason,
            "answer": _fallback_text(state["messages"], budget),
        }

    graph = StateGraph(AgentState)
    graph.add_node("model", call_model)
    graph.add_node("tools", ToolNode(AGENT_TOOLS))
    graph.add_node("budget_stop", budget_stop)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route_after_model)
    graph.add_conditional_edges("tools", route_after_tools)
    graph.add_edge("budget_stop", END)
    return graph.compile()


def run_agent(
    model: Any,
    *,
    goal: str = DEFAULT_GOAL,
    max_model_calls: int = MODEL_CALL_BUDGET,
) -> dict[str, Any]:
    if max_model_calls < 1:
        raise ValueError("max_model_calls must be at least 1.")

    graph = build_agent_graph(model)
    result = graph.invoke(
        {
            "messages": [HumanMessage(content=goal)],
            "model_calls": 0,
            "max_model_calls": max_model_calls,
        }
    )
    return {
        "stop_reason": result.get("stop_reason", "unknown"),
        "reason": result.get("reason", ""),
        "answer": result.get("answer", ""),
        "model_calls": result["model_calls"],
        "tools_used": [name for name, _ in _tool_results(result["messages"])],
        "tool_results": _tool_results(result["messages"]),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("goal", nargs="?", default=DEFAULT_GOAL)
    parser.add_argument(
        "--max-model-calls",
        type=int,
        default=MODEL_CALL_BUDGET,
        help="Model-call budget; the default of 1 demonstrates the fallback.",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--log-file", type=Path, default=LANGGRAPH_LOG_PATH)
    args = parser.parse_args(argv)
    if args.max_model_calls < 1:
        parser.error("--max-model-calls must be at least 1.")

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
    result = run_agent(
        model,
        goal=args.goal,
        max_model_calls=args.max_model_calls,
    )
    run_record = {
        "goal": args.goal,
        "model": args.model or settings.llm_model,
        **result,
    }
    append_run_log(args.log_file, run_record)
    print(f"stop_reason={result['stop_reason']}")
    print(f"reason={result['reason']}")
    print(f"\nAnswer:\n{result['answer']}")
    print(f"\nRun log: {args.log_file}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    main()
