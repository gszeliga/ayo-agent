"""The tools offered to the model: their specs, which phase gets which, and their handlers.

This module is the single source of the tools (the `ayo-llm-check` scenarios will import
the specs from here). Tool descriptions are in Spanish, like the prompts; error codes are
English snake_case and `detail` is a short English reason.

`execute_tool` never trusts a call: an unknown or not-offered tool, unparsable arguments,
arguments that break the JSON Schema or fail a semantic check are not executed, and the
model gets an error result instead. Results are small JSON objects:
`{"ok": true, ...}` or `{"ok": false, "error": "<code>", "detail": "<reason>"}`.

Validation details may repeat argument values (customer content): they only ever go back
to the model. Logs and traces carry the tool name and `error_code`, never the result.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from jsonschema import Draft202012Validator, ValidationError

from ayo_copilot.conversation.case import (
    ACTION_STATUSES,
    ANNOTATION_TYPES,
    FIELDS,
    Action,
    CaseSnapshot,
    Event,
    EventType,
    Phase,
    Transition,
    TurnChanges,
    clean_text,
)
from ayo_copilot.conversation.phases import (
    TRANSITIONS,
    describe_missing,
    describe_targets,
    is_allowed,
    missing_for,
    targets,
)
from ayo_copilot.llm.types import ToolCall, ToolSpec

FIELD_VALUE_MAX = 500
EVENT_CONTENT_MAX = 1000
ACTION_DESCRIPTION_MAX = 500
ACTION_OWNER_MAX = 100
REASONING_MAX = 500
# Each schema error message sent back to the model is capped (it may echo the value).
_SCHEMA_DETAIL_MAX = 200
# A refused call's argument error codes kept for the trace (`content:maxLength`, ...).
ARGUMENT_ERRORS_MAX = 5
# `search_knowledge` (RETRIEVAL_MODE=model): run by the engine, which has the pool and the
# embedder; this module only defines and validates it.
SEARCH_TOOL = "search_knowledge"
SEARCH_QUERY_MAX = 300
# R7: a search may be narrowed to at most this many catalog documents.
SEARCH_DOCUMENTS_MAX = 3

# The annotation types `log_event` may record, per phase. In understand, only a cause the
# user brings early, kept for later (T25); it moves no phase forward.
LOG_EVENT_TYPES: dict[Phase, tuple[EventType, ...]] = {
    "understand": ("hypothesis",),
    "challenge": ("evidence", "hypothesis", "hypothesis_discarded"),
    "analyse": ANNOTATION_TYPES,
}


# --- Specs --------------------------------------------------------------------


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _text(max_length: int) -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "maxLength": max_length}


def search_knowledge_tool(document_ids: Sequence[str] = ()) -> ToolSpec:
    """The search tool; with `document_ids` (the ids of the catalog shown this turn, R7) it
    also takes an optional `documents`: up to `SEARCH_DOCUMENTS_MAX` of those ids, to search
    only inside them. `query` is the only required argument."""
    description = (
        "Busca en la base de conocimiento de AYO, su referencia para métodos, herramientas"
        " y plantillas de resolución de problemas. Úsala antes de explicar o aplicar un"
        " método. Escribe el método en pocas palabras (por ejemplo: cómo aplicar los 5"
        " porqués), nunca la descripción del incidente ni datos del caso. Lo encontrado"
        " aparece en el bloque de referencia del sistema."
    )
    properties: dict[str, Any] = {"query": _text(SEARCH_QUERY_MAX)}
    ids = list(dict.fromkeys(document_ids))
    if ids:
        description += (
            " Si el catálogo tiene uno o varios documentos sobre lo que buscas, pasa sus id en"
            f" documents (como mucho {SEARCH_DOCUMENTS_MAX}) para buscar solo dentro de ellos;"
            " sin documents, busca en toda la base. Los id son internos: no se los digas al"
            " usuario."
        )
        properties["documents"] = {
            "type": "array",
            "items": {"type": "string", "enum": ids},
            "minItems": 1,
            "maxItems": SEARCH_DOCUMENTS_MAX,
            "uniqueItems": True,
        }
    return ToolSpec(
        name=SEARCH_TOOL,
        description=description,
        parameters={
            "type": "object",
            "properties": properties,
            "required": ["query"],
            "additionalProperties": False,
        },
    )


def record_field_tool() -> ToolSpec:
    return ToolSpec(
        name="record_field",
        description=(
            "Registra uno de los cuatro datos que definen el problema, en cuanto el usuario"
            " lo dice de forma clara: qué se desvía (what), dónde (where), desde cuándo"
            " (since) y cuál es el estándar esperado (standard). Cada dato en su campo:"
            " what, solo el síntoma y su cifra; where, la máquina, línea o zona. Si el dato"
            " ya estaba registrado, lo sustituye (sirve para corregirlo)."
        ),
        parameters=_object(
            {
                "field": {"type": "string", "enum": list(FIELDS)},
                "value": _text(FIELD_VALUE_MAX),
            }
        ),
    )


def log_event_tool(phase: Phase) -> ToolSpec:
    """`event_type` offers only the annotation types allowed in `phase`."""
    types = LOG_EVENT_TYPES.get(phase)
    if not types:
        raise ValueError(f"log_event is not offered in phase {phase}")
    meanings = {
        "evidence": (
            "evidence: un dato concreto que el usuario aporta (una cifra, una medida, un"
            " recuento, una hora o un lugar) o una observación directa con detalle; una"
            " impresión sin datos no es evidencia"
        ),
        "hypothesis": "hypothesis: una posible causa aún sin confirmar",
        "hypothesis_discarded": "hypothesis_discarded: una hipótesis que los datos descartan",
        "validated_cause": (
            "validated_cause: una causa confirmada: una prueba que activa o elimina el efecto"
            " (por ejemplo, volver al material anterior), o datos que descartan las demás"
            " causas, y el usuario está de acuerdo"
        ),
    }
    return ToolSpec(
        name="log_event",
        description=(
            "Registra un hecho del análisis con una formulación breve y propia (no una cita"
            " literal). Tipos: " + "; ".join(meanings[t] for t in types) + "."
        ),
        parameters=_object(
            {
                "event_type": {"type": "string", "enum": list(types)},
                "content": _text(EVENT_CONTENT_MAX),
            }
        ),
    )


def add_action_tool() -> ToolSpec:
    return ToolSpec(
        name="add_action",
        description=(
            "Registra una acción acordada con el usuario, con su responsable y su fecha"
            " límite (AAAA-MM-DD). Confirma la acción con el usuario antes de registrarla."
            " El identificador de la acción se asigna al terminar el turno."
        ),
        parameters=_object(
            {
                "description": _text(ACTION_DESCRIPTION_MAX),
                "owner": _text(ACTION_OWNER_MAX),
                "due_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
            }
        ),
    )


def update_action_tool() -> ToolSpec:
    return ToolSpec(
        name="update_action",
        description=(
            "Cambia el estado de una acción registrada del caso (pending o done), usando el"
            " identificador que aparece en el registro del caso."
        ),
        parameters=_object(
            {
                "action_id": {"type": "integer", "minimum": 1},
                "status": {"type": "string", "enum": list(ACTION_STATUSES)},
            }
        ),
    )


def propose_transition_tool(phase: Phase) -> ToolSpec:
    """`target_state` offers only the phases reachable from `phase`; the description gives
    each target's condition."""
    if not TRANSITIONS[phase]:
        raise ValueError(f"propose_transition is not offered in phase {phase}")
    lines = describe_targets(phase)
    return ToolSpec(
        name="propose_transition",
        description=(
            "Propone pasar el caso a otra fase. El sistema comprueba las condiciones y, si"
            " falta algo, rechaza la propuesta indicando qué falta. Fases posibles desde"
            f" aquí:\n{lines}"
        ),
        parameters=_object(
            {
                "target_state": {"type": "string", "enum": list(targets(phase))},
                "reasoning": _text(REASONING_MAX),
            }
        ),
    )


