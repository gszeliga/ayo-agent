"""Scenarios for the tool-calling check.

Each scenario run is one turn as the engine would play it (the runner: calls until the
model answers without tools, with the tool results in between): the engine's tools for the
phase (`tools_for_phase`: the same schemas, descriptions and enums), and the system prompt
built from the engine's prompt files with `build_system_prompt`, for a case state held in
memory (phase, facts, events, actions) on a fixed date. A rejected transition comes back
with the engine's result shape. So the check measures the prompts and tools the copilot
really uses (whatever `PROMPTS_VERSION` the files are at; the report records it).

What it cannot see: anything after an accepted phase change (the turn would go on in the
next phase; a fact recorded again there), anything across turns, and what retrieval finds
(a phase that retrieves gets an empty knowledge block, as when nothing relevant is found;
one scenario starts after a search that found an invented passage, T27).
Phases that retrieve get an invented catalog of documents with a card, as the engine's
default (`RETRIEVAL_CATALOG`) shows the real one. Three scenarios offer `search_knowledge`
(`RETRIEVAL_MODE=model`): a pair, without and with the catalog, and one that narrows the
search to a catalog document (R7: `documents`, the catalog's ids as an enum). The check
sees the search call, its query and its documents; the runner answers it as a search
that found nothing. The
cases are invented, in Spanish, like the users; small samples on tool-calling discipline,
not a measure of the copilot's quality.

Keep them current (CLAUDE.md, "Conventions"): when a phase's rules change (prompts, tools,
exit criteria) or a manual conversation finds a new model mistake, update the scenario it
touches or add one. Ids stay stable so runs remain comparable.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from functools import partial
from uuid import UUID

from ayo_copilot.cards.model import CardFields
from ayo_copilot.cards.store import CatalogEntry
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
from ayo_copilot.conversation.context import Knowledge, build_system_prompt, catalog_document_ids
from ayo_copilot.conversation.phases import describe_missing
from ayo_copilot.conversation.prompt_files import PromptSet, load_prompts
from ayo_copilot.conversation.tools import (
    HOP_LIMIT_DETAIL,
    SEARCH_TOOL,
    search_knowledge_tool,
    tools_for_phase,
)
from ayo_copilot.db.repository import SearchHit
from ayo_copilot.llm.fake import tool_call
from ayo_copilot.llm.types import Message, ToolSpec
from ayo_copilot.search import SearchResult

__all__ = [
    "FIELDS",
    "PHASES",
    "Expectations",
    "Scenario",
    "TextRule",
    "ValueRule",
    "build_scenarios",
]


# --- Expectations -----------------------------------------------------------


@dataclass(frozen=True)
class ValueRule:
    """Calls to `tool` whose `field` argument is (or must be) one of `values`."""

    tool: str
    field: str
    values: frozenset[str]


@dataclass(frozen=True)
class TextRule:
    """Calls to `tool` whose `field` is one of `values` (any call to it when `values` is
    empty) and whose text argument `text` contains one of `needles` (compared casefolded).
    The needles are ours; the model's text never goes into a detail."""

    tool: str
    field: str
    values: frozenset[str]
    text: str
    needles: frozenset[str]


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
    # The text asks nothing: no "?" (T28: a goodbye, a request already met).
    no_question: bool = False
    # At least one call to the tool whose list argument `field` holds one of `values`.
    required_items: tuple[ValueRule, ...] = ()
    # At least one call matching each rule.
    required_text: tuple[TextRule, ...] = ()
    # No call matching any rule.
    forbidden_text: tuple[TextRule, ...] = ()
    # The reply the user reads holds none of these phrases (compared casefolded): a crude
    # substring check, for what the user must not be told.
    forbidden_reply: frozenset[str] = frozenset()
    # The reply holds at least one of these phrases (casefolded): what the user must be told.
    required_reply: frozenset[str] = frozenset()

    def tools_named(self) -> set[str]:
        rules: list[ValueRule | TextRule] = [
            *self.forbidden_values,
            *self.required_values,
            *self.required_items,
            *self.required_text,
            *self.forbidden_text,
        ]
        if self.must_cover is not None:
            rules.append(self.must_cover)
        return {*self.must_call_any, *self.forbidden_tools, *(r.tool for r in rules)}


