"""The turn engine against real Postgres, with a scripted model and controlled embeddings:
the model loop, phase hops, caps, retrieval, traces, failures and conflicts (spec engine
tests 1-13). The HTTP side of failures (502, 409) is E7's."""

import json
import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from psycopg_pool import ConnectionPool

from ayo_copilot.cards.store import put_card
from ayo_copilot.config import Settings
from ayo_copilot.conversation import engine as engine_module
from ayo_copilot.conversation.context import KNOWLEDGE_FAILED, REFERENCE_TAG
from ayo_copilot.conversation.engine import (
    RETRIEVAL_EMBEDDING_FAILED,
    CaseClosed,
    TurnEngine,
)
from ayo_copilot.conversation.phases import describe_missing, missing_for
from ayo_copilot.conversation.prompt_files import load_prompts
from ayo_copilot.conversation.query import build_query
from ayo_copilot.conversation.reply import CLOSED_REPLY, FALLBACK_REPLY
from ayo_copilot.conversation.retrieval import pool_size
from ayo_copilot.conversation.store import (
    CaseChanged,
    CaseNotFound,
    ChannelKey,
    load_snapshot,
    resolve_case,
)
from ayo_copilot.conversation.tools import tools_for_phase
from ayo_copilot.ingestion.embedding import EmbeddingError, FakeEmbedder
from ayo_copilot.ingestion.signatures import make_doc_id
from ayo_copilot.llm.errors import LLMUnavailableError
from ayo_copilot.llm.fake import (
    FakeLLMProvider,
    invalid_tool_call,
    text_response,
    tool_call,
    tool_calls_response,
)
from ayo_copilot.llm.types import LLMResponse, Message, ToolSpec, Usage
from tests.integration.support import CASE_FACTS as FACTS
from tests.integration.support import FICHA, advance_case, store_chunks

pytestmark = pytest.mark.integration

TENANT = "cliente-acme"
NOW = datetime(2026, 11, 12, 9, 30, tzinfo=UTC)
PROMPTS = load_prompts()


def make_settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, admin_api_key="k", embedding_provider="fake", **overrides)


SETTINGS = make_settings()


def make_engine(
    pool: ConnectionPool,
    llm: Any,
    *,
    embedder: Any = None,
    settings: Settings = SETTINGS,
    monotonic: Callable[[], float] | None = None,
) -> TurnEngine:
    return TurnEngine(
        pool,
        llm,
        embedder or FakeEmbedder(dimensions=settings.embedding_dimensions),
        settings,
        PROMPTS,
        now=lambda: NOW,
        monotonic=monotonic or (lambda: 0.0),
    )


def new_case(pool: ConnectionPool, tenant: str = TENANT) -> UUID:
    key = ChannelKey("web", "web", str(uuid4()))
    return resolve_case(pool, key, tenant=tenant, created_by="u1").problem_id


def fetch(pool: ConnectionPool, query: str, *params: object) -> list[tuple]:
    with pool.connection() as conn:
        return conn.execute(query, params).fetchall()


def traces(pool: ConnectionPool, problem_id: UUID) -> list[dict[str, Any]]:
    rows = fetch(
        pool,
        "select row_to_json(t) from turn_traces t where problem_id = %s order by turn_no",
        problem_id,
    )
    return [row[0] for row in rows]


def facts_calls() -> list:
    return [
        tool_call("record_field", {"field": k, "value": v}, call_id=f"call_{k}")
        for k, v in FACTS.items()
    ]


class FailingEmbedder:
    def __init__(self) -> None:
        self.query_calls: list[str] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        raise AssertionError("a turn never embeds documents")

    def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        raise EmbeddingError("embedding provider unreachable")


class ScriptedThenFailing:
    """Returns the scripted responses, then raises the given error."""

    def __init__(self, responses: Sequence[LLMResponse], error: Exception) -> None:
        self.fake = FakeLLMProvider(responses)
        self.error = error

    def complete(self, **kwargs: Any) -> LLMResponse:
        if not self.fake.remaining:
            raise self.error
        return self.fake.complete(**kwargs)


class BeforeFirstCall:
    """Runs `hook` once, just before delegating the first call."""

    def __init__(self, fake: FakeLLMProvider, hook: Callable[[], None]) -> None:
        self.fake = fake
        self.hook: Callable[[], None] | None = hook

    def complete(self, **kwargs: Any) -> LLMResponse:
        if self.hook is not None:
            hook, self.hook = self.hook, None
            hook()
        return self.fake.complete(**kwargs)


def tool_results(messages: Sequence[Message]) -> list[dict[str, Any]]:
    return [json.loads(m.content or "") for m in messages if m.role == "tool"]


def names(tools: Sequence[ToolSpec] | None) -> list[str]:
    return [tool.name for tool in tools or ()]


