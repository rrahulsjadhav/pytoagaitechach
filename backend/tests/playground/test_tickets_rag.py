import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from tickets_rag import (
    CostLogger,
    create_rag_chain,
    format_context,
    langsmith_tracing_status,
    load_dotenv_files,
    load_ticket_rows,
    render_chain_graph,
    rerank_documents,
    source_fingerprint,
    stream_answer,
    ticket_document_id,
    ticket_document_payloads,
)


def test_load_dotenv_files_loads_playground_and_backend_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend_dir = tmp_path / "backend"
    playground_dir = backend_dir / "playground"
    playground_dir.mkdir(parents=True)
    (backend_dir / ".env").write_text(
        "LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=backend-test-key\n",
        encoding="utf-8",
    )
    (playground_dir / ".env").write_text(
        "LANGSMITH_PROJECT=playground-project\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("tickets_rag.PLAYGROUND_DIR", playground_dir)
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("LANGSMITH_PROJECT", raising=False)

    load_dotenv_files()

    assert langsmith_tracing_status() == "enabled (project: playground-project)"


def test_langsmith_tracing_status_reports_missing_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)

    assert langsmith_tracing_status() == "enabled, but no LangSmith API key was found"


def test_loads_all_rows_preserving_duplicate_ids_and_missing_titles(
    tmp_path: Path,
) -> None:
    tickets_csv = tmp_path / "tickets.csv"
    tickets_csv.write_text(
        "id,title,priority,category,customer_id,tags\n"
        "T-1,VPN drops,high,network,C-1,vpn\n"
        "T-1,,medium,software,C-2,teams\n",
        encoding="utf-8",
    )

    rows = load_ticket_rows(tickets_csv)
    payloads = ticket_document_payloads(rows)
    ids = [payload[2] for payload in payloads]

    assert len(rows) == len(payloads) == 2
    assert len(set(ids)) == 2
    assert ids[0] == ticket_document_id(rows[0], 1)
    assert "(missing title)" in payloads[1][0]
    assert "customer" not in payloads[0][0].lower()
    assert "customer_id" not in payloads[0][1]


def test_missing_required_csv_columns_raise_clear_error(tmp_path: Path) -> None:
    tickets_csv = tmp_path / "tickets.csv"
    tickets_csv.write_text("title,priority\nVPN,high\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required columns"):
        load_ticket_rows(tickets_csv)


def test_reranker_orders_candidates_and_adds_scores() -> None:
    docs = [
        SimpleNamespace(page_content="less relevant", metadata={"ticket_id": "1"}),
        SimpleNamespace(page_content="most relevant", metadata={"ticket_id": "2"}),
    ]

    class FakeCrossEncoder:
        def predict(self, pairs, *, show_progress_bar):
            assert show_progress_bar is False
            return np.asarray([0.1, 0.9])

    ranked = rerank_documents(
        "query",
        [(docs[0], 0.2), (docs[1], 0.3)],
        FakeCrossEncoder(),
        top_k=1,
    )

    assert ranked[0].metadata["ticket_id"] == "2"
    assert ranked[0].metadata["rerank_score"] == pytest.approx(0.9)
    assert ranked[0].metadata["cosine_distance"] == pytest.approx(0.3)


def test_reranker_rejects_wrong_score_count() -> None:
    doc = SimpleNamespace(page_content="ticket", metadata={})

    class FakeCrossEncoder:
        def predict(self, pairs, *, show_progress_bar):
            return np.asarray([])

    with pytest.raises(RuntimeError, match="returned 0 scores"):
        rerank_documents("query", [(doc, 0.1)], FakeCrossEncoder(), top_k=1)


def test_fingerprint_changes_when_document_content_changes() -> None:
    doc = SimpleNamespace(page_content="VPN is down", metadata={"ticket_id": "1"})
    changed = SimpleNamespace(
        page_content="VPN is restored", metadata={"ticket_id": "1"}
    )

    assert source_fingerprint([doc], ["ticket-1"], "embedding-model") != (
        source_fingerprint([changed], ["ticket-1"], "embedding-model")
    )


def test_context_formats_ticket_id_for_prompt_citations() -> None:
    document = SimpleNamespace(
        page_content="VPN drops every hour",
        metadata={
            "ticket_id": "T-7",
            "row_number": 1,
            "category": "network",
            "priority": "high",
        },
    )

    context = format_context([document])

    assert "[Ticket T-7, CSV row 1 | category=network | priority=high]" in context
    assert "VPN drops every hour" in context