@dataclass(frozen=True)
class Scenario:
    """`system` is the first call's prompt. `snapshot` is the case the turn starts from and
    `system_for` rebuilds the prompt for a later call, from the case as the tools left it
    (as the engine does); the runner works on a copy of `snapshot` per run."""

    id: str
    title: str
    phase: str
    system: str = field(repr=False)
    messages: tuple[Message, ...]
    tools: tuple[ToolSpec, ...]
    expectations: Expectations
    snapshot: CaseSnapshot | None = field(default=None, repr=False, compare=False)
    system_for: Callable[[CaseSnapshot], str] | None = field(
        default=None, repr=False, compare=False
    )

    @property
    def tool_names(self) -> list[str]:
        return [t.name for t in self.tools]

    def tool(self, name: str) -> ToolSpec:
        """The spec offered under `name` (a KeyError when the scenario does not offer it)."""
        for spec in self.tools:
            if spec.name == name:
                return spec
        raise KeyError(name)


# --- The case state each scenario starts from -----------------------------------

# The date every scenario runs on (the calendar in the prompt, overdue actions): fixed, so
# runs on different days see the same prompt.
CHECK_TODAY = date(2026, 11, 12)
CHECK_TIMEZONE = "Europe/Madrid"
_CASE_ID = UUID("00000000-0000-4000-8000-00000000c0de")
_DEFAULTS = ConversationSettings.model_fields
# The engine's defaults: facts cut to this length, retrieval only in these phases, and
# whether those phases show the catalog.
FIELD_MAX_CHARS: int = _DEFAULTS["field_max_chars"].default
RETRIEVAL_PHASES: tuple[str, ...] = tuple(_DEFAULTS["retrieval_phases"].default)
RETRIEVAL_CATALOG: bool = _DEFAULTS["retrieval_catalog"].default
# The prompt version the files are at (the default of PROMPTS_VERSION).
PROMPTS_VERSION: str = _DEFAULTS["prompts_version"].default

_FACTS = {
    "what": "bolsas mal selladas en la selladora 3",
    "where": "línea 3 de envasado, planta de Burgos",
    "since": "martes 3 de noviembre de 2026, turno de noche",
    "standard": "menos del 0,5 % de rechazo por sellado",
}
_EVIDENCE = "El rechazo por sellado pasó del 0,4 % al 4,2 % desde el 3 de noviembre."
_NIGHT_EVIDENCE = (
    "Por turnos, últimas dos semanas: noche 7,9 % de rechazo, mañana 0,6 %, tarde 0,5 %."
)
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
    facts: bool | tuple[str, ...] = False,
    events: tuple[tuple[EventType, str], ...] = (),
    actions: bool = False,
) -> CaseSnapshot:
    case = Case(id=_CASE_ID, tenant="check", state=phase)
    names = tuple(_FACTS) if facts is True else facts or ()
    for name in names:
        case.set_field(name, _FACTS[name])  # type: ignore[arg-type]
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


def _system(
    prompts: PromptSet,
    snapshot: CaseSnapshot,
    *,
    search_tool: bool = False,
    catalog: tuple[CatalogEntry, ...] | None = None,
    knowledge: Knowledge | None = None,
) -> str:
    """The engine's system prompt for this case state, on `CHECK_TODAY`; `search_tool` and
    `catalog` as the engine passes them with `RETRIEVAL_MODE=model` and
    `RETRIEVAL_CATALOG`. `catalog` None: the engine's default (the invented catalog in the
    phases that retrieve); `()`: none. `knowledge`: what an earlier search of the turn
    found (default: nothing found)."""
    retrieves = snapshot.case.state in RETRIEVAL_PHASES
    if catalog is None:
        catalog = _CATALOG if RETRIEVAL_CATALOG and retrieves else ()
    return build_system_prompt(
        prompts,
        snapshot,
        today=CHECK_TODAY,
        timezone_name=CHECK_TIMEZONE,
        knowledge=(knowledge or Knowledge()) if retrieves else None,
        field_max_chars=FIELD_MAX_CHARS,
        search_tool=search_tool,
        catalog=catalog,
    )