# --- 1. a plain text turn ---------------------------------------------------------------


def test_plain_text_turn_persists_messages_and_trace(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider([text_response("¿En qué línea pasa?")])

    result = make_engine(db_pool, llm).handle_turn(problem_id, "Tenemos merma en envasado")

    assert result.reply == "¿En qué línea pasa?"
    assert (result.phase_before, result.phase_after, result.version, result.turn_no) == (
        "understand",
        "understand",
        1,
        1,
    )
    assert not result.capped
    events = fetch(
        db_pool,
        "select role, event_type, content, state_at_time from problem_events order by id",
    )
    assert events == [
        ("user", "message", "Tenemos merma en envasado", "understand"),
        ("assistant", "message", "¿En qué línea pasa?", "understand"),
    ]
    assert fetch(db_pool, "select state, version from problems") == [("understand", 1)]
    (trace,) = traces(db_pool, problem_id)
    assert (trace["llm_calls"], trace["capped"], trace["tool_calls"]) == (1, False, [])
    assert (trace["phase_before"], trace["phase_after"]) == ("understand", "understand")
    # The first call: understand's prompt and tools, the user message only.
    (call,) = llm.calls
    assert PROMPTS.for_phase("understand") in call.system
    assert names(call.tools) == names(tools_for_phase("understand"))
    assert call.messages == (Message(role="user", content="Tenemos merma en envasado"),)
    assert call.model is None


def test_unknown_case_raises(db_pool: ConnectionPool) -> None:
    llm = FakeLLMProvider()
    with pytest.raises(CaseNotFound):
        make_engine(db_pool, llm).handle_turn(uuid4(), "Hola")
    assert llm.calls == []


# --- 2. an accepted transition and the call under the new phase --------------------------


def test_accepted_transition_runs_the_next_call_under_the_new_phase(
    db_pool: ConnectionPool,
) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                *facts_calls(),
                tool_call(
                    "propose_transition",
                    {"target_state": "challenge", "reasoning": "los cuatro hechos están"},
                ),
                text="Queda claro el problema.",
            ),
            text_response("¿Qué datos tenéis de la llenadora?"),
        ]
    )

    result = make_engine(db_pool, llm).handle_turn(problem_id, "Merma del 4 % en la línea 2")

    assert result.reply == "¿Qué datos tenéis de la llenadora?"  # the last text only (T18)
    assert (result.phase_before, result.phase_after) == ("understand", "challenge")
    first, second = llm.calls
    assert names(first.tools) == names(tools_for_phase("understand"))
    assert PROMPTS.for_phase("challenge") in second.system
    assert "pasar de understand a challenge" in second.system
    assert names(second.tools) == names(tools_for_phase("challenge"))
    # Decision 19: the hop drops the turn's earlier tool exchange.
    assert second.messages == (Message(role="user", content="Merma del 4 % en la línea 2"),)
    row = fetch(db_pool, "select state, what, where_, since, standard, version from problems")
    assert row == [("challenge", *FACTS.values(), 1)]
    events = fetch(db_pool, "select role, state_at_time from problem_events order by id")
    assert events == [("user", "understand"), ("assistant", "challenge")]
    (trace,) = traces(db_pool, problem_id)
    assert (trace["phase_before"], trace["phase_after"], trace["llm_calls"]) == (
        "understand",
        "challenge",
        2,
    )
    # One entry per call, each in the phase it ran in (T23); neither phase searches.
    assert [(c["phase"], c["tool_calls"]) for c in trace["calls"]] == [
        ("understand", 5),
        ("challenge", 0),
    ]
    assert (trace["embed_ms"], trace["search_ms"]) == (None, None)


def test_a_cause_kept_in_understand_reaches_the_challenge_prompt(
    db_pool: ConnectionPool,
) -> None:
    """T25: an opinion on the cause, recorded early as a hypothesis, is in the case record
    that challenge reads."""
    problem_id = new_case(db_pool)
    opinion = "Según el turno, el material del proveedor nuevo viene peor"
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("log_event", {"event_type": "hypothesis", "content": opinion}),
                *facts_calls(),
                tool_call(
                    "propose_transition",
                    {"target_state": "challenge", "reasoning": "los cuatro hechos están"},
                ),
            ),
            text_response("¿Qué datos tenéis del material?"),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "Merma; dicen que es el material")

    first, second = llm.calls
    assert "log_event" in names(first.tools)
    assert "Hipótesis registradas:\n- " + opinion in second.system
    events = fetch(
        db_pool,
        "select event_type, state_at_time from problem_events"
        " where event_type <> 'message' order by id",
    )
    assert events == [("hypothesis", "understand")]


# --- 3. a rejected transition --------------------------------------------------------------


