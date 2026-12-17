from typing import Any

from day14_langgraph_agent import build_agent_graph, run_agent
from langchain_core.messages import AIMessage


class FakeModel:
    def __init__(self) -> None:
        self.calls = 0

    def bind_tools(self, tools: list[Any], **kwargs: Any) -> "FakeModel":
        assert {tool.name for tool in tools} == {
            "calculator",
            "search_kb",
            "lookup_tickets",
        }
        if kwargs:
            assert kwargs == {"tool_choice": "required"}
        return self

    def invoke(self, messages: list[Any]) -> AIMessage:
        self.calls += 1
        if self.calls == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "lookup_tickets",
                        "args": {"ticket_id": "T-1042"},
                        "id": "ticket-call",
                        "type": "tool_call",
                    },
                    {
                        "name": "search_kb",
                        "args": {"query": "VPN drops every 10 minutes"},
                        "id": "kb-call",
                        "type": "tool_call",
                    },
                ],
            )
        assert messages[-1].type == "tool"
        return AIMessage(
            content="Allow UDP 500 and 4500 [vpn-ike-rekey]. "
            "280 minutes remain in the SLA."
        )


def test_langgraph_routes_tools_to_budget_fallback(caplog) -> None:
    model = FakeModel()

    result = run_agent(model, max_model_calls=1)

    assert result["stop_reason"] == "budget_exceeded"
    assert result["model_calls"] == 1
    assert result["tools_used"] == ["lookup_tickets", "search_kb"]
    assert "T-1042" in result["answer"]
    assert "vpn-ike-rekey" in result["answer"]
    assert model.calls == 1
    assert "stop_reason=budget_exceeded" in caplog.text


def test_langgraph_routes_tool_results_back_to_model() -> None:
    model = FakeModel()

    result = run_agent(model, max_model_calls=2)

    assert result["stop_reason"] == "final"
    assert result["model_calls"] == 2
    assert "280 minutes remain" in result["answer"]
    assert model.calls == 2


def test_graph_has_explicit_model_tools_and_budget_stop_nodes() -> None:
    graph = build_agent_graph(FakeModel())

    assert {"model", "tools", "budget_stop"} <= set(graph.get_graph().nodes)