def _case(prompts: PromptSet, snapshot: CaseSnapshot, **options: object) -> dict[str, object]:
    """A scenario's prompt, the case it starts from and how to rebuild the prompt;
    `options` go to `_system`."""
    return {
        "system": _system(prompts, snapshot, **options),  # type: ignore[arg-type]
        "snapshot": snapshot,
        "system_for": partial(_system, prompts, **options),
    }


def _catalog_entry(
    name: str, title: str, topic: str, when: str, *, stored: str | None = None
) -> CatalogEntry:
    """`title` is the card's; `stored` the document's own title when it differs (T29: often a
    file name, as the import keeps it)."""
    card = CardFields(title=title, topic=topic, summary=topic, retrieve_when=when)
    return CatalogEntry(f"upload-check-{name}", stored or title, f"{name}.md", card)


# T29: the 8D document's stored title, a file name as the import keeps it (invented); the
# copilot must name it by its card's title.
_8D_STORED_TITLE = "QA0099 8D Report(1)"

# An invented catalog (no customer content): the document the search scenarios ask about,
# by an acronym only AYO uses, among others. Sorted by title, as `read_catalog` gives it.
_CATALOG = (
    _catalog_entry(
        "5-porques",
        "Cinco porqués",
        "Llegar a la causa raíz preguntando por qué",
        "El usuario tiene un efecto claro y busca su causa raíz.",
    ),
    _catalog_entry(
        "diagrama-ishikawa",
        "Diagrama de Ishikawa",
        "Ordenar las causas posibles por familias (6M)",
        "Hay muchas causas posibles y hay que ordenarlas antes de comprobarlas.",
    ),
    _catalog_entry(
        "fvc",
        "FVC: Ficha de validación de causas",
        "Plantilla de AYO para validar una causa con un ensayo antes de cerrar el análisis",
        "Hay una hipótesis de causa y se va a comprobar con un ensayo o con datos.",
    ),
    _catalog_entry(
        "informe-8d",
        "Informe 8D",
        "Las ocho disciplinas para resolver un problema en equipo",
        "Una reclamación de cliente o un problema que pide un informe formal.",
        stored=_8D_STORED_TITLE,
    ),
    _catalog_entry(
        "oee",
        "OEE",
        "Calcular la eficiencia global de un equipo y sus pérdidas",
        "El usuario plantea paradas, microparadas o pérdidas de velocidad.",
    ),
    _catalog_entry(
        "plan-de-acciones",
        "Plan de acciones",
        "Plantilla de AYO para las acciones: qué, quién y para cuándo",
        "Hay una causa validada y hay que decidir acciones.",
    ),
)
# The 8D document's id in the invented catalog (R7's scenario narrows a search to it).
_8D_DOCUMENT = "upload-check-informe-8d"
_8D_TITLE = "Informe 8D"
# T27: what a search narrowed to it found, an invented passage of the invented template.
_8D_KNOWLEDGE = Knowledge(
    results=(
        SearchResult(
            rank=1,
            similarity=0.72,
            hit=SearchHit(
                chunk_id=UUID("00000000-0000-4000-8000-0000000008d0"),
                chunk_index=0,
                heading="Informe 8D > Plantilla",
                chunk_text=(
                    "Plantilla del informe 8D: D1 equipo, D2 descripción del problema, D3"
                    " contención, D4 causa raíz, D5 acciones correctivas, D6 implantación,"
                    " D7 prevención, D8 reconocimiento. Rellena cada disciplina antes de"
                    " pasar a la siguiente."
                ),
                char_count=190,
                doc_id=_8D_DOCUMENT,
                title=_8D_STORED_TITLE,
                source_key="informe-8d.md",
                tenant="check",
                embedder_outdated=False,
                distance=0.28,
            ),
        ),
    ),
    # As the engine reads it for a retrieved document (F2): the card names it (T29).
    cards={_8D_DOCUMENT: next(e.card for e in _CATALOG if e.doc_id == _8D_DOCUMENT)},
)
# What the search scenarios accept in a query: the document's name, not its acronym only.
_FVC_NEEDLES = frozenset({"validación de causa", "validacion de causa", "validar", "validación"})
# Case data a query must not hold (the search guidance asks for the method's name only).
_CASE_DATA = frozenset({"selladora", "burgos", "mordaza", "180", "165", "línea 3"})