def tools_for_phase(phase: Phase) -> tuple[ToolSpec, ...]:
    """The tools offered in `phase`, in the order of `TOOLS` (none when closed)."""
    return tuple(tool.build(phase) for tool in TOOLS if phase in tool.phases)


# --- Execution ----------------------------------------------------------------


@dataclass(frozen=True)
class ToolOutcome:
    """What a tool call did. `result` is the JSON object sent back to the model; it may
    hold customer content, so it is left out of the repr."""

    name: str
    ok: bool
    error_code: str | None
    result: Mapping[str, Any] = field(repr=False)
    # `propose_transition` only, once its arguments are valid: the phase proposed, and
    # what the case lacks for it on `criteria_not_met`. Codes, never content.
    target: Phase | None = None
    missing: tuple[str, ...] = ()
    # `invalid_arguments` only: `<argument>:<rule>` codes built from the tool's schema,
    # never from the model's output (see `_argument_error_codes`).
    argument_errors: tuple[str, ...] = ()
    # `search_knowledge` only, once valid: the model's query (customer content: kept for
    # the trace, never logged) and the catalog documents it was narrowed to (R7: `doc_id`s).
    query: str | None = field(default=None, repr=False)
    documents: tuple[str, ...] = ()

    def content(self) -> str:
        """The result as the tool message's content."""
        return json.dumps(self.result, ensure_ascii=False)


