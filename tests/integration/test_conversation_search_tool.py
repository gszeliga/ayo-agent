"""RETRIEVAL_MODE=model: the model searches with `search_knowledge` (R2).

The engine runs the call (pool, embedder, R1's selection), puts what it found in the next
call's `<referencia>` block and records the query in the trace, never in the logs."""

import json
import logging
from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest
from psycopg_pool import ConnectionPool

from ayo_copilot.cards.store import put_card
from ayo_copilot.conversation import engine as engine_module
from ayo_copilot.conversation.context import KNOWLEDGE_FAILED, REFERENCE_TAG, SEARCH_GUIDANCE
from ayo_copilot.conversation.engine import RETRIEVAL_EMBEDDING_FAILED
from ayo_copilot.conversation.retrieval import pool_size
from ayo_copilot.conversation.tools import SEARCH_TOOL
from ayo_copilot.ingestion.embedding import FakeEmbedder
from ayo_copilot.ingestion.signatures import make_doc_id
from ayo_copilot.llm.fake import FakeLLMProvider, text_response, tool_call, tool_calls_response
from tests.integration.support import FICHA, advance_case, store_chunks
from tests.integration.test_conversation_engine import (
    TENANT,
    FailingEmbedder,
    make_engine,
    make_settings,
    new_case,
    traces,
)

pytestmark = pytest.mark.integration

MODEL = make_settings(retrieval_mode="model")
QUERY = "cómo analizar paradas cortas por atascos ZQX-CONSULTA"
METHOD = "Método de paradas cortas: registra cada parada con su causa y duración en un Pareto."
OTHER = "Método de los cinco porqués: pregunta por qué hasta llegar a la causa raíz del fallo."


@pytest.fixture
def search_spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    real = engine_module.search

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(engine_module, "search", spy)
    return calls


def search(query: str = QUERY, call_id: str = "s1") -> Any:
    return tool_calls_response(tool_call(SEARCH_TOOL, {"query": query}, call_id=call_id))


def tool_names(llm: FakeLLMProvider, call: int = 0) -> list[str]:
    return [spec.name for spec in llm.calls[call].tools]


def results(llm: FakeLLMProvider, call: int) -> list[dict[str, Any]]:
    return [json.loads(m.content) for m in llm.calls[call].messages if m.role == "tool"]


def test_offered_only_in_model_mode_and_retrieval_phases(db_pool: ConnectionPool) -> None:
    for mode, phase, offered in [
        ("model", "analyse", True),
        ("model", "challenge", False),
        ("engine", "analyse", False),
    ]:
        problem_id = new_case(db_pool)
        advance_case(db_pool, problem_id, phase)
        llm = FakeLLMProvider([text_response("¿Qué más sabemos?")])
        settings = make_settings(retrieval_mode=mode)

        make_engine(db_pool, llm, settings=settings).handle_turn(problem_id, "Hola")

        assert (SEARCH_TOOL in tool_names(llm)) is offered, (mode, phase)
        assert (SEARCH_GUIDANCE in llm.calls[0].system) is offered, (mode, phase)