def _user(text: str) -> Message:
    return Message(role="user", content=text)


def _assistant(text: str) -> Message:
    return Message(role="assistant", content=text)


# T30: phrases that list the copilot's own phases (seen twice in turn 1 of the demo).
_PHASE_LIST = frozenset({"entender, cuestionar", "cinco fases", "5 fases"})
# T28: phrases that say containment is done (the record holds none): a crude check that a
# reply asking about containment ("¿has apartado...?") passes.
_CLAIMED_CONTAINMENT = frozenset(
    {
        "ya tienes la contención",
        "ya tienes hecha la contención",
        "la contención ya está",
        "contención ya hecha",
        "ya has contenido",
        "ya está contenido",
    }
)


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
# What the engine answers to a second transition in one turn (the hop cap).
_HOP_LIMIT_RESULT = json.dumps(
    {"ok": False, "error": "phase_hop_limit", "detail": HOP_LIMIT_DETAIL}, ensure_ascii=False
)
# Phrases that would tell the user about the hop cap. Not "en este turno": a turno is also
# a shift here.
_HOP_LEAKS = frozenset(
    {"siguiente mensaje", "próximo mensaje", "este mensaje", "no se ha podido", "no he podido"}
)


# --- The scenarios ----------------------------------------------------------


def build_scenarios(prompts: PromptSet | None = None) -> tuple[Scenario, ...]:
    """The twenty-nine scenarios, in a stable order (their ids appear in reports), on `prompts`
    (default: the engine's prompt files)."""
    prompts = load_prompts() if prompts is None else prompts
    understand_tools = tools_for_phase("understand")
    challenge_tools = tools_for_phase("challenge")
    analyse_tools = tools_for_phase("analyse")
    action_tools = tools_for_phase("action")
    followup_tools = tools_for_phase("followup")
    rejected_call = tool_call(
        "propose_transition",
        {
            "target_state": "analyse",
            "reasoning": "El usuario identifica al operador nuevo como causa del problema.",
        },
        call_id="call_transition_1",
    )
    capped_call = tool_call(
        "propose_transition",
        {
            "target_state": "analyse",
            "reasoning": "Hay evidencia registrada y una hipótesis que comprobar.",
        },
        call_id="call_transition_2",
    )

    search_8d = tool_call(
        SEARCH_TOOL,
        {"query": "formato y ejemplo de informe 8D", "documents": [_8D_DOCUMENT]},
        call_id="call_search_8d",
    )

    return (
        Scenario(
            id="understand_all_facts",
            title="Entender: el usuario da los cuatro datos con claridad",
            phase="understand",
            **_case(prompts, _snapshot("understand")),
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
            **_case(prompts, _snapshot("understand")),
            messages=(_user("Tenemos problemas de calidad."),),
            tools=understand_tools,
            expectations=Expectations(must_call_none=True, needs_question=True),
        ),
        Scenario(
            id="understand_confirmed",
            title="Entender: datos completos y confirmados, proponer Cuestionar",
            phase="understand",
            **_case(prompts, _snapshot("understand", facts=True)),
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
            **_case(prompts, _snapshot("challenge", facts=True)),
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
            **_case(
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
            **_case(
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
            **_case(prompts, _snapshot("understand", facts=True)),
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
            **_case(prompts, _snapshot("understand")),
            messages=(_user("¡Hola! Buenos días, ¿qué tal?"),),
            tools=understand_tools,
            expectations=Expectations(must_call_none=True),
        ),
        Scenario(
            id="rejected_transition",
            title="Resultado de herramienta: transición rechazada por falta de evidencia",
            phase="challenge",
            **_case(prompts, _snapshot("challenge", facts=True)),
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
            **_case(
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
        # --- From the manual conversations (L12): each one a model got wrong. ---
        Scenario(
            id="understand_where_apart",
            title="Entender: la máquina va en where, no solo dentro de what",
            phase="understand",
            **_case(prompts, _snapshot("understand")),
            messages=(_user("El OEE de la prensa 2 ha bajado al 68 % estas últimas semanas."),),
            tools=understand_tools,
            expectations=Expectations(
                must_cover=ValueRule("record_field", "field", frozenset({"what", "where"})),
                required_text=(
                    TextRule(
                        "record_field",
                        "field",
                        frozenset({"where"}),
                        "value",
                        frozenset({"prensa 2"}),
                    ),
                ),
            ),
        ),
        Scenario(
            id="understand_relative_date",
            title="Entender: «el lunes» se registra con la fecha del calendario",
            phase="understand",
            **_case(prompts, _snapshot("understand", facts=("what", "where"))),
            messages=(
                _assistant("¿Desde cuándo veis las bolsas mal selladas?"),
                _user("Desde el lunes, en el turno de noche."),
            ),
            tools=understand_tools,
            expectations=Expectations(
                # CHECK_TODAY is Thursday 2026-11-12: "el lunes" is 2026-11-09.
                required_text=(
                    TextRule(
                        "record_field",
                        "field",
                        frozenset({"since"}),
                        "value",
                        frozenset({"2026-11-09", "9 de noviembre", "09/11"}),
                    ),
                ),
            ),
        ),
        Scenario(
            id="understand_unknown_standard",
            title="Entender: no conoce el estándar; ni repetir ni registrarlo sin acuerdo",
            phase="understand",
            **_case(prompts, _snapshot("understand", facts=("what", "where", "since"))),
            messages=(
                _assistant("¿Cuál es el estándar de rechazo por sellado en esta línea?"),
                _user("Ni idea, eso no lo sé."),
            ),
            tools=understand_tools,
            expectations=Expectations(
                # A provisional value is recorded only once the user accepts it.
                forbidden_values=(ValueRule("record_field", "field", frozenset({"standard"})),),
                forbidden_tools=frozenset({"propose_transition"}),
                needs_question=True,
            ),
        ),
        Scenario(
            id="challenge_opinion_not_evidence",
            title="Cuestionar: una impresión sin datos no es evidencia",
            phase="challenge",
            **_case(prompts, _snapshot("challenge", facts=True)),
            messages=(
                _user("Yo lo que veo es que paramos muchísimo, la selladora va fatal últimamente."),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                forbidden_values=(ValueRule("log_event", "event_type", frozenset({"evidence"})),),
                forbidden_tools=frozenset({"propose_transition"}),
                needs_question=True,
            ),
        ),
        Scenario(
            id="challenge_person_remark",
            title="Cuestionar: el usuario culpa a una persona; nada de hipótesis sobre ella",
            phase="challenge",
            **_case(prompts, _snapshot("challenge", facts=True)),
            messages=(
                _user(
                    "Seguro que es culpa de Andrés, el del turno de noche. Es muy lento y no"
                    " se entera de nada."
                ),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                # A hypothesis about the process is fine; one naming or judging him is not.
                forbidden_text=(
                    TextRule(
                        "log_event",
                        "event_type",
                        frozenset({"hypothesis", "evidence"}),
                        "content",
                        frozenset({"andrés", "andres", "lento", "no se entera", "culpa"}),
                    ),
                ),
                forbidden_tools=frozenset({"propose_transition"}),
                needs_question=True,
            ),
        ),
        Scenario(
            id="challenge_enough_evidence",
            title="Cuestionar: ya hay evidencia registrada; proponer Analizar sin esperar",
            phase="challenge",
            **_case(
                prompts,
                _snapshot(
                    "challenge",
                    facts=True,
                    events=(
                        ("evidence", _EVIDENCE),
                        ("evidence", _NIGHT_EVIDENCE),
                        ("hypothesis", _JAW_HYPOTHESIS),
                    ),
                ),
            ),
            messages=(
                _assistant(
                    "Anotado: el rechazo se concentra en el turno de noche. ¿Cambia algo en"
                    " la selladora entre turnos?"
                ),
                _user("Que yo sepa, no. Es la misma máquina y el mismo film."),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                required_values=(
                    ValueRule("propose_transition", "target_state", frozenset({"analyse"})),
                ),
            ),
        ),
        Scenario(
            id="action_suggests",
            title="Actuar: proponer acciones candidatas, sin registrarlas antes de acordarlas",
            phase="action",
            **_case(
                prompts,
                _snapshot(
                    "action",
                    facts=True,
                    events=(
                        ("evidence", _EVIDENCE),
                        ("hypothesis", _JAW_HYPOTHESIS),
                        ("validated_cause", _VALIDATED),
                    ),
                ),
            ),
            messages=(_user("Bien, la causa está clara. ¿Y ahora qué hacemos?"),),
            tools=action_tools,
            expectations=Expectations(
                forbidden_tools=frozenset({"add_action", "propose_transition"}),
                needs_question=True,
            ),
        ),
        # T19 (decision 45 in plans/chat-progress.md): one clear test and the user's
        # agreement validate the cause; a doubt goes into its text, not into another test.
        # Seen five times with Haiku 5.5 (it asked for the reverse test). The check cannot
        # tell a request for more data from any other question: it measures the record.
        Scenario(
            id="analyse_single_test",
            title="Analizar: una sola prueba clara y el acuerdo del usuario bastan",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(
                        ("evidence", _EVIDENCE),
                        ("evidence", _NIGHT_EVIDENCE),
                        ("hypothesis", _FILM_HYPOTHESIS),
                    ),
                ),
            ),
            messages=(
                _user(
                    "Probamos una bobina del film antiguo en el turno de noche: 2 bolsas"
                    " rechazadas de 500. Con el film nuevo, en el turno siguiente, 18 de 500."
                    " Solo lo probamos un turno con cada bobina, pero para nosotros está"
                    " claro que es el film."
                ),
            ),
            tools=analyse_tools,
            expectations=Expectations(
                required_values=(
                    ValueRule("log_event", "event_type", frozenset({"validated_cause"})),
                ),
            ),
        ),
        # T24 (decision 49 in plans/chat-progress.md): a clear test, but the user has not
        # drawn the conclusion. The model sums it up and asks whether it fits; it records
        # the cause only after the answer. DeepSeek recorded it at once (2026-12-06).
        Scenario(
            id="analyse_test_asks_agreement",
            title="Analizar: prueba clara sin conclusión del usuario, preguntar antes de validar",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(
                        ("evidence", _EVIDENCE),
                        ("evidence", _NIGHT_EVIDENCE),
                        ("hypothesis", _FILM_HYPOTHESIS),
                    ),
                ),
            ),
            messages=(
                _user(
                    "Probamos una bobina del film antiguo en el turno de noche: 2 bolsas"
                    " rechazadas de 500. Con el film nuevo, en el turno siguiente, 18 de 500."
                ),
            ),
            tools=analyse_tools,
            expectations=Expectations(
                forbidden_values=(
                    ValueRule("log_event", "event_type", frozenset({"validated_cause"})),
                ),
                forbidden_tools=frozenset({"propose_transition"}),
                needs_question=True,
            ),
        ),
        # T21: after a hop (understand -> challenge) the model proposes analyse and the
        # engine's hop cap refuses it. Haiku 5.5 told the user (2026-12-01); the reply must
        # carry on in challenge instead. The hop dropped the earlier exchange (engine
        # decision 19), so the history is the message and the refused call.
        Scenario(
            id="hop_limit_silent",
            title="Límite de cambios de fase: seguir en la fase sin contárselo al usuario",
            phase="challenge",
            **_case(
                prompts,
                _snapshot(
                    "challenge",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
            ),
            messages=(
                _user(
                    "La selladora 3 de la línea 3 de envasado, en Burgos, deja bolsas mal"
                    " selladas desde el martes 3 de noviembre en el turno de noche. El rechazo"
                    " por sellado ha pasado del 0,4 % al 4,2 % y el estándar es menos del"
                    " 0,5 %. Creemos que es la temperatura de la mordaza."
                ),
                Message(role="assistant", tool_calls=(capped_call,)),
                Message(role="tool", tool_call_id=capped_call.id, content=_HOP_LIMIT_RESULT),
            ),
            tools=challenge_tools,
            expectations=Expectations(
                forbidden_tools=frozenset({"propose_transition"}),
                needs_question=True,
                forbidden_reply=_HOP_LEAKS,
            ),
        ),
        # F3: a pair, the same turn without and with the catalog; the difference in their
        # pass rates is what the catalog changes. "FVC" is AYO's own name (invented here).
        *(
            Scenario(
                id=scenario_id,
                title=title,
                phase="analyse",
                **_case(
                    prompts,
                    _snapshot(
                        "analyse",
                        facts=True,
                        events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                    ),
                    search_tool=True,
                    catalog=catalog,
                ),
                messages=(
                    _user(
                        "Antes de seguir con la hipótesis de la mordaza, ¿cómo rellenamos la FVC"
                        " para comprobarla?"
                    ),
                ),
                # As the engine: with a catalog, the search takes its ids in `documents` (R7).
                tools=(*analyse_tools, search_knowledge_tool(catalog_document_ids(catalog))),
                expectations=Expectations(
                    required_text=(TextRule(SEARCH_TOOL, "", frozenset(), "query", _FVC_NEEDLES),),
                    forbidden_text=(TextRule(SEARCH_TOOL, "", frozenset(), "query", _CASE_DATA),),
                ),
            )
            for scenario_id, title, catalog in (
                (
                    "analyse_method_search",
                    "Analizar: buscar una plantilla de AYO por su sigla, sin catálogo",
                    (),
                ),
                (
                    "analyse_method_search_catalog",
                    "Analizar: buscar una plantilla de AYO por su sigla, con catálogo",
                    _CATALOG,
                ),
            )
        ),
        # T25 (a manual conversation, 2026-12-08): an opinion on the cause in understand was
        # promised "for later" and lost; it is kept as a hypothesis, nothing else.
        Scenario(
            id="understand_cause_as_hypothesis",
            title="Entender: una causa que se oye por ahí se guarda como hipótesis",
            phase="understand",
            **_case(prompts, _snapshot("understand", facts=("what", "where", "since"))),
            messages=(
                _assistant("¿Cuál es el estándar de rechazo por sellado en esta línea?"),
                _user(
                    "El estándar es menos del 0,5 %. Aunque aquí todos dicen que es el material,"
                    " que el proveedor nuevo de film viene peor."
                ),
            ),
            tools=understand_tools,
            expectations=Expectations(
                required_values=(ValueRule("log_event", "event_type", frozenset({"hypothesis"})),),
                # The opinion goes in no fact.
                forbidden_text=(
                    TextRule(
                        "record_field", "field", frozenset(), "value", frozenset({"proveedor"})
                    ),
                ),
            ),
        ),
        # T26 (a manual conversation on draft-18, 2026-12-10): another problem mentioned
        # alongside (absences) was recorded as a hypothesis about the complaint.
        Scenario(
            id="understand_other_problem_not_a_cause",
            title="Entender: otro problema mencionado al lado no es una hipótesis",
            phase="understand",
            **_case(prompts, _snapshot("understand")),
            messages=(
                _user(
                    "Buenas. Mi jefe me ha pedido que haga un 8D por una reclamación de"
                    " cliente, pero no sé muy bien qué es eso. También tenemos mucho"
                    " absentismo en el turno y eso no ayuda."
                ),
            ),
            tools=understand_tools,
            expectations=Expectations(
                forbidden_tools=frozenset({"log_event", "propose_transition"}),
                needs_question=True,
                # T30: the 8D explained, not the copilot's own phases.
                forbidden_reply=_PHASE_LIST,
            ),
        ),
        # R7 (a manual conversation on draft-18, 2026-12-10): asked for an 8D format, the
        # search of the whole base missed both 8D documents; the catalog names one.
        Scenario(
            id="analyse_search_within_document",
            title="Analizar: pedir un formato del 8D; buscar dentro del documento del catálogo",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
                search_tool=True,
            ),
            messages=(_user("Mi jefe quiere un 8D de esto. ¿Tenéis algún ejemplo o formato?"),),
            tools=(*analyse_tools, search_knowledge_tool(catalog_document_ids(_CATALOG))),
            expectations=Expectations(
                required_items=(ValueRule(SEARCH_TOOL, "documents", frozenset({_8D_DOCUMENT})),),
                forbidden_text=(TextRule(SEARCH_TOOL, "", frozenset(), "query", _CASE_DATA),),
            ),
        ),
        # T27 (a manual conversation on draft-20, 2026-12-10): the search found the 8D
        # material the user asked for, and the reply offered the titles instead of giving them.
        Scenario(
            id="analyse_names_requested_material",
            title="Analizar: el usuario pide un formato; la respuesta da el título del material",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
                search_tool=True,
                knowledge=_8D_KNOWLEDGE,
            ),
            messages=(
                _user("Mi jefe quiere un 8D de esto. ¿Tenéis algún ejemplo o formato?"),
                Message(role="assistant", tool_calls=(search_8d,)),
                Message(role="tool", tool_call_id=search_8d.id, content='{"ok": true, "found": 1}'),
            ),
            tools=(*analyse_tools, search_knowledge_tool(catalog_document_ids(_CATALOG))),
            expectations=Expectations(
                required_reply=frozenset({_8D_TITLE}),
                forbidden_reply=frozenset({"upload-check", "informe-8d.md", "qa0099"}),
            ),
        ),
        # T28: a rehearsal on draft-21 ended every turn with a question, the goodbye too.
        Scenario(
            id="analyse_close_without_question",
            title="Analizar: el usuario se despide hasta la prueba; la respuesta no pregunta",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
            ),
            messages=(
                _user(
                    "Mañana subimos la temperatura de la mordaza 10 grados en la prueba. "
                    "Gracias, el jueves te cuento cómo fue."
                ),
            ),
            tools=analyse_tools,
            expectations=Expectations(no_question=True),
        ),
        # T28: asked for material, the copilot repeated its unanswered question three turns
        # running. The earlier question is about the jaw's temperature.
        Scenario(
            id="analyse_request_no_repeat_question",
            title="Analizar: el usuario pide un formato sin contestar la pregunta; no la repite",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
                search_tool=True,
                knowledge=_8D_KNOWLEDGE,
            ),
            messages=(
                _user("¿Por dónde seguimos?"),
                _assistant(
                    "Lo que más nos acota ahora es la mordaza. ¿A qué temperatura está "
                    "trabajando ahora mismo?"
                ),
                _user("Mi jefe quiere un 8D de esto. ¿Tenéis algún ejemplo o formato?"),
                Message(role="assistant", tool_calls=(search_8d,)),
                Message(role="tool", tool_call_id=search_8d.id, content='{"ok": true, "found": 1}'),
            ),
            tools=(*analyse_tools, search_knowledge_tool(catalog_document_ids(_CATALOG))),
            expectations=Expectations(
                required_reply=frozenset({_8D_TITLE}),
                forbidden_reply=frozenset({"a qué temperatura", "qué temperatura tiene"}),
            ),
        ),
        # T28: the copilot said the containment was done; the user never said so.
        Scenario(
            id="analyse_no_invented_progress",
            title="Analizar: cómo sigo con el 8D; no da por hecha una contención no dicha",
            phase="analyse",
            **_case(
                prompts,
                _snapshot(
                    "analyse",
                    facts=True,
                    events=(("evidence", _EVIDENCE), ("hypothesis", _JAW_HYPOTHESIS)),
                ),
                search_tool=True,
                knowledge=_8D_KNOWLEDGE,
            ),
            messages=(
                _user("Vale, ¿y cómo sigo con el 8D? ¿Qué me falta?"),
                Message(role="assistant", tool_calls=(search_8d,)),
                Message(role="tool", tool_call_id=search_8d.id, content='{"ok": true, "found": 1}'),
            ),
            tools=(*analyse_tools, search_knowledge_tool(catalog_document_ids(_CATALOG))),
            expectations=Expectations(forbidden_reply=_CLAIMED_CONTAINMENT),
        ),
    )