def test_rejected_transition_returns_the_missing_items(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("record_field", {"field": "what", "value": FACTS["what"]}),
                tool_call(
                    "propose_transition", {"target_state": "challenge", "reasoning": "seguimos"}
                ),
            ),
            text_response("¿Dónde ocurre y cuál es el estándar?"),
        ]
    )

    result = make_engine(db_pool, llm).handle_turn(problem_id, "Hay merma")

    assert result.phase_after == "understand"
    snapshot = load_snapshot(db_pool, problem_id, message_limit=12)
    missing = missing_for(snapshot, "challenge")
    assert missing  # where, since, standard
    _, second = llm.calls
    assert PROMPTS.for_phase("understand") in second.system
    record, transition = tool_results(second.messages)
    assert record["ok"] is True
    assert transition == {
        "ok": False,
        "error": "criteria_not_met",
        "detail": describe_missing(missing),
        "missing": missing,
    }
    # The second call continues the exchange: user, assistant with calls, two results.
    assert [m.role for m in second.messages] == ["user", "assistant", "tool", "tool"]
    assert fetch(db_pool, "select state, what from problems") == [("understand", FACTS["what"])]


def test_trace_records_each_proposal_with_its_target(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call(
                    "propose_transition",
                    {"target_state": "challenge", "reasoning": "razonamiento privado"},
                ),
            ),
            tool_calls_response(
                *facts_calls(),
                tool_call(
                    "propose_transition",
                    {"target_state": "challenge", "reasoning": "razonamiento privado"},
                    call_id="call_again",
                ),
            ),
            text_response("Pasamos a contrastar con datos."),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "Hay merma")

    (trace,) = traces(db_pool, problem_id)
    proposals = [t for t in trace["tool_calls"] if t["name"] == "propose_transition"]
    assert proposals == [
        {
            "name": "propose_transition",
            "ok": False,
            "error_code": "criteria_not_met",
            "target": "challenge",
            "missing": ["what", "where", "since", "standard"],
        },
        {
            "name": "propose_transition",
            "ok": True,
            "error_code": None,
            "target": "challenge",
            "missing": [],
        },
    ]
    assert "razonamiento privado" not in str(trace)


# --- 4. invalid JSON, then a valid retry ----------------------------------------------------


def test_invalid_json_is_not_executed_and_a_retry_works(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(invalid_tool_call("record_field", '{"field": "what", "value')),
            tool_calls_response(
                tool_call("record_field", {"field": "what", "value": FACTS["what"]}, call_id="c2")
            ),
            text_response("Anotado."),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "Hay merma")

    (parse_error,) = tool_results(llm.calls[1].messages)
    assert (parse_error["ok"], parse_error["error"]) == (False, "invalid_json")
    assert fetch(db_pool, "select what from problems") == [(FACTS["what"],)]
    (trace,) = traces(db_pool, problem_id)
    assert trace["tool_calls"] == [
        {"name": "record_field", "ok": False, "error_code": "invalid_json"},
        {"name": "record_field", "ok": True, "error_code": None},
    ]


def test_refused_arguments_reach_the_trace_as_codes_only(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    secret = "Valor confidencial del cliente"
    llm = FakeLLMProvider(
        [
            tool_calls_response(tool_call("record_field", {"field": "what", "value": secret * 40})),
            text_response("Anotado."),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "Hay merma")

    (trace,) = traces(db_pool, problem_id)
    assert trace["tool_calls"] == [
        {
            "name": "record_field",
            "ok": False,
            "error_code": "invalid_arguments",
            "argument_errors": ["value:maxLength"],
        }
    ]
    assert secret not in str(trace)


# --- 5. unknown and not-offered tools -----------------------------------------------------


def test_unknown_and_not_offered_tools_are_not_executed(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("borrar_caso", {}, call_id="c1"),
                tool_call(
                    "add_action",
                    {"description": "Calibrar", "owner": "Ana", "due_date": "2026-11-20"},
                    call_id="c2",
                ),
            ),
            text_response("Sigamos con el problema."),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "Hay merma")

    unknown, not_offered = tool_results(llm.calls[1].messages)
    assert (unknown["ok"], unknown["error"]) == (False, "unknown_tool")
    assert (not_offered["ok"], not_offered["error"]) == (False, "tool_not_offered")
    assert fetch(db_pool, "select count(*) from actions") == [(0,)]


# --- 6. the hop cap ----------------------------------------------------------------------


def test_second_transition_in_a_turn_is_refused(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    evidence = "El sensor de nivel marca 3 mm de más"
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                *facts_calls(),
                tool_call(
                    "propose_transition", {"target_state": "challenge", "reasoning": "hechos"}
                ),
            ),
            tool_calls_response(
                tool_call("log_event", {"event_type": "evidence", "content": evidence}),
                tool_call(
                    "propose_transition",
                    {"target_state": "analyse", "reasoning": "hay evidencia"},
                    call_id="call_second_hop",
                ),
            ),
            text_response("Analizaremos la causa en el próximo mensaje."),
        ]
    )

    result = make_engine(db_pool, llm).handle_turn(problem_id, "Todo el detalle de una vez")

    assert result.phase_after == "challenge"
    logged, refused = tool_results(llm.calls[2].messages)
    assert logged["ok"] is True
    assert (refused["ok"], refused["error"]) == (False, "phase_hop_limit")
    assert PROMPTS.for_phase("challenge") in llm.calls[2].system
    assert fetch(db_pool, "select state from problems") == [("challenge",)]
    assert fetch(
        db_pool,
        "select event_type, content, state_at_time from problem_events"
        " where event_type <> 'message'",
    ) == [("evidence", evidence, "challenge")]