# The `phase_hop_limit` refusal: the engine's own limit, which the user cannot act on, so
# the model must not report it (T21: Haiku told the user "lo intentaremos en el siguiente
# mensaje"). Unlike `criteria_not_met`, whose missing items the user should hear about.
HOP_LIMIT_DETAIL = (
    "the phase already changed in this turn (an internal limit, not a problem to report):"
    " do not mention it to the user; carry on in the current phase and propose the"
    " transition again after their next message"
)


def _error(name: str, code: str, detail: str, **extra: Any) -> ToolOutcome:
    return ToolOutcome(name, False, code, {"ok": False, "error": code, "detail": detail, **extra})


def _success(name: str, **result: Any) -> ToolOutcome:
    return ToolOutcome(name, True, None, {"ok": True, **result})


def _invalid(name: str, detail: str, codes: Sequence[str]) -> ToolOutcome:
    outcome = _error(name, "invalid_arguments", detail)
    unique = tuple(dict.fromkeys(codes))[:ARGUMENT_ERRORS_MAX]
    return replace(outcome, argument_errors=unique)


def _schema_errors(spec: ToolSpec, arguments: Mapping[str, Any]) -> list[ValidationError]:
    validator = Draft202012Validator(dict(spec.parameters))
    return sorted(validator.iter_errors(dict(arguments)), key=lambda e: list(e.path))


def _argument_error_codes(spec: ToolSpec, errors: Sequence[ValidationError]) -> list[str]:
    """`<argument>:<rule>` per error, for the trace. Only names the schema defines and
    JSON Schema keywords: an unknown key's name, or any value, could be customer content."""
    properties = set(spec.parameters.get("properties", {}))
    codes: list[str] = []
    for error in errors:
        rule = str(error.validator)
        if rule == "required" and isinstance(error.instance, Mapping):
            required = error.validator_value if isinstance(error.validator_value, list) else []
            codes += [
                f"{name}:required"
                for name in required
                if name in properties and name not in error.instance
            ]
            continue
        top = error.path[0] if error.path else None
        where = top if isinstance(top, str) and top in properties else "(arguments)"
        codes.append(f"{where}:{rule}")
    return codes


def _schema_messages(errors: Sequence[ValidationError]) -> list[str]:
    """The errors for the model (never logged or traced: they may echo the value)."""
    found = []
    for error in errors:
        where = "/".join(str(part) for part in error.path) or "(arguments)"
        message = error.message
        if len(message) > _SCHEMA_DETAIL_MAX:
            message = message[: _SCHEMA_DETAIL_MAX - 3] + "..."
        found.append(f"{where}: {message}")
    return found


