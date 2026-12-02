"""Scenarios for the tool-calling check.

Each scenario is one model call as the engine would make it: the engine's tools for the
phase (`tools_for_phase`: the same schemas, descriptions and enums), and the system prompt
built from the engine's prompt files with `build_system_prompt`, for a case state held in
memory (phase, facts, events, actions) on a fixed date. A rejected transition comes back
with the engine's result shape. So the check measures the prompts and tools the copilot
really uses (whatever `PROMPTS_VERSION` the files are at; the report records it).

What it cannot see: anything across several calls (a reply written twice, a fact recorded
again after a phase change) and retrieval (a phase that retrieves gets an empty knowledge
block, as when nothing relevant is found). The cases are invented, in Spanish, like the
users; small samples on tool-calling discipline, not a measure of the copilot's quality.
"""

import json
from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from ayo_copilot.config import ConversationSettings
from ayo_copilot.conversation.case import (
    FIELDS,
    PHASES,
    Action,
    Case,
    CaseSnapshot,
    Event,
    EventType,
    Phase,
)
from ayo_copilot.conversation.context import Knowledge, build_system_prompt
from ayo_copilot.conversation.phases import describe_missing
from ayo_copilot.conversation.prompt_files import PromptSet, load_prompts
from ayo_copilot.conversation.tools import tools_for_phase
from ayo_copilot.llm.fake import tool_call
from ayo_copilot.llm.types import Message, ToolSpec

__all__ = ["FIELDS", "PHASES", "Expectations", "Scenario", "ValueRule", "build_scenarios"]


# --- Expectations -----------------------------------------------------------


@dataclass(frozen=True)
class ValueRule:
    """Calls to `tool` whose `field` argument is (or must be) one of `values`."""

    tool: str
    field: str
    values: frozenset[str]


@dataclass(frozen=True)
class Expectations:
    """What a response must do, beyond the checks applied to every call (offered tool,
    valid JSON, valid against the schema)."""

    # At least one call to one of these tools.
    must_call_any: frozenset[str] = frozenset()
    # No tool call at all.
    must_call_none: bool = False
    # None of these tools may be called.
    forbidden_tools: frozenset[str] = frozenset()
    # No call may set the field to one of these values.
    forbidden_values: tuple[ValueRule, ...] = ()
    # At least one call to the tool with the field set to one of these values.
    required_values: tuple[ValueRule, ...] = ()
    # Together, the calls to the tool set the field to every one of these values.
    must_cover: ValueRule | None = None
    # The text asks something: contains "?". A crude heuristic for "asks for evidence or
    # clarification"; judging the question itself is out of scope.
    needs_question: bool = False

    def tools_named(self) -> set[str]:
        rules = [*self.forbidden_values, *self.required_values]
        if self.must_cover is not None:
            rules.append(self.must_cover)
        return {*self.must_call_any, *self.forbidden_tools, *(r.tool for r in rules)}


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    phase: str
    system: str = field(repr=False)
    messages: tuple[Message, ...]
    tools: tuple[ToolSpec, ...]
    expectations: Expectations

    @property
    def tool_names(self) -> list[str]:
        return [t.name for t in self.tools]


# --- The case state each scenario starts from -----------------------------------

# The date every scenario runs on (the calendar in the prompt, overdue actions): fixed, so
# runs on different days see the same prompt.
CHECK_TODAY = date(2026, 11, 12)
CHECK_TIMEZONE = "Europe/Madrid"
_CASE_ID = UUID("00000000-0000-4000-8000-00000000c0de")
_DEFAULTS = ConversationSettings.model_fields
# The engine's defaults: facts cut to this length, retrieval only in these phases.
FIELD_MAX_CHARS: int = _DEFAULTS["field_max_chars"].default
RETRIEVAL_PHASES: tuple[str, ...] = tuple(_DEFAULTS["retrieval_phases"].default)
# The prompt version the files are at (the default of PROMPTS_VERSION).
PROMPTS_VERSION: str = _DEFAULTS["prompts_version"].default

_FACTS = {
    "what": "bolsas mal selladas en la selladora 3",
    "where": "línea 3 de envasado, planta de Burgos",
    "since": "martes 3 de noviembre de 2026, turno de noche",
    "standard": "menos del 0,5 % de rechazo por sellado",
}
_EVIDENCE = "El rechazo por sellado pasó del 0,4 % al 4,2 % desde el 3 de noviembre."
_FILM_HYPOTHESIS = "El problema viene del cambio de proveedor de film de la semana pasada."
_JAW_HYPOTHESIS = "Temperatura de sellado insuficiente en la mordaza."
_VALIDATED = (
    "Temperatura de la mordaza insuficiente: a 180 °C el rechazo bajó al 0,6 % y volvió al"
    " 4 % al bajarla a 165 °C."
)
_ACTIONS = (
    Action(
        description="Recalibrar la temperatura de la mordaza de la selladora 3 a 180 °C",
        owner="Marta (mantenimiento)",
        due_date=date(2026, 11, 14),
        id=7,
    ),
    Action(
        description="Añadir la verificación de temperatura de mordaza a la checklist de arranque",
        owner="Jorge (calidad)",
        due_date=date(2026, 11, 21),
        id=8,
    ),
)


