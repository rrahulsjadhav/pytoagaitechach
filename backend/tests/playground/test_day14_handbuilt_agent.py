import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from day14_handbuilt_agent import (
    append_run_log,
    execute_tool,
    run_agent,
    safe_calculate,
)


def test_safe_calculate_only_allows_basic_arithmetic() -> None:
    assert safe_calculate("8 * 60 - 200") == 280
    with pytest.raises(ValueError, match="Only basic numeric arithmetic"):
        safe_calculate("__import__('os').system('whoami')")


def test_tools_match_day14_examples() -> None:
    assert "vpn-ike-rekey" in execute_tool(
        "search_kb", '{"query": "VPN drops every 10 minutes"}'
    )
    assert "opened_min_ago" in execute_tool("lookup_tickets", '{"ticket_id": "T-1042"}')
    assert execute_tool("calculator", '{"expression": "8*60-200"}') == "280"


def test_agent_logs_budget_stop_and_returns_partial_fallback(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    tool_call = SimpleNamespace(
        id="call-1",
        function=SimpleNamespace(
            name="calculator",
            arguments='{"expression":"8*60-200"}',
        ),
    )
    message = SimpleNamespace(content=None, tool_calls=[tool_call])

    class FakeCompletions:
        def __init__(self) -> None:
            self.calls = []

        def create(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    completions = FakeCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    run = run_agent(
        client,
        model="test-model",
        goal="For T-1042 calculate the remaining SLA minutes.",
    )

    assert run["stop_reason"] == "budget_exceeded"
    assert run["model_calls"] == 1
    assert run["tools_used"] == ["calculator"]
    assert "280" in run["answer"]
    assert len(completions.calls) == 1
    assert completions.calls[0]["tool_choice"] == "required"
    assert "stop_reason=budget_exceeded" in caplog.text

    log_path = tmp_path / "agent-runs.jsonl"
    append_run_log(log_path, run)
    log_record = json.loads(log_path.read_text(encoding="utf-8"))
    assert log_record["stop_reason"] == "budget_exceeded"
    assert "Model-call budget exceeded" in log_record["reason"]