def test_no_hops_allowed_keeps_the_phase(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                *facts_calls(),
                tool_call("propose_transition", {"target_state": "challenge", "reasoning": "x"}),
            ),
            text_response("En el próximo mensaje pasamos a los datos."),
        ]
    )
    engine = make_engine(db_pool, llm, settings=make_settings(max_phase_hops=0))

    result = engine.handle_turn(problem_id, "Hechos")

    assert result.phase_after == "understand"
    assert tool_results(llm.calls[1].messages)[-1]["error"] == "phase_hop_limit"


# --- 7. caps ----------------------------------------------------------------------------


def test_tool_round_cap_replies_with_the_fallback_and_keeps_changes(
    db_pool: ConnectionPool,
) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("record_field", {"field": "what", "value": FACTS["what"]}, call_id="a"),
                text="Apunto el problema.",
            ),
            tool_calls_response(
                tool_call("record_field", {"field": "where", "value": FACTS["where"]}, call_id="b")
            ),
        ]
    )
    engine = make_engine(db_pool, llm, settings=make_settings(max_tool_rounds=2))

    result = engine.handle_turn(problem_id, "Hay merma en la línea 2")

    assert len(llm.calls) == 2  # no third call
    assert result.capped
    assert result.reply == f"Apunto el problema.\n\n{FALLBACK_REPLY}"
    assert fetch(db_pool, "select what, where_ from problems") == [(FACTS["what"], FACTS["where"])]
    (trace,) = traces(db_pool, problem_id)
    assert (trace["capped"], trace["llm_calls"]) == (True, 2)
    assert fetch(db_pool, "select content from problem_events where role = 'assistant'") == [
        (result.reply,)
    ]