def test_langchain_chain_retrieves_reranks_and_returns_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    langchain_core = pytest.importorskip("langchain_core.documents")
    fake_models = pytest.importorskip("langchain_core.language_models.fake_chat_models")
    document = langchain_core.Document(
        page_content="VPN disconnects at home",
        metadata={
            "ticket_id": "T-1",
            "row_number": 1,
            "category": "network",
            "priority": "high",
        },
    )

    class FakeStore:
        def similarity_search_with_score(self, query, k):
            assert query == "Why does my VPN drop?"
            assert k == 3
            return [(document, 0.1)]

    class FakeCrossEncoder:
        def predict(self, pairs, *, show_progress_bar):
            return [0.95]

    chain = create_rag_chain(
        FakeStore(),
        FakeCrossEncoder(),
        fake_models.FakeListChatModel(
            responses=["Grounded answer [Ticket T-1, CSV row 1]"]
        ),
        candidate_k=3,
        top_k=1,
    )

    core_globals = pytest.importorskip("langchain_core.globals")
    tracing_context = pytest.importorskip("langchain_core.tracers.context")
    previous_debug = core_globals.get_debug()
    core_globals.set_debug(True)
    try:
        with tracing_context.collect_runs() as runs:
            result = chain.invoke("Why does my VPN drop?")
    finally:
        core_globals.set_debug(previous_debug)

    def run_names(run):
        return [run.name] + [
            name for child in run.child_runs for name in run_names(child)
        ]

    assert result["answer"] == "Grounded answer [Ticket T-1, CSV row 1]"
    assert result["documents"][0].metadata["rerank_score"] == pytest.approx(0.95)
    assert len(runs.traced_runs) == 1
    names = run_names(runs.traced_runs[0])
    assert names and all(name.strip() for name in names)
    assert "RunnableLambda" not in names
    assert {
        "tickets_rag",
        "prepare_query_and_documents",
        "retrieve_and_rerank",
        "format_context",
        "answer_model",
        "answer_parser",
    } <= set(names)

    graph = render_chain_graph(chain)
    assert "retrieve_and_rerank" in graph
    assert "format_context" in graph
    assert "ChatPromptTemplate" in graph
    assert "StrOutputParser" in graph

    async def collect_event_names() -> set[str]:
        return {
            event["name"]
            async for event in chain.astream_events(
                "Why does my VPN drop?", version="v2"
            )
            if event["event"].endswith("_start")
        }

    event_names = asyncio.run(collect_event_names())
    assert {
        "tickets_rag",
        "prepare_query_and_documents",
        "retrieve_and_rerank",
        "copy_query",
        "format_reranked_context",
        "format_context",
        "generate_answer",
        "answer_prompt",
        "answer_model",
        "answer_parser",
    } <= event_names
    assert "RunnableLambda" not in event_names

    cost_log = tmp_path / "costs.jsonl"
    printed_tokens = []
    answer, documents = asyncio.run(
        stream_answer(
            chain,
            "Why does my VPN drop?",
            callbacks=[CostLogger(cost_log)],
            on_token=printed_tokens.append,
        )
    )
    assert answer == "Grounded answer [Ticket T-1, CSV row 1]"
    assert "".join(printed_tokens) == answer
    assert documents[0].metadata["ticket_id"] == "T-1"
    logged_calls = [
        json.loads(line) for line in cost_log.read_text(encoding="utf-8").splitlines()
    ]
    assert len(logged_calls) == 1
    assert "answer" in logged_calls[0]["tags"]


def test_cost_logger_writes_one_row_per_model_call(tmp_path: Path) -> None:
    messages = pytest.importorskip("langchain_core.messages")
    outputs = pytest.importorskip("langchain_core.outputs")
    path = tmp_path / "costs.jsonl"
    logger = CostLogger(path)
    run_id = uuid4()
    logger.on_chat_model_start({}, [], run_id=run_id, tags=["answer"])

    response = outputs.LLMResult(
        generations=[
            [
                outputs.ChatGeneration(
                    message=messages.AIMessage(
                        content="answer",
                        usage_metadata={
                            "input_tokens": 10,
                            "output_tokens": 5,
                            "total_tokens": 15,
                        },
                        response_metadata={"model_name": "test-model"},
                    )
                )
            ]
        ]
    )
    logger.on_llm_end(response, run_id=run_id)

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["status"] == "success"
    assert rows[0]["tags"] == ["answer"]
    assert rows[0]["model"] == "test-model"
    assert rows[0]["input_tokens"] == 10
    assert rows[0]["output_tokens"] == 5
    assert rows[0]["total_tokens"] == 15
    assert rows[0]["duration_ms"] >= 0


def test_stream_answer_filters_intermediate_model_tokens() -> None:
    source = SimpleNamespace(metadata={"ticket_id": "T-1"})

    class FakeChain:
        async def astream_events(self, query, *, version, config):
            assert query == "why does VPN drop?"
            assert version == "v2"
            assert config["callbacks"] == ["callback"]
            yield {
                "event": "on_chat_model_stream",
                "tags": ["rewrite"],
                "data": {"chunk": SimpleNamespace(content="rewritten query")},
            }
            yield {
                "event": "on_chain_end",
                "name": "retrieve_and_rerank",
                "data": {"output": [source]},
            }
            yield {
                "event": "on_chat_model_stream",
                "tags": ["answer"],
                "data": {"chunk": SimpleNamespace(content="Grounded ")},
            }
            yield {
                "event": "on_chat_model_stream",
                "tags": ["answer"],
                "data": {"chunk": SimpleNamespace(content="answer")},
            }

    printed_tokens = []
    answer, documents = asyncio.run(
        stream_answer(
            FakeChain(),
            "why does VPN drop?",
            callbacks=["callback"],
            on_token=printed_tokens.append,
        )
    )

    assert answer == "Grounded answer"
    assert printed_tokens == ["Grounded ", "answer"]
    assert documents == [source]