@dataclass(frozen=True)
class SearchRequest:
    """A valid `search_knowledge` call: the cleaned query (never logged) and the catalog
    documents to search inside (empty: the whole base)."""

    query: str = field(repr=False)
    documents: tuple[str, ...] = ()


def validate_search(call: ToolCall, spec: ToolSpec) -> SearchRequest | ToolOutcome:
    """The request of a `search_knowledge` call against the `spec` offered this turn, or
    the outcome refusing it (the same checks and argument codes as the other tools: an id
    outside the catalog is `invalid_arguments` with `documents:enum`)."""
    if call.arguments is None:
        return _error(
            SEARCH_TOOL, "invalid_json", f"the arguments are not valid JSON: {call.arguments_error}"
        )
    errors = _schema_errors(spec, call.arguments)
    if errors:
        return _invalid(
            SEARCH_TOOL, "; ".join(_schema_messages(errors)), _argument_error_codes(spec, errors)
        )
    query = clean_text(call.arguments["query"])
    if not query:
        return _invalid(SEARCH_TOOL, "query: is empty", ["query:empty"])
    return SearchRequest(query, tuple(call.arguments.get("documents") or ()))


def search_refused(code: str, detail: str, request: SearchRequest | None = None) -> ToolOutcome:
    """`search_limit`, `search_failed` or `tool_not_offered` for `search_knowledge`."""
    outcome = _error(SEARCH_TOOL, code, detail)
    if request is None:
        return outcome
    return replace(outcome, query=request.query, documents=request.documents)


def search_done(request: SearchRequest, found: int) -> ToolOutcome:
    return replace(
        _success(SEARCH_TOOL, found=found), query=request.query, documents=request.documents
    )


def execute_tool(
    snapshot: CaseSnapshot,
    changes: TurnChanges,
    call: ToolCall,
    *,
    allow_transition: bool = True,
) -> ToolOutcome:
    """Validate and run one tool call on the snapshot, recording what it changed.

    `allow_transition=False` (the engine's phase-hop cap) makes `propose_transition` answer
    `phase_hop_limit` without checking anything.
    """
    phase = snapshot.case.state
    name = call.name
    tool = _TOOLS_BY_NAME.get(name)
    if tool is None:
        return _error(name, "unknown_tool", f"there is no tool named {name!r}")
    if phase not in tool.phases:
        return _error(name, "tool_not_offered", f"{name} is not available in phase {phase}")
    spec = tool.build(phase)
    if call.arguments is None:
        return _error(
            name, "invalid_json", f"the arguments are not valid JSON: {call.arguments_error}"
        )
    schema_errors = _schema_errors(spec, call.arguments)
    if schema_errors:
        return _invalid(
            name,
            "; ".join(_schema_messages(schema_errors)),
            _argument_error_codes(spec, schema_errors),
        )
    arguments = dict(call.arguments)
    for key in tool.text_arguments:
        arguments[key] = clean_text(arguments[key])
        if not arguments[key]:
            return _invalid(name, f"{key}: is empty", [f"{key}:empty"])
    return tool.handler(snapshot, changes, arguments, allow_transition)


def _record_field(
    snapshot: CaseSnapshot, changes: TurnChanges, args: dict[str, Any], _: bool
) -> ToolOutcome:
    name = args["field"]
    previous = snapshot.case.get_field(name)
    snapshot.case.set_field(name, args["value"])
    changes.fields[name] = args["value"]
    return _success("record_field", field=name, overwrote=bool((previous or "").strip()))


def _log_event(
    snapshot: CaseSnapshot, changes: TurnChanges, args: dict[str, Any], _: bool
) -> ToolOutcome:
    event = Event(
        role="assistant",
        event_type=args["event_type"],
        content=args["content"],
        state_at_time=snapshot.case.state,
    )
    snapshot.events.append(event)
    changes.new_events.append(event)
    return _success("log_event", event_type=event.event_type)