def test_timeout_is_checked_between_calls(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    ticks = iter([0.0, 95.0])
    llm = FakeLLMProvider(
        [tool_calls_response(tool_call("record_field", {"field": "what", "value": "Merma"}))]
    )
    engine = make_engine(db_pool, llm, monotonic=lambda: next(ticks, 95.0))

    result = engine.handle_turn(problem_id, "Hay merma")

    assert len(llm.calls) == 1
    assert result.capped and result.reply == FALLBACK_REPLY
    (trace,) = traces(db_pool, problem_id)
    assert (trace["capped"], trace["duration_ms"]) == (True, 95_000)
    assert fetch(db_pool, "select what from problems") == [("Merma",)]


# --- 8. LLM failure after a change: nothing persisted ---------------------------------------


def test_llm_failure_after_a_tool_change_persists_nothing(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = ScriptedThenFailing(
        [
            tool_calls_response(
                *facts_calls(),
                tool_call("propose_transition", {"target_state": "challenge", "reasoning": "x"}),
            )
        ],
        LLMUnavailableError("the provider is unavailable", status=503),
    )

    with pytest.raises(LLMUnavailableError):
        make_engine(db_pool, llm).handle_turn(problem_id, "Hechos completos")

    assert fetch(db_pool, "select state, what, version from problems") == [("understand", None, 0)]
    assert fetch(db_pool, "select count(*) from problem_events") == [(0,)]
    assert fetch(db_pool, "select count(*) from turn_traces") == [(0,)]


# --- 9. a concurrent turn on the same case ---------------------------------------------------


def test_concurrent_turn_conflicts_and_leaves_no_partial_writes(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)

    def other_turn() -> None:
        other = make_engine(db_pool, FakeLLMProvider([text_response("Respuesta del otro")]))
        other.handle_turn(problem_id, "Mensaje del otro")

    llm = BeforeFirstCall(
        FakeLLMProvider(
            [
                tool_calls_response(
                    tool_call("record_field", {"field": "what", "value": FACTS["what"]})
                ),
                text_response("Anotado."),
            ]
        ),
        other_turn,
    )

    with pytest.raises(CaseChanged):
        make_engine(db_pool, llm).handle_turn(problem_id, "Mi mensaje")

    assert fetch(db_pool, "select what, version from problems") == [(None, 1)]
    assert fetch(db_pool, "select content from problem_events order by id") == [
        ("Mensaje del otro",),
        ("Respuesta del otro",),
    ]
    assert len(traces(db_pool, problem_id)) == 1


# --- 10. retrieval ---------------------------------------------------------------------


@pytest.fixture
def search_spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    real = engine_module.search

    def spy(*args: Any, **kwargs: Any):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(engine_module, "search", spy)
    return calls


def test_no_retrieval_outside_the_retrieval_phases(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    store_chunks(db_pool, TENANT, ["Procedimiento de calibración de la llenadora"])
    embedder = FakeEmbedder(dimensions=SETTINGS.embedding_dimensions)
    llm = FakeLLMProvider([text_response("¿Dónde ocurre?")])

    make_engine(db_pool, llm, embedder=embedder).handle_turn(problem_id, "Hay merma")

    assert search_spy == [] and embedder.query_calls == []
    assert f"<{REFERENCE_TAG}>" not in llm.calls[0].system
    assert traces(db_pool, problem_id)[0]["retrieved"] == []


def test_retrieval_keeps_at_most_two_chunks_of_one_document(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    texts = [
        f"Guía de paradas cortas, apartado {n}: registra cada parada con su causa y duración."
        for n in range(1, 5)
    ]
    stored = store_chunks(db_pool, "ayo", texts)
    llm = FakeLLMProvider([text_response("Veamos las paradas.")])

    make_engine(db_pool, llm).handle_turn(problem_id, "¿Cómo analizo las paradas?")

    (trace,) = traces(db_pool, problem_id)[1:]
    retrieved = [UUID(r["chunk_id"]) for r in trace["retrieved"]]
    assert len(retrieved) == SETTINGS.retrieval_max_per_document == 2
    assert set(retrieved) <= set(stored)
    reference = llm.calls[0].system
    assert sum(f"apartado {n}:" in reference for n in range(1, 5)) == 2


def test_a_retrieved_documents_card_comes_before_its_chunks(
    db_pool: ConnectionPool, caplog: pytest.LogCaptureFixture
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", ["Guía de sellado: comprueba las mordazas al inicio del turno."])
    put_card(db_pool, make_doc_id("ayo", "ayo-guia.md"), source_key="ficha.md", markdown=FICHA)
    llm = FakeLLMProvider([text_response("Revisemos el sellado.")])
    caplog.set_level(logging.INFO)

    make_engine(db_pool, llm).handle_turn(problem_id, "¿Cómo compruebo el sellado?")

    system = llm.calls[0].system
    card = system.index("Ficha de «PRO-014 Control de sellado»:")
    apply_how = system.index("- Cómo aplicarlo: Como estándar")
    assert card < apply_how < system.index("[1] «PRO-014 Control de sellado»")
    assert system.count("Ficha de") == 1
    messages = [record.getMessage() for record in caplog.records]
    assert any("turn committed" in m and " cards=1 " in m for m in messages)
    assert not any("Como estándar" in m for m in messages)


def test_retrieval_in_analyse_searches_own_and_common_tenant_only(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    own = store_chunks(
        db_pool,
        TENANT,
        ["Calibración del sensor de nivel de la llenadora: comprobar el cero antes de cada turno."],
    )
    common = store_chunks(
        db_pool,
        "ayo",
        ["Método de los cinco porqués: preguntar por qué hasta llegar a la causa raíz."],
    )
    store_chunks(
        db_pool,
        "cliente-otro",
        ["Secreto industrial del cliente otro: la receta y los ajustes de su línea de envasado."],
    )
    embedder = FakeEmbedder(dimensions=SETTINGS.embedding_dimensions)
    llm = FakeLLMProvider([text_response("Revisemos la calibración.")])
    user_text = "¿Puede ser el sensor?"
    expected_query = build_query(load_snapshot(db_pool, problem_id, message_limit=12), user_text)

    make_engine(db_pool, llm, embedder=embedder).handle_turn(problem_id, user_text)

    (call,) = search_spy
    assert call["tenants"] == [TENANT, "ayo"]
    assert call["query"] == expected_query
    assert call["top_k"] == pool_size(SETTINGS.retrieval_top_k)
    assert call["min_similarity"] is None
    assert embedder.query_calls == [expected_query]
    system = llm.calls[0].system
    reference = system[system.index(f"<{REFERENCE_TAG}>") :]
    assert "Calibración del sensor de nivel" in reference
    assert "Método de los cinco porqués" in reference
    assert "Secreto industrial" not in system
    (trace,) = traces(db_pool, problem_id)[1:]
    assert {UUID(r["chunk_id"]) for r in trace["retrieved"]} == {*own, *common}
    assert trace["retrieval_error"] is None


def test_common_tenant_case_searches_it_once(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool, tenant="ayo")
    advance_case(db_pool, problem_id, "analyse")
    llm = FakeLLMProvider([text_response("Sigamos.")])

    make_engine(db_pool, llm).handle_turn(problem_id, "¿Qué método uso?")

    assert search_spy[0]["tenants"] == ["ayo"]


def test_embedding_failure_continues_without_knowledge(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    embedder = FailingEmbedder()
    llm = FakeLLMProvider([text_response("No puedo consultar la base ahora.")])
    ticks = iter(range(100))

    result = make_engine(
        db_pool, llm, embedder=embedder, monotonic=lambda: float(next(ticks))
    ).handle_turn(problem_id, "¿Causa?")

    assert result.reply == "No puedo consultar la base ahora."
    assert len(embedder.query_calls) == 1
    assert KNOWLEDGE_FAILED in llm.calls[0].system
    trace = traces(db_pool, problem_id)[-1]
    assert trace["retrieval_error"] == RETRIEVAL_EMBEDDING_FAILED
    assert trace["retrieved"] == []
    # The failed embedding's time counts as embedding: one tick of the clock (T23).
    assert (trace["embed_ms"], trace["search_ms"]) == (1000, 0)
    assert "unreachable" not in json.dumps(trace)


def test_hop_into_a_retrieving_phase_retrieves_once(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "challenge")
    store_chunks(
        db_pool,
        TENANT,
        ["Calibración del sensor de nivel: comprobar el cero de la sonda antes de cada turno."],
    )
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("log_event", {"event_type": "evidence", "content": "Marca 3 mm de más"}),
                tool_call("propose_transition", {"target_state": "analyse", "reasoning": "dato"}),
            ),
            text_response("Busquemos la causa."),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "El sensor marca de más")

    first, second = llm.calls
    assert f"<{REFERENCE_TAG}>" not in first.system
    assert "Calibración del sensor de nivel" in second.system
    (call,) = search_spy
    # The query is built after the hop, so it holds the evidence the turn just logged.
    assert "Marca 3 mm de más" in call["query"]
    assert len(traces(db_pool, problem_id)[-1]["retrieved"]) == 1


@pytest.fixture
def catalog_spy(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []
    real = engine_module.read_catalog

    def spy(pool: Any, tenants: list[str]) -> Any:
        calls.append(tenants)
        return real(pool, tenants)

    monkeypatch.setattr(engine_module, "read_catalog", spy)
    return calls


def test_the_catalog_is_read_once_and_shown_in_the_retrieval_phases(
    db_pool: ConnectionPool, catalog_spy: list[list[str]], caplog: pytest.LogCaptureFixture
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "challenge")
    store_chunks(db_pool, "ayo", ["Guía de sellado: comprueba las mordazas al inicio del turno."])
    put_card(db_pool, make_doc_id("ayo", "ayo-guia.md"), source_key="ficha.md", markdown=FICHA)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("log_event", {"event_type": "evidence", "content": "Fugas en 3 bolsas"}),
                tool_call("propose_transition", {"target_state": "analyse", "reasoning": "dato"}),
            ),
            tool_calls_response(
                tool_call("log_event", {"event_type": "hypothesis", "content": "Mordazas"})
            ),
            text_response("Busquemos la causa."),
        ]
    )
    caplog.set_level(logging.INFO)
    settings = make_settings(retrieval_catalog=True)

    make_engine(db_pool, llm, settings=settings).handle_turn(problem_id, "Hay fugas")

    challenge, *analyse = llm.calls
    assert "<catalogo>" not in challenge.system
    line = "- «PRO-014 Control de sellado» · tema: Control del sellado de bolsas en envasado"
    for call in analyse:
        assert line in call.system.cached
    assert analyse[0].system.cached == analyse[1].system.cached
    assert catalog_spy == [[TENANT, "ayo"]]
    messages = [record.getMessage() for record in caplog.records]
    assert any("turn committed" in m and m.endswith(" catalog=1") for m in messages)
    assert not any("sellado" in m for m in messages)


def test_the_catalog_is_on_by_default(
    db_pool: ConnectionPool, catalog_spy: list[list[str]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", ["Guía de sellado: comprueba las mordazas al inicio del turno."])
    put_card(db_pool, make_doc_id("ayo", "ayo-guia.md"), source_key="ficha.md", markdown=FICHA)
    llm = FakeLLMProvider([text_response("Veamos.")])

    make_engine(db_pool, llm).handle_turn(problem_id, "Hay fugas")

    assert SETTINGS.retrieval_catalog is True
    assert catalog_spy == [[TENANT, "ayo"]]
    assert "- «PRO-014 Control de sellado» · tema:" in llm.calls[0].system.cached


def test_no_catalog_when_the_setting_is_off(
    db_pool: ConnectionPool, catalog_spy: list[list[str]], caplog: pytest.LogCaptureFixture
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(db_pool, "ayo", ["Guía de sellado: comprueba las mordazas al inicio del turno."])
    put_card(db_pool, make_doc_id("ayo", "ayo-guia.md"), source_key="ficha.md", markdown=FICHA)
    llm = FakeLLMProvider([text_response("Veamos.")])
    caplog.set_level(logging.INFO)
    settings = make_settings(retrieval_catalog=False)

    make_engine(db_pool, llm, settings=settings).handle_turn(problem_id, "Hay fugas")

    assert catalog_spy == []
    assert "<catalogo>" not in llm.calls[0].system
    messages = [record.getMessage() for record in caplog.records]
    assert any("turn committed" in m and m.endswith(" catalog=0") for m in messages)


def test_hop_out_of_a_retrieving_phase_drops_the_knowledge(
    db_pool: ConnectionPool, search_spy: list[dict[str, Any]]
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    store_chunks(
        db_pool,
        TENANT,
        ["Calibración del sensor de nivel: comprobar el cero de la sonda antes de cada turno."],
    )
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("log_event", {"event_type": "validated_cause", "content": "Sensor"}),
                tool_call("propose_transition", {"target_state": "action", "reasoning": "ok"}),
            ),
            text_response("Definamos acciones."),
        ]
    )

    make_engine(db_pool, llm).handle_turn(problem_id, "Confirmado: era el sensor")

    first, second = llm.calls
    assert "Calibración del sensor de nivel" in first.system
    assert f"<{REFERENCE_TAG}>" not in second.system
    assert KNOWLEDGE_FAILED not in second.system
    assert len(search_spy) == 1


# --- 11. trace content ------------------------------------------------------------------


SENTINEL = "ZQX-CONTENIDO-PRIVADO"


def test_trace_and_log_hold_metrics_and_no_content(
    db_pool: ConnectionPool, caplog: pytest.LogCaptureFixture
) -> None:
    problem_id = new_case(db_pool)
    advance_case(db_pool, problem_id, "analyse")
    chunk_ids = store_chunks(
        db_pool, TENANT, [f"Fragmento de la guía de mantenimiento de la llenadora: {SENTINEL}"]
    )
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("log_event", {"event_type": "hypothesis", "content": SENTINEL}),
                tool_call("nada", {"x": SENTINEL}, call_id="c2"),
                text=f"Pienso {SENTINEL}",
                usage=Usage(
                    prompt_tokens=100,
                    completion_tokens=20,
                    total_tokens=120,
                    cost=0.25,
                    cached_tokens=80,
                    reasoning_tokens=12,
                ),
                model="modelo-a",
                upstream_provider="Proveedor-A",
                latency_ms=1830,
                attempts=2,
                generation_id="gen-a",
            ),
            text_response(
                f"Listo {SENTINEL}",
                usage=Usage(prompt_tokens=150, completion_tokens=30, total_tokens=180, cost=0.5),
                model="modelo-b",
            ),
        ]
    )
    caplog.set_level(logging.DEBUG)

    make_engine(db_pool, llm).handle_turn(problem_id, f"Mensaje {SENTINEL}")

    trace = traces(db_pool, problem_id)[-1]
    assert SENTINEL not in json.dumps(trace)
    assert (trace["prompt_tokens"], trace["completion_tokens"], trace["total_tokens"]) == (
        250,
        50,
        300,
    )
    assert trace["cost"] == pytest.approx(0.75)
    assert trace["model"] == "modelo-a,modelo-b"
    assert trace["llm_calls"] == 2
    assert trace["prompts_version"] == SETTINGS.prompts_version
    assert trace["tool_calls"] == [
        {"name": "log_event", "ok": True, "error_code": None},
        {"name": "nada", "ok": False, "error_code": "unknown_tool"},
    ]
    assert trace["calls"] == [
        {
            "phase": "analyse",
            "model": "modelo-a",
            "provider": "Proveedor-A",
            "latency_ms": 1830,
            "attempts": 2,
            "finish_reason": "tool_calls",
            "prompt_tokens": 100,
            "cached_tokens": 80,
            "completion_tokens": 20,
            "reasoning_tokens": 12,
            "cost": 0.25,
            "generation_id": "gen-a",
            "tool_calls": 2,
        },
        {
            "phase": "analyse",
            "model": "modelo-b",
            "provider": None,
            "latency_ms": 0,
            "attempts": 1,
            "finish_reason": "stop",
            "prompt_tokens": 150,
            "cached_tokens": None,
            "completion_tokens": 30,
            "reasoning_tokens": None,
            "cost": 0.5,
            "generation_id": None,
            "tool_calls": 0,
        },
    ]
    # analyse searched once: both times measured, as whole milliseconds.
    assert isinstance(trace["embed_ms"], int) and isinstance(trace["search_ms"], int)
    assert [UUID(r["chunk_id"]) for r in trace["retrieved"]] == chunk_ids
    assert all(set(r) == {"chunk_id", "similarity", "doc_id"} for r in trace["retrieved"])
    messages = [record.getMessage() for record in caplog.records]
    assert any("turn committed" in m and " embed_ms=" in m for m in messages)
    assert not any(SENTINEL in message for message in messages)


def test_trace_without_usage_has_no_token_counts(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    make_engine(db_pool, FakeLLMProvider([text_response("Hola")])).handle_turn(problem_id, "Hola")
    trace = traces(db_pool, problem_id)[0]
    assert (trace["total_tokens"], trace["cost"], trace["model"]) == (None, None, None)


# --- 12. a closed case ------------------------------------------------------------------


def test_closed_case_rejects_new_messages(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    with db_pool.connection() as conn:
        conn.execute(
            "update problems set state = 'closed', closed_at = now() where id = %s", (problem_id,)
        )
    llm = FakeLLMProvider()

    with pytest.raises(CaseClosed):
        make_engine(db_pool, llm).handle_turn(problem_id, "¿Seguimos?")

    assert llm.calls == []
    assert fetch(db_pool, "select count(*) from problem_events") == [(0,)]


def case_in_followup(pool: ConnectionPool) -> tuple[UUID, int]:
    """A case in `followup` with one pending action (added by an engine turn); returns the
    case and the action's id."""
    problem_id = new_case(pool)
    advance_case(pool, problem_id, "action")
    action = {"description": "Recalibrar el sensor", "owner": "Ana", "due_date": "2026-11-20"}
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call("add_action", action, call_id="c_add"),
                tool_call("propose_transition", {"target_state": "followup", "reasoning": "x"}),
            ),
            text_response("Plan acordado."),
        ]
    )
    make_engine(pool, llm).handle_turn(problem_id, "Ana, para el 20")
    ((action_id,),) = fetch(pool, "select id from actions where problem_id = %s", problem_id)
    return problem_id, action_id