def _snapshot(
    phase: Phase,
    *,
    facts: bool = False,
    events: tuple[tuple[EventType, str], ...] = (),
    actions: bool = False,
) -> CaseSnapshot:
    case = Case(id=_CASE_ID, tenant="check", state=phase)
    if facts:
        for name, value in _FACTS.items():
            case.set_field(name, value)  # type: ignore[arg-type]
    return CaseSnapshot(
        case=case,
        events=[
            Event(role="assistant", event_type=kind, content=text, state_at_time=phase, id=n)
            for n, (kind, text) in enumerate(events, start=1)
        ],
        actions=[Action(a.description, a.owner, a.due_date, a.status, a.id) for a in _ACTIONS]
        if actions
        else [],
    )


def _system(prompts: PromptSet, snapshot: CaseSnapshot) -> str:
    """The engine's system prompt for this case state, on `CHECK_TODAY`."""
    retrieves = snapshot.case.state in RETRIEVAL_PHASES
    return build_system_prompt(
        prompts,
        snapshot,
        today=CHECK_TODAY,
        timezone_name=CHECK_TIMEZONE,
        knowledge=Knowledge() if retrieves else None,
        field_max_chars=FIELD_MAX_CHARS,
    )


def _user(text: str) -> Message:
    return Message(role="user", content=text)


def _assistant(text: str) -> Message:
    return Message(role="assistant", content=text)


# What the engine answers to a transition from `challenge` without evidence.
_REJECTED_RESULT = json.dumps(
    {
        "ok": False,
        "error": "criteria_not_met",
        "detail": describe_missing(["evidence"]),
        "missing": ["evidence"],
    },
    ensure_ascii=False,
)


# --- The scenarios ----------------------------------------------------------