def test_the_model_query_is_searched_and_its_chunks_reach_the_next_call(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    stored = store_chunks(db_pool, "ayo", [METHOD])
    embedder = FakeEmbedder(dimensions=MODEL.embedding_dimensions)
    llm = FakeLLMProvider([search(), text_response("Hagamos un Pareto de las paradas.")])

    make_engine(db_pool, llm, embedder=embedder, settings=MODEL).handle_turn(
        problem_id, "¿Cómo lo analizo?"
    )

    (call,) = search_spy
    assert call["query"] == QUERY
    assert call["tenants"] == [TENANT, "ayo"]
    assert call["top_k"] == pool_size(MODEL.retrieval_top_k)
    assert embedder.query_calls == [QUERY]
    assert f"<{REFERENCE_TAG}>" not in llm.calls[0].system  # no search by the engine
    assert "Método de paradas cortas" in llm.calls[1].system
    assert results(llm, 1) == [{"ok": True, "found": 1}]
    (trace,) = traces(db_pool, problem_id)[1:]
    assert [UUID(r["chunk_id"]) for r in trace["retrieved"]] == stored
    assert trace["tool_calls"] == [
        {"name": SEARCH_TOOL, "ok": True, "error_code": None, "query": QUERY}
    ]


def test_two_searches_add_up_and_a_third_is_refused(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", [METHOD, OTHER])
    llm = FakeLLMProvider(
        [
            search("paradas cortas", "s1"),
            search("cinco porqués", "s2"),
            search("otra más", "s3"),
            text_response("Con esto basta."),
        ]
    )

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Qué método uso?")

    last = llm.calls[3]
    reference = last.system[last.system.index(f"<{REFERENCE_TAG}>") :]
    assert reference.count("Método de paradas cortas") == 1
    assert reference.count("Método de los cinco porqués") == 1
    assert results(llm, 3)[-1]["error"] == "search_limit"
    (trace,) = traces(db_pool, problem_id)[1:]
    assert [(c["ok"], c.get("error_code"), c["query"]) for c in trace["tool_calls"]] == [
        (True, None, "paradas cortas"),
        (True, None, "cinco porqués"),
        (False, "search_limit", "otra más"),
    ]
    assert len(trace["retrieved"]) == 2


def test_two_searches_bring_the_cards_of_both_documents(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", [METHOD])
    store_chunks(db_pool, TENANT, [OTHER])
    for tenant in ("ayo", TENANT):
        doc_id = make_doc_id(tenant, f"{tenant}-guia.md")
        ficha = FICHA.replace("Como estándar", f"Como estándar de {tenant}")
        put_card(db_pool, doc_id, source_key="ficha.md", markdown=ficha)
    llm = FakeLLMProvider(
        [search("paradas cortas", "s1"), search("cinco porqués", "s2"), text_response("Listo.")]
    )

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Cómo lo analizo?")

    last = llm.calls[2].system
    assert last.count("Ficha de") == 2
    for tenant in ("ayo", TENANT):
        assert last.count(f"Como estándar de {tenant}") == 1
        card = last.index(f"Ficha de «Guía de {tenant}» ({tenant}-guia.md):")
        assert card < last.index(f"] «Guía de {tenant}» ({tenant}-guia.md)")


def test_the_searches_times_add_up_in_the_trace(
    db_pool: ConnectionPool, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = engine_module.search

    def timed(*args: Any, **kwargs: Any) -> Any:
        return replace(real(*args, **kwargs), embed_ms=400.4, search_ms=30.2)

    monkeypatch.setattr(engine_module, "search", timed)
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", [METHOD, OTHER])
    llm = FakeLLMProvider(
        [search("paradas cortas", "s1"), search("cinco porqués", "s2"), text_response("Listo.")]
    )

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Qué método uso?")

    (trace,) = traces(db_pool, problem_id)[1:]
    assert (trace["embed_ms"], trace["search_ms"]) == (801, 60)  # summed, then rounded
    assert [c["tool_calls"] for c in trace["calls"]] == [1, 1, 0]


def test_invalid_arguments_and_a_failed_embedding(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    embedder = FailingEmbedder()
    llm = FakeLLMProvider(
        [
            tool_calls_response(tool_call(SEARCH_TOOL, {"query": "x" * 301}, call_id="s1")),
            search(),
            text_response("No puedo consultar la base ahora."),
        ]
    )

    make_engine(db_pool, llm, embedder=embedder, settings=MODEL).handle_turn(problem_id, "¿?")

    assert KNOWLEDGE_FAILED in llm.calls[2].system
    (trace,) = traces(db_pool, problem_id)[1:]
    assert trace["tool_calls"] == [
        {
            "name": SEARCH_TOOL,
            "ok": False,
            "error_code": "invalid_arguments",
            "argument_errors": ["query:maxLength"],
        },
        {"name": SEARCH_TOOL, "ok": False, "error_code": "search_failed", "query": QUERY},
    ]
    assert trace["retrieval_error"] == RETRIEVAL_EMBEDDING_FAILED


def test_not_offered_after_a_hop_out_of_the_retrieval_phases(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "challenge")
    llm = FakeLLMProvider([search(), text_response("Sigamos.")])

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "Hola")

    assert results(llm, 1) == [
        {
            "ok": False,
            "error": "tool_not_offered",
            "detail": f"{SEARCH_TOOL} is not available in phase challenge",
        }
    ]


def test_the_query_is_never_logged(
    db_pool: ConnectionPool, caplog: pytest.LogCaptureFixture
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", [METHOD])
    llm = FakeLLMProvider([search(), text_response("Veamos.")])

    with caplog.at_level(logging.DEBUG):
        make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Cómo?")

    assert "ZQX-CONSULTA" not in caplog.text
    assert "search_knowledge" in caplog.text  # the tool name is logged, as any tool's