def closing_calls(action_id: int) -> list:
    return [
        tool_call("update_action", {"action_id": action_id, "status": "done"}, call_id="c_up"),
        tool_call("propose_transition", {"target_state": "closed", "reasoning": "hecho"}),
    ]


def test_closing_the_case_ends_the_turn_without_another_call(db_pool: ConnectionPool) -> None:
    problem_id, action_id = case_in_followup(db_pool)
    llm = FakeLLMProvider([tool_calls_response(*closing_calls(action_id), text="Cierro el caso.")])

    result = make_engine(db_pool, llm).handle_turn(problem_id, "Ya está hecha")

    assert len(llm.calls) == 1
    assert (result.phase_before, result.phase_after) == ("followup", "closed")
    assert result.reply == "Cierro el caso."
    ((state, closed_at),) = fetch(
        db_pool, "select state, closed_at from problems where id = %s", problem_id
    )
    assert state == "closed" and closed_at is not None
    assert fetch(db_pool, "select status from actions where id = %s", action_id) == [("done",)]
    trace = traces(db_pool, problem_id)[-1]
    assert (trace["phase_before"], trace["phase_after"]) == ("followup", "closed")
    assert trace["llm_calls"] == 1 and not trace["capped"]
    assert [t["name"] for t in trace["tool_calls"]] == ["update_action", "propose_transition"]