def _add_action(
    snapshot: CaseSnapshot, changes: TurnChanges, args: dict[str, Any], _: bool
) -> ToolOutcome:
    try:
        due_date = date.fromisoformat(args["due_date"])
    except ValueError:
        return _error("add_action", "invalid_date", "due_date is not a real date (YYYY-MM-DD)")
    action = Action(description=args["description"], owner=args["owner"], due_date=due_date)
    snapshot.actions.append(action)
    changes.new_actions.append(action)
    return _success("add_action", due_date=due_date.isoformat(), status=action.status)


def _update_action(
    snapshot: CaseSnapshot, changes: TurnChanges, args: dict[str, Any], _: bool
) -> ToolOutcome:
    action_id = int(args["action_id"])
    action = snapshot.find_action(action_id)
    if action is None:
        return _error(
            "update_action", "action_not_found", f"no recorded action {action_id} in this case"
        )
    status = args["status"]
    changed = action.status != status
    if changed:
        action.status = status
        changes.action_updates[action_id] = status
    return _success("update_action", action_id=action_id, status=status, changed=changed)


def _propose_transition(
    snapshot: CaseSnapshot, changes: TurnChanges, args: dict[str, Any], allow_transition: bool
) -> ToolOutcome:
    name = "propose_transition"
    target: Phase = args["target_state"]
    if not allow_transition:
        return replace(
            _error(
                name,
                "phase_hop_limit",
                HOP_LIMIT_DETAIL,
            ),
            target=target,
        )
    source: Phase = snapshot.case.state
    if not is_allowed(source, target):  # the enum already prevents it; kept as a guard
        return replace(
            _error(name, "transition_not_allowed", f"{source} cannot move to {target}"),
            target=target,
        )
    missing = missing_for(snapshot, target)
    if missing:
        return replace(
            _error(name, "criteria_not_met", describe_missing(missing), missing=missing),
            target=target,
            missing=tuple(missing),
        )
    snapshot.case.state = target
    changes.transitions.append(Transition(source, target))
    return replace(_success(name, previous_phase=source, phase=target), target=target)


# --- The tool table -------------------------------------------------------------

Handler = Callable[[CaseSnapshot, TurnChanges, dict[str, Any], bool], ToolOutcome]


@dataclass(frozen=True)
class ToolDef:
    """Everything about one tool: the spec the model sees in a phase, the phases that offer
    it, the string arguments cleaned before use (stored or shown) and the handler."""

    name: str
    phases: frozenset[Phase]
    build: Callable[[Phase], ToolSpec]
    handler: Handler
    text_arguments: tuple[str, ...] = ()


# The single table of tools; its order is the order the model sees them in.
TOOLS: tuple[ToolDef, ...] = (
    ToolDef(
        name="record_field",
        phases=frozenset({"understand", "challenge"}),
        build=lambda _phase: record_field_tool(),
        handler=_record_field,
        text_arguments=("value",),
    ),
    ToolDef(
        name="log_event",
        phases=frozenset(LOG_EVENT_TYPES),
        build=log_event_tool,
        handler=_log_event,
        text_arguments=("content",),
    ),
    ToolDef(
        name="add_action",
        phases=frozenset({"action", "followup"}),
        build=lambda _phase: add_action_tool(),
        handler=_add_action,
        text_arguments=("description", "owner"),
    ),
    ToolDef(
        name="update_action",
        phases=frozenset({"action", "followup"}),
        build=lambda _phase: update_action_tool(),
        handler=_update_action,
    ),
    ToolDef(
        name="propose_transition",
        # Every phase with somewhere to go (all but `closed`).
        phases=frozenset(phase for phase, reachable in TRANSITIONS.items() if reachable),
        build=propose_transition_tool,
        handler=_propose_transition,
        text_arguments=("reasoning",),
    ),
)

TOOL_NAMES: tuple[str, ...] = tuple(tool.name for tool in TOOLS)
_TOOLS_BY_NAME: dict[str, ToolDef] = {tool.name: tool for tool in TOOLS}
