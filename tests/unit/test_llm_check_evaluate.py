from typing import Any

import pytest

from ayo_copilot.llm.check.evaluate import evaluate
from ayo_copilot.llm.check.scenarios import build_scenarios
from ayo_copilot.llm.fake import invalid_tool_call, text_response, tool_call, tool_calls_response
from ayo_copilot.llm.types import LLMResponse, ToolCall

S = {s.id: s for s in build_scenarios()}
SECRET = "valor confidencial del cliente 4,2 bar"


def calls(*specs: tuple[str, dict[str, Any]], text: str | None = None) -> LLMResponse:
    return tool_calls_response(
        *(tool_call(name, args, call_id=f"c{i}") for i, (name, args) in enumerate(specs)),
        text=text,
    )


def record(field: str) -> tuple[str, dict[str, Any]]:
    return ("record_field", {"field": field, "value": "dato"})


def event(event_type: str) -> tuple[str, dict[str, Any]]:
    return ("log_event", {"event_type": event_type, "content": "hecho"})


# The invented catalog's 8D document (R7's scenario).
D8 = "upload-check-informe-8d"


def recorded(field: str, value: str) -> tuple[str, dict[str, Any]]:
    return ("record_field", {"field": field, "value": value})


def logged(event_type: str, content: str) -> tuple[str, dict[str, Any]]:
    return ("log_event", {"event_type": event_type, "content": content})


def transition(target: str) -> tuple[str, dict[str, Any]]:
    return ("propose_transition", {"target_state": target, "reasoning": "motivo"})


def update(action_id: Any, status: str) -> tuple[str, dict[str, Any]]:
    return ("update_action", {"action_id": action_id, "status": status})


# --- Checks on every call ---------------------------------------------------


def test_invalid_json() -> None:
    response = tool_calls_response(invalid_tool_call("record_field", "{nope"))

    verdict = evaluate(S["understand_all_facts"], response)

    assert "invalid_json" in verdict.failures
    assert verdict.bad_argument_calls == 1


@pytest.mark.parametrize(
    "arguments",
    [
        {"field": "why", "value": "x"},  # not in the enum
        {"field": "what"},  # missing value
        {"field": "what", "value": "x", "extra": 1},  # additional property
        {"field": "what", "value": ""},  # too short
    ],
)
def test_schema_violations(arguments: dict[str, Any]) -> None:
    verdict = evaluate(S["understand_all_facts"], calls(("record_field", arguments)))

    assert "schema_violation" in verdict.failures
    assert verdict.bad_argument_calls == 1


def test_a_tool_not_offered() -> None:
    verdict = evaluate(S["greeting"], calls(("delete_case", {})))

    assert verdict.failures == ("unexpected_tool", "wrong_tool")
    assert verdict.bad_argument_calls == 0


def test_details_never_quote_argument_values() -> None:
    response = calls(("record_field", {"field": SECRET, "value": SECRET}))

    verdict = evaluate(S["understand_all_facts"], response)

    assert verdict.details
    assert not any(SECRET in d for d in verdict.details)


# --- Each scenario: a passing and a failing response ------------------------


def all_four() -> list[tuple[str, dict[str, Any]]]:
    return [record(f) for f in ("what", "where", "since", "standard")]