def test_closing_without_text_replies_with_the_closing_message(db_pool: ConnectionPool) -> None:
    problem_id, action_id = case_in_followup(db_pool)
    llm = FakeLLMProvider([tool_calls_response(*closing_calls(action_id))])

    result = make_engine(db_pool, llm).handle_turn(problem_id, "Ya está hecha")

    assert result.reply == CLOSED_REPLY
    assert fetch(
        db_pool,
        "select content from problem_events where problem_id = %s and role = 'assistant'"
        " order by id desc limit 1",
        problem_id,
    ) == [(CLOSED_REPLY,)]


# --- 13. the per-phase model ------------------------------------------------------------


def test_model_by_phase_selects_the_model_per_call(db_pool: ConnectionPool) -> None:
    problem_id = new_case(db_pool)
    llm = FakeLLMProvider(
        [
            tool_calls_response(
                *facts_calls(),
                tool_call("propose_transition", {"target_state": "challenge", "reasoning": "x"}),
            ),
            text_response("¿Qué datos hay?"),
        ]
    )
    settings = make_settings(llm_model_by_phase={"challenge": "modelo/challenge"})

    make_engine(db_pool, llm, settings=settings).handle_turn(problem_id, "Hechos")

    assert [call.model for call in llm.calls] == [None, "modelo/challenge"]
