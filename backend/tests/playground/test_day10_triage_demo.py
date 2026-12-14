import json
from types import SimpleNamespace

import pytest
from day10_triage_demo import (
    DEFAULT_TICKETS,
    Ticket,
    call_llm,
    load_context,
    load_sample,
    render_prompt,
    render_template,
)
from jinja2 import UndefinedError


def test_context_and_versioned_prompts_render_with_distinct_ids() -> None:
    context = load_context()
    ticket = Ticket(id="8", title="VPN keeps dropping", priority="medium", category="network")

    v2, v2_id = render_prompt("v2", ticket, context)
    v3, v3_id = render_prompt("v3", ticket, context)

    assert "Atlas IT Support" in v2
    assert "VPN keeps dropping" in v2
    assert "Examples:" not in v2
    assert "Examples:" in v3
    assert v2_id.startswith("triage@v2#")
    assert v3_id.startswith("triage@v3#")
    assert v2_id != v3_id


def test_strict_template_rejects_missing_context() -> None:
    with pytest.raises(UndefinedError):
        render_template("v2", ticket="VPN keeps dropping")


def test_sample_is_deterministic_from_first_30000_rows() -> None:
    first, pool_count = load_sample(DEFAULT_TICKETS, seed=10)
    second, second_pool_count = load_sample(DEFAULT_TICKETS, seed=10)

    assert pool_count == second_pool_count == 30_000
    assert [ticket.id for ticket in first] == [ticket.id for ticket in second]
    assert len(first) == 5


def test_sample_supports_tickets_csv_header_with_extra_columns(tmp_path) -> None:
    tickets_csv = tmp_path / "tickets.csv"
    tickets_csv.write_text(
        "id,title,priority,category,created_at\n"
        "101,VPN disconnects,high,network,2026-01-01\n"
        "102,Printer jam,low,hardware,2026-01-02\n",
        encoding="utf-8",
    )

    sample, pool_count = load_sample(
        tickets_csv, pool_size=10, sample_size=2, seed=10
    )

    assert pool_count == 2
    assert {ticket.id for ticket in sample} == {"101", "102"}


def test_call_llm_validates_json_and_returns_usage() -> None:
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "severity": "medium",
                            "team": "network",
                            "summary": "The ticket reports a network issue.",
                        }
                    )
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=42, completion_tokens=18),
    )
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_: response)
        )
    )

    result, usage, latency_ms = call_llm(client, "fake-model", "rendered prompt")

    assert result.severity == "medium"
    assert result.team == "network"
    assert usage == {"input_tokens": 42, "output_tokens": 18}
    assert latency_ms >= 0


def test_malformed_model_output_is_not_silently_accepted() -> None:
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"severity":"critical"}'))],
        usage=None,
    )
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_: response)
        )
    )

    with pytest.raises(ValueError):
        call_llm(client, "fake-model", "rendered prompt")