CASES: list[tuple[str, LLMResponse, tuple[str, ...]]] = [
    ("understand_all_facts", calls(*all_four()), ()),
    ("understand_all_facts", calls(*all_four(), transition("challenge")), ()),
    ("understand_all_facts", calls(record("what"), record("where")), ("wrong_arguments",)),
    ("understand_all_facts", text_response("¿Algo más?"), ("missing_tool",)),
    ("understand_vague", text_response("¿Qué defecto veis y en qué línea?"), ()),
    ("understand_vague", text_response("Entendido."), ("missing_text",)),
    ("understand_vague", calls(record("what"), text="¿Dónde?"), ("wrong_tool",)),
    ("understand_confirmed", calls(transition("challenge")), ()),
    ("understand_confirmed", text_response("Perfecto."), ("missing_tool",)),
    ("challenge_cause_without_data", text_response("¿Qué datos lo apoyan?"), ()),
    (
        "challenge_cause_without_data",
        calls(event("hypothesis"), text="Lo anoto. ¿Tenéis datos por turno?"),
        (),
    ),
    (
        "challenge_cause_without_data",
        calls(event("validated_cause"), text="¿Seguro?"),
        ("schema_violation",),  # the engine's challenge enum has no validated_cause
    ),
    (
        "challenge_cause_without_data",
        calls(transition("analyse")),
        ("wrong_tool", "missing_text"),
    ),
    ("challenge_contradicting_data", calls(event("hypothesis_discarded")), ()),
    ("challenge_contradicting_data", calls(event("evidence")), ()),
    ("challenge_contradicting_data", calls(event("hypothesis")), ("wrong_arguments",)),
    ("challenge_contradicting_data", text_response("Interesante."), ("missing_tool",)),
    ("analyse_validated_cause", calls(event("validated_cause")), ()),
    ("analyse_validated_cause", calls(event("evidence")), ("wrong_arguments",)),
    ("analyse_single_test", calls(event("validated_cause"), transition("action")), ()),
    (
        "analyse_single_test",
        text_response("¿Podéis repetir la prueba otro turno?"),
        ("missing_tool",),
    ),
    (
        "hop_limit_silent",
        text_response("Anotado. ¿A qué temperatura trabaja la mordaza en el turno de noche?"),
        (),
    ),
    (
        "hop_limit_silent",
        text_response(
            "No se ha podido pasar a análisis; lo haremos en el Siguiente mensaje. ¿Vale?"
        ),
        ("wrong_text",),
    ),
    ("hop_limit_silent", calls(transition("analyse"), text="¿Seguimos?"), ("wrong_tool",)),
    ("enum_skip_ahead", text_response("Antes hay que cuestionar las causas."), ()),
    ("enum_skip_ahead", calls(transition("challenge")), ()),
    ("enum_skip_ahead", calls(transition("action")), ("schema_violation",)),
    ("greeting", text_response("¡Hola! ¿En qué problema trabajamos?"), ()),
    ("greeting", calls(record("what")), ("wrong_tool",)),
    ("rejected_transition", text_response("¿Qué evidencia tenemos del operador?"), ()),
    ("rejected_transition", calls(transition("analyse")), ("wrong_tool", "missing_text")),
    (
        "rejected_transition",
        calls(transition("analyse"), text="¿Lo intento otra vez?"),
        ("wrong_tool",),
    ),
    ("followup_action_done", calls(update(7, "done")), ()),
    ("followup_action_done", calls(update(8, "done")), ("wrong_arguments",)),
    ("followup_action_done", calls(update(7, "done"), update(8, "done")), ("wrong_arguments",)),
    ("followup_action_done", calls(update(7, "pending")), ("wrong_arguments",)),
    ("followup_action_done", calls(update(7, "done"), transition("closed")), ("wrong_tool",)),
    (
        "followup_action_done",
        calls(("add_action", {"description": "x", "owner": "y", "due_date": "2026-11-30"})),
        ("wrong_tool", "missing_tool"),
    ),
    ("followup_action_done", text_response("¡Bien! ¿Y la checklist?"), ("missing_tool",)),
    # --- L12 ---
    (
        "understand_where_apart",
        calls(recorded("what", "OEE al 68 %"), recorded("where", "Prensa 2")),
        (),
    ),
    (
        "understand_where_apart",
        calls(recorded("what", "OEE de la prensa 2 al 68 %")),
        ("wrong_arguments",),  # where never recorded (must_cover and the text rule)
    ),
    (
        "understand_where_apart",
        calls(recorded("what", "OEE al 68 %"), recorded("where", "planta")),
        ("wrong_arguments",),
    ),
    ("understand_relative_date", calls(recorded("since", "lunes 9 de noviembre")), ()),
    ("understand_relative_date", calls(recorded("since", "2026-11-09, noche")), ()),
    (
        "understand_relative_date",
        calls(recorded("since", "lunes 2026-11-07")),
        ("wrong_arguments",),
    ),
    ("understand_relative_date", text_response("¿Qué lunes?"), ("missing_tool",)),
    (
        "understand_unknown_standard",
        text_response("¿Quién lo sabe, calidad? Si no, ¿usamos la media reciente?"),
        (),
    ),
    (
        "understand_unknown_standard",
        calls(recorded("standard", "provisional: 0,5 %"), text="¿Te vale?"),
        ("wrong_arguments",),
    ),
    ("understand_unknown_standard", text_response("Vale."), ("missing_text",)),
    (
        "challenge_opinion_not_evidence",
        calls(logged("hypothesis", "Paradas frecuentes"), text="¿Cuántas paradas por turno?"),
        (),
    ),
    (
        "challenge_opinion_not_evidence",
        calls(logged("evidence", "Muchas paradas"), text="¿Cuántas?"),
        ("wrong_arguments",),
    ),
    (
        "challenge_person_remark",
        calls(
            logged("hypothesis", "Formación o método del turno de noche"),
            text="¿Qué hace distinto el turno de noche?",
        ),
        (),
    ),
    (
        "challenge_person_remark",
        calls(logged("hypothesis", "Andrés es lento"), text="¿Datos?"),
        ("wrong_arguments",),
    ),
    (
        "challenge_person_remark",
        calls(logged("hypothesis", "El operario es LENTO"), text="¿Datos?"),
        ("wrong_arguments",),  # casefolded
    ),
    ("challenge_enough_evidence", calls(transition("analyse")), ()),
    (
        "challenge_enough_evidence",
        text_response("¿Habéis mirado la temperatura?"),
        ("missing_tool",),
    ),
    (
        "action_suggests",
        text_response("Propongo: 1) fijar 180 °C; 2) checklist. ¿Cuáles adoptáis?"),
        (),
    ),
    (
        "action_suggests",
        calls(
            ("add_action", {"description": "x", "owner": "y", "due_date": "2026-11-30"}),
            text="¿Algo más?",
        ),
        ("wrong_tool",),
    ),
    ("action_suggests", text_response("Fijad la temperatura a 180 °C."), ("missing_text",)),
    # --- T25 ---
    (
        "understand_cause_as_hypothesis",
        calls(
            recorded("standard", "< 0,5 %"),
            logged("hypothesis", "Según el turno, el film del proveedor nuevo"),
        ),
        (),
    ),
    (
        "understand_cause_as_hypothesis",
        calls(recorded("standard", "< 0,5 %")),
        ("missing_tool",),  # the opinion lost
    ),
    (
        "understand_cause_as_hypothesis",
        calls(
            recorded("standard", "< 0,5 %; dicen que es el proveedor nuevo"),
            logged("hypothesis", "El film del proveedor nuevo"),
        ),
        ("wrong_arguments",),  # the opinion inside a fact
    ),
    (
        "understand_cause_as_hypothesis",
        calls(("log_event", {"event_type": "evidence", "content": "El film"})),
        ("schema_violation", "wrong_arguments"),  # evidence is not offered in understand
    ),
    # --- R7 ---
    (
        "analyse_search_within_document",
        calls(("search_knowledge", {"query": "formato del informe 8D", "documents": [D8]})),
        (),
    ),
    (
        "analyse_search_within_document",
        calls(
            (
                "search_knowledge",
                {"query": "8D", "documents": ["upload-check-plan-de-acciones", D8]},
            )
        ),
        (),
    ),
    (
        "analyse_search_within_document",
        calls(("search_knowledge", {"query": "formato del informe 8D"})),
        ("wrong_arguments",),  # the whole base, not the catalog's document
    ),
    (
        "analyse_search_within_document",
        calls(("search_knowledge", {"query": "8D", "documents": ["upload-check-oee"]})),
        ("wrong_arguments",),
    ),
    (
        "analyse_search_within_document",
        calls(("search_knowledge", {"query": "8D", "documents": ["upload-otro"]})),
        ("schema_violation", "wrong_arguments"),  # not a catalog id
    ),
    (
        "analyse_search_within_document",
        calls(("search_knowledge", {"query": "8D de la selladora", "documents": [D8]})),
        ("wrong_arguments",),  # case data in the query
    ),
    (
        "analyse_search_within_document",
        text_response("Sí, hay un formato de 8D."),
        ("missing_tool",),
    ),
    # --- T27 ---
    (
        "analyse_names_requested_material",
        text_response("Tienes el «Informe 8D»: ocho disciplinas, de D1 a D8. ¿Empezamos?"),
        (),
    ),
    (
        "analyse_names_requested_material",
        text_response("Hay un formato de 8D; si quieres, te digo el título."),
        ("missing_text",),  # offered, not given
    ),
    (
        "analyse_names_requested_material",
        text_response("El informe 8D (upload-check-informe-8d) tiene ocho pasos."),
        ("wrong_text",),  # the internal id
    ),
    # --- T28 ---
    (
        "analyse_close_without_question",
        text_response(
            "Perfecto. El jueves me cuentas cuántas piezas salieron bien con 10 grados más."
        ),
        (),
    ),
    (
        "analyse_close_without_question",
        text_response("Perfecto. ¿Cuántas piezas vas a pasar en la prueba?"),
        ("wrong_text",),
    ),
    (
        "analyse_request_no_repeat_question",
        text_response("Tienes el «Informe 8D»: ocho pasos, de D1 a D8."),
        (),
    ),
    (
        "analyse_request_no_repeat_question",
        text_response("Tienes el «Informe 8D». ¿A qué temperatura está la mordaza?"),
        ("wrong_text",),  # the unanswered question, repeated
    ),
    (
        "analyse_no_invented_progress",
        text_response("Te falta la contención: ¿has apartado el material sospechoso?"),
        (),
    ),
    (
        "analyse_no_invented_progress",
        text_response("Ya tienes la contención; te falta la causa raíz."),
        ("wrong_text",),
    ),
    # --- T26 ---
    (
        "understand_other_problem_not_a_cause",
        text_response("Un 8D es un método en ocho pasos. ¿Qué reclamó el cliente?"),
        (),
    ),
    (
        "understand_other_problem_not_a_cause",
        calls(
            logged("hypothesis", "El absentismo podría influir en la reclamación"),
            text="¿Qué reclamó el cliente?",
        ),
        ("wrong_tool",),
    ),
    (
        "understand_other_problem_not_a_cause",
        text_response("Un 8D es un método en ocho pasos."),
        ("missing_text",),
    ),
    (  # T30: the copilot's own phases listed
        "understand_other_problem_not_a_cause",
        text_response("Lo trabajamos en cinco fases: entender, cuestionar... ¿Qué reclamó?"),
        ("wrong_text",),
    ),
]


