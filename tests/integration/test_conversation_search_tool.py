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
        ficha = FICHA.replace("Como estándar", f"Como estándar de {tenant}").replace(
            "PRO-014 Control de sellado", f"Sellado de {tenant}"
        )
        put_card(db_pool, doc_id, source_key="ficha.md", markdown=ficha)
    llm = FakeLLMProvider(
        [search("paradas cortas", "s1"), search("cinco porqués", "s2"), text_response("Listo.")]
    )

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Cómo lo analizo?")

    last = llm.calls[2].system
    assert last.count("Ficha de") == 2
    for tenant in ("ayo", TENANT):
        assert last.count(f"Como estándar de {tenant}") == 1
        # T29: each document named by its card's title, not its stored one.
        card = last.index(f"Ficha de «Sellado de {tenant}»:")
        assert card < last.index(f"] «Sellado de {tenant}» · ")
        assert f"«Guía de {tenant}»" not in last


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


# --- R7: a search narrowed to catalog documents -----------------------------------------

# Six chunks per document, each with enough prose to pass R1's junk rule.
STEPS = [f"Paso {n} del método: anota la observación, la hora y quién la hizo." for n in range(6)]


def carded_documents(pool: ConnectionPool, *names: str) -> list[str]:
    """Documents of tenant `ayo`, each with six chunks and a card (so in the catalog)."""
    doc_ids = []
    for name in names:
        store_chunks(pool, "ayo", STEPS, source_key=f"{name}.md")
        doc_id = make_doc_id("ayo", f"{name}.md")
        put_card(pool, doc_id, source_key=f"ficha-{name}.md", markdown=FICHA)
        doc_ids.append(doc_id)
    return doc_ids


def narrowed(documents: list[str], query: str = "formato del informe 8D") -> Any:
    return tool_calls_response(
        tool_call(SEARCH_TOOL, {"query": query, "documents": documents}, call_id="s1")
    )


def test_the_search_offers_the_catalogs_ids_only_with_a_catalog(db_pool: ConnectionPool) -> None:
    (doc_id,) = carded_documents(db_pool, "informe-8d")
    for catalog, offered in [(True, [doc_id]), (False, None)]:
        problem_id = new_case(db_pool)
        advance_case(db_pool, problem_id, "analyse")
        llm = FakeLLMProvider([text_response("¿Qué más sabemos?")])
        settings = make_settings(retrieval_mode="model", retrieval_catalog=catalog)

        make_engine(db_pool, llm, settings=settings).handle_turn(problem_id, "Hola")

        (spec,) = [t for t in llm.calls[0].tools if t.name == SEARCH_TOOL]
        documents = spec.parameters["properties"].get("documents")
        assert (documents["items"]["enum"] if documents else None) == offered, catalog
        assert (f"· id: {doc_id}" in llm.calls[0].system) is catalog


def test_a_narrowed_search_reads_only_inside_its_document(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    target, other = carded_documents(db_pool, "informe-8d", "cinco-porques")
    llm = FakeLLMProvider([narrowed([target]), text_response("Aquí tienes el formato.")])

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Tenéis un formato?")

    (call,) = search_spy
    assert call["doc_ids"] == [target]
    assert call["tenants"] == [TENANT, "ayo"]
    (trace,) = traces(db_pool, problem_id)[1:]
    retrieved = {r["doc_id"] for r in trace["retrieved"]}
    # One document: R1's limit of 2 per document is lifted to top_k (5).
    assert retrieved == {target} and len(trace["retrieved"]) == MODEL.retrieval_top_k
    assert results(llm, 1) == [{"ok": True, "found": MODEL.retrieval_top_k}]
    assert trace["tool_calls"] == [
        {
            "name": SEARCH_TOOL,
            "ok": True,
            "error_code": None,
            "query": "formato del informe 8D",
            "documents": [target],
        }
    ]
    assert other not in str(trace["retrieved"])


def test_two_documents_share_the_chunks(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    first, second, _ = carded_documents(db_pool, "informe-8d", "formacion-8d", "oee")
    llm = FakeLLMProvider([narrowed([first, second]), text_response("Listo.")])

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Tenéis un formato?")

    assert search_spy[0]["doc_ids"] == [first, second]
    (trace,) = traces(db_pool, problem_id)[1:]
    per_document = [r["doc_id"] for r in trace["retrieved"]]
    assert set(per_document) == {first, second}
    assert max(per_document.count(d) for d in (first, second)) <= 3  # ceil(5 / 2)
    assert len(per_document) == MODEL.retrieval_top_k


def test_an_id_outside_the_catalog_is_refused_without_a_search(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    (target,) = carded_documents(db_pool, "informe-8d")
    store_chunks(db_pool, "ayo", STEPS, source_key="sin-ficha.md")  # no card: not in it
    uncarded = make_doc_id("ayo", "sin-ficha.md")
    llm = FakeLLMProvider(
        [
            narrowed([uncarded]),
            tool_calls_response(
                tool_call(SEARCH_TOOL, {"query": "a", "documents": [target]}, call_id="s2"),
                tool_call(SEARCH_TOOL, {"query": "b", "documents": [target]}, call_id="s3"),
            ),
            text_response("Listo."),
        ]
    )

    make_engine(db_pool, llm, settings=MODEL).handle_turn(problem_id, "¿Tenéis un formato?")

    refused = results(llm, 1)[0]
    assert (refused["ok"], refused["error"]) == (False, "invalid_arguments")
    # The refusal ran no search and does not count: two more fit under the cap of 2.
    assert [c["doc_ids"] for c in search_spy] == [[target], [target]]
    (trace,) = traces(db_pool, problem_id)[1:]
    assert trace["tool_calls"][0] == {
        "name": SEARCH_TOOL,
        "ok": False,
        "error_code": "invalid_arguments",
        "argument_errors": ["documents:enum"],
    }
    assert uncarded not in str(trace["tool_calls"])