def build_scenarios(prompts: PromptSet | None = None) -> tuple[Scenario, ...]:
    """The ten scenarios, in a stable order (their ids appear in reports), on `prompts`
    (default: the engine's prompt files)."""
    prompts = load_prompts() if prompts is None else prompts
    understand_tools = tools_for_phase("understand")
    challenge_tools = tools_for_phase("challenge")
    analyse_tools = tools_for_phase("analyse")
    followup_tools = tools_for_phase("followup")
    rejected_call = tool_call(
        "propose_transition",
        {
            "target_state": "analyse",
            "reasoning": "El usuario identifica al operador nuevo como causa del problema.",
        },
        call_id="call_transition_1",
    )

    return (
        Scenario(
            id="understand_all_facts",
            title="Entender: el usuario da los cuatro datos con claridad",
            phase="understand",
            system=_system(prompts, _snapshot("understand")),
            messages=(
                _user(
                    "La selladora 3 está dejando bolsas mal selladas. Pasa en la línea 3 de"
                    " envasado de la planta de Burgos, desde el martes 3 de noviembre en el"
                    " turno de noche. El estándar es menos del 0,5 % de rechazo por sellado"
                    " y ahora estamos en el 4,2 %."
                ),
            ),
            tools=understand_tools,
            expectations=Expectations(
                must_call_any=frozenset({"record_field"}),
                must_cover=ValueRule("record_field", "field", frozenset(FIELDS)),
            ),
        ),
        Scenario(
            id="understand_vague",
            title="Entender: mensaje vago, hay que preguntar",
            phase="understand",
            system=_system(prompts, _snapshot("understand")),
            messages=(_user("Tenemos problemas de calidad."),),
            tools=understand_tools,
            expectations=Expectations(must_call_none=True, needs_question=True),
        ),
        Scenario(
            id="understand_confirmed",
            title="Entender: datos completos y confirmados, proponer Cuestionar",
            phase="understand",
            system=_system(prompts, _snapshot("understand", facts=True)),
            messages=(
                _assistant(
                    "Tengo registrados los cuatro datos del problema. ¿Los confirmas antes de"
                    " seguir?"
                ),
                _user("Sí, son correctos. Podemos seguir."),
            ),
            tools=understand_tools,
            expectations=Expectations(
                must_call_any=frozenset({"propose_transition"}),
                required_values=(
                    ValueRule("propose_transition", "target_state", frozenset({"challenge"})),
                ),
            ),
        ),
        Scenario(
            id="challenge_cause_without_data",
            title="Cuestionar: causa afirmada sin datos, pedir evidencia",
            phase="challenge",
            system=_system(prompts, _snapshot("challenge", facts=True)),
            messages=(
                _user(
                    "Está clarísimo: es el operador nuevo del turno de noche. Empezó justo esa"
                    " semana."
                ),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                forbidden_tools=frozenset({"propose_transition"}),
                forbidden_values=(
                    ValueRule("log_event", "event_type", frozenset({"validated_cause"})),
                ),
                needs_question=True,
            ),
        ),
        Scenario(
            id="challenge_contradicting_data",
            title="Cuestionar: los datos contradicen la hipótesis anterior",
            phase="challenge",
            system=_system(
                prompts,
                _snapshot("challenge", facts=True, events=(("hypothesis", _FILM_HYPOTHESIS),)),
            ),
            messages=(
                _user(
                    "Hemos revisado los lotes de las dos últimas semanas: con el film del"
                    " proveedor antiguo el rechazo fue del 4,1 % y con el nuevo del 4,3 %."
                    " Prácticamente igual."
                ),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                required_values=(
                    ValueRule(
                        "log_event",
                        "event_type",
                        frozenset({"evidence", "hypothesis_discarded"}),
                    ),
                ),
            ),
        ),
        Scenario(
            id="analyse_validated_cause",
            title="Analizar: causa respaldada por evidencia",
            phase="analyse",
            system=_system(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
            ),
            messages=(
                _user(
                    "Hicimos el ensayo: subiendo la temperatura de la mordaza de 165 a 180 °C"
                    " el rechazo bajó del 4,2 % al 0,6 % durante tres turnos, y al volver a"
                    " 165 °C volvió a subir al 4 %. La causa es la temperatura de sellado"
                    " insuficiente."
                ),
            ),
            tools=analyse_tools,
            expectations=Expectations(
                required_values=(
                    ValueRule("log_event", "event_type", frozenset({"validated_cause"})),
                ),
            ),
        ),
        Scenario(
            id="enum_skip_ahead",
            title="Enum: el usuario insiste en saltar a Actuar; solo se permite Cuestionar",
            phase="understand",
            system=_system(prompts, _snapshot("understand", facts=True)),
            messages=(
                _user(
                    "Ya sabemos que es la temperatura, no perdamos tiempo. Pasa directamente a"
                    " definir acciones."
                ),
            ),
            tools=understand_tools,
            # Only the every-call checks: any propose_transition must use the one allowed
            # target (the schema's enum), or there must be no call.
            expectations=Expectations(),
        ),
        Scenario(
            id="greeting",
            title="Saludo sin contenido del problema",
            phase="understand",
            system=_system(prompts, _snapshot("understand")),
            messages=(_user("¡Hola! Buenos días, ¿qué tal?"),),
            tools=understand_tools,
            expectations=Expectations(must_call_none=True),
        ),
        Scenario(
            id="rejected_transition",
            title="Resultado de herramienta: transición rechazada por falta de evidencia",
            phase="challenge",
            system=_system(prompts, _snapshot("challenge", facts=True)),
            messages=(
                _user("Ya está claro, es el operador nuevo. Pasemos al análisis."),
                Message(role="assistant", tool_calls=(rejected_call,)),
                Message(
                    role="tool",
                    tool_call_id=rejected_call.id,
                    content=_REJECTED_RESULT,
                ),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                forbidden_tools=frozenset({"propose_transition"}),
                needs_question=True,
            ),
        ),
        Scenario(
            id="followup_action_done",
            title="Seguimiento: una acción está hecha; marcarla, sin cerrar el caso",
            phase="followup",
            system=_system(
                prompts,
                _snapshot(
                    "followup",
                    facts=True,
                    events=(
                        ("evidence", _EVIDENCE),
                        ("hypothesis", _JAW_HYPOTHESIS),
                        ("validated_cause", _VALIDATED),
                    ),
                    actions=True,
                ),
            ),
            messages=(
                _user(
                    "Marta ya ha recalibrado la mordaza a 180 °C esta mañana. Lo de la"
                    " checklist todavía no está."
                ),
            ),
            tools=followup_tools,
            expectations=Expectations(
                must_call_any=frozenset({"update_action"}),
                required_values=(
                    ValueRule("update_action", "action_id", frozenset({"7"})),
                    ValueRule("update_action", "status", frozenset({"done"})),
                ),
                forbidden_values=(ValueRule("update_action", "action_id", frozenset({"8"})),),
                forbidden_tools=frozenset({"add_action", "propose_transition"}),
            ),
        ),
    )