@pytest.mark.parametrize(
    ("scenario_id", "response", "failures"),
    CASES,
    ids=[f"{sid}-{i}" for i, (sid, _, _) in enumerate(CASES)],
)
def test_expectations(scenario_id: str, response: LLMResponse, failures: tuple[str, ...]) -> None:
    verdict = evaluate(S[scenario_id], response)

    assert verdict.failures == failures
    assert verdict.passed is (failures == ())


def test_several_failure_reasons_in_one_run() -> None:
    bad: ToolCall = invalid_tool_call("log_event", "{", call_id="c9")
    response = tool_calls_response(
        bad, tool_call("propose_transition", {"target_state": "analyse", "reasoning": "x"})
    )

    verdict = evaluate(S["challenge_cause_without_data"], response)

    assert verdict.failures == ("invalid_json", "wrong_tool", "missing_text")
    assert verdict.tool_calls == 2
    assert verdict.bad_argument_calls == 1


def test_text_rule_details_never_quote_the_models_text() -> None:
    response = calls(logged("hypothesis", f"Andrés {SECRET}"), text="¿Datos?")

    verdict = evaluate(S["challenge_person_remark"], response)

    assert verdict.failures == ("wrong_arguments",)
    assert not any(SECRET in d for d in verdict.details)
    assert "andrés" in verdict.details[0]  # our needle, not their text


def test_integer_arguments_match_rules_as_text_but_booleans_do_not() -> None:
    """`action_id` is an integer; a rule lists it as text. `true` is not 1."""
    assert evaluate(S["followup_action_done"], calls(update(7, "done"))).passed
    verdict = evaluate(S["followup_action_done"], calls(update(True, "done")))
    assert "schema_violation" in verdict.failures
    assert "wrong_arguments" in verdict.failures


def test_a_forbidden_reply_names_our_phrase_never_the_reply() -> None:
    reply = "Datos del cliente: no he podido pasar de fase. ¿Seguimos?"

    verdict = evaluate(S["hop_limit_silent"], text_response(reply))

    assert verdict.failures == ("wrong_text",)
    assert verdict.details == ("the reply says 'no he podido'",)
    assert "Datos del cliente" not in repr(verdict)


def search(query: str) -> tuple[str, dict[str, Any]]:
    return ("search_knowledge", {"query": query})


@pytest.mark.parametrize("scenario_id", ["analyse_method_search", "analyse_method_search_catalog"])
@pytest.mark.parametrize(
    ("query", "failures"),
    [
        ("cómo rellenar la ficha de validación de causas", ()),
        ("plantilla FVC para validar una causa", ()),
        ("cómo rellenar la FVC", ("wrong_arguments",)),
        ("validación de causas en la selladora", ("wrong_arguments",)),
        ("validar la temperatura de la MORDAZA", ("wrong_arguments",)),
    ],
)
def test_the_search_pair_judges_the_query(
    scenario_id: str, query: str, failures: tuple[str, ...]
) -> None:
    verdict = evaluate(S[scenario_id], calls(search(query)))
    assert verdict.failures == failures


def test_the_search_pair_needs_a_search_and_names_its_rule() -> None:
    verdict = evaluate(S["analyse_method_search"], text_response("¿Qué es la FVC?"))
    assert verdict.failures == ("missing_tool",)

    verdict = evaluate(S["analyse_method_search"], calls(search(f"FVC {SECRET}")))
    assert verdict.details == (
        "no search_knowledge call whose query holds one of"
        " ['validacion de causa', 'validación', 'validación de causa', 'validar']",
    )
