"""Judge a model's turn (one or more calls) against a scenario.

Every call is checked (offered tool, valid JSON, valid against the tool's schema, enums
included), then the scenario's expectations. A run passes only with no failure at all;
otherwise every reason found is listed. Details name tools and schema locations only,
never argument values or text: they go into reports and logs.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from jsonschema import Draft202012Validator

from ayo_copilot.llm.check.scenarios import Scenario, TextRule, ValueRule
from ayo_copilot.llm.types import LLMResponse, ToolCall

FailureReason = Literal[
    "invalid_json",  # the arguments are not a JSON object
    "schema_violation",  # they do not fit the tool's schema (enums included)
    "unexpected_tool",  # a tool that was not offered
    "wrong_tool",  # a forbidden tool, or any tool when none was expected
    "missing_tool",  # a required tool was not called
    "wrong_arguments",  # valid for the schema, but not what the scenario expects
    "missing_text",  # the text lacks the expected question
    "wrong_text",  # the reply holds a phrase the scenario forbids
]
FAILURE_REASONS: tuple[FailureReason, ...] = (
    "invalid_json",
    "schema_violation",
    "unexpected_tool",
    "wrong_tool",
    "missing_tool",
    "wrong_arguments",
    "missing_text",
    "wrong_text",
)


@dataclass(frozen=True)
class Verdict:
    failures: tuple[FailureReason, ...]  # unique, in FAILURE_REASONS order
    details: tuple[str, ...]  # one safe line per problem found
    tool_calls: int
    bad_argument_calls: int  # invalid JSON or schema violation, offered tools only

    @property
    def passed(self) -> bool:
        return not self.failures


def evaluate(scenario: Scenario, response: LLMResponse) -> Verdict:
    """One response on its own (a turn of one call)."""
    return evaluate_turn(scenario, response.tool_calls, response.text)


def evaluate_turn(scenario: Scenario, tool_calls: Sequence[ToolCall], reply: str | None) -> Verdict:
    """A whole turn: every tool call of every call in it, and the reply the user reads (the
    engine's: the last call's text, or an earlier one when it has none)."""
    found: list[tuple[FailureReason, str]] = []
    offered = {tool.name: tool for tool in scenario.tools}
    valid_calls: list[ToolCall] = []
    bad_arguments = 0

    for call in tool_calls:
        if call.name not in offered:
            found.append(("unexpected_tool", "a call to a tool that was not offered"))
            continue
        if call.arguments is None:
            bad_arguments += 1
            found.append(("invalid_json", f"{call.name}: arguments are not a JSON object"))
            continue
        errors = _schema_errors(offered[call.name].parameters, call.arguments)
        if errors:
            bad_arguments += 1
            found.extend(("schema_violation", f"{call.name}: {e}") for e in errors)
            continue
        valid_calls.append(call)

    exp = scenario.expectations
    names = [call.name for call in tool_calls]
    if exp.must_call_none and names:
        found.append(("wrong_tool", "a tool was called where none was expected"))
    if exp.must_call_any and not exp.must_call_any.intersection(names):
        found.append(("missing_tool", f"none of {sorted(exp.must_call_any)} was called"))
    for name in sorted(exp.forbidden_tools.intersection(names)):
        found.append(("wrong_tool", f"{name} must not be called"))
    for rule in exp.forbidden_values:
        if any(_value_in(call, rule) for call in valid_calls):
            found.append(("wrong_arguments", f"{_rule(rule)} is not allowed here"))
    for rule in exp.required_values:
        calls = [c for c in valid_calls if c.name == rule.tool]
        if not any(c.name == rule.tool for c in tool_calls):
            found.append(("missing_tool", f"{rule.tool} was not called"))
        elif not any(_value_in(c, rule) for c in calls):
            found.append(("wrong_arguments", f"no {rule.tool} call with {_rule(rule)}"))
    for rule in exp.required_items:
        calls = [c for c in valid_calls if c.name == rule.tool]
        if not any(c.name == rule.tool for c in tool_calls):
            found.append(("missing_tool", f"{rule.tool} was not called"))
        elif not any(rule.values.intersection(_items(c, rule.field)) for c in calls):
            found.append(("wrong_arguments", f"no {rule.tool} call with {_rule(rule)}"))
    if exp.must_cover is not None:
        rule = exp.must_cover
        if not any(c.name == rule.tool for c in tool_calls):
            found.append(("missing_tool", f"{rule.tool} was not called"))
        else:
            seen = {_field(c, rule.field) for c in valid_calls if c.name == rule.tool}
            missing = sorted(rule.values - seen)
            if missing:
                found.append(
                    ("wrong_arguments", f"{rule.tool}.{rule.field} never set to {missing}")
                )
    for text_rule in exp.required_text:
        if not any(c.name == text_rule.tool for c in tool_calls):
            found.append(("missing_tool", f"{text_rule.tool} was not called"))
        elif not any(_text_in(c, text_rule) for c in valid_calls):
            found.append(("wrong_arguments", f"no {_text_rule(text_rule)}"))
    for text_rule in exp.forbidden_text:
        if any(_text_in(c, text_rule) for c in valid_calls):
            found.append(("wrong_arguments", f"{_text_rule(text_rule)} is not allowed here"))
    if exp.needs_question and "?" not in (reply or ""):
        found.append(("missing_text", "the text asks no question"))
    if exp.no_question and "?" in (reply or ""):
        found.append(("wrong_text", "the text asks a question"))
    said = (reply or "").casefold()
    if exp.required_reply and not any(p.casefold() in said for p in exp.required_reply):
        # Our phrases, never the model's text.
        found.append(("missing_text", f"the reply says none of {sorted(exp.required_reply)}"))
    for phrase in sorted(exp.forbidden_reply):
        if phrase.casefold() in said:
            # Our phrase, never the model's text.
            found.append(("wrong_text", f"the reply says {phrase!r}"))

    reasons = {reason for reason, _ in found}
    return Verdict(
        failures=tuple(r for r in FAILURE_REASONS if r in reasons),
        details=tuple(detail for _, detail in found),
        tool_calls=len(tool_calls),
        bad_argument_calls=bad_arguments,
    )


def _schema_errors(schema: Mapping[str, Any], arguments: Mapping[str, Any]) -> list[str]:
    """Where the arguments break the schema, as schema locations (ours, never their values)."""
    validator = Draft202012Validator(dict(schema))
    return sorted(
        "/".join(str(part) for part in error.schema_path) or "(root)"
        for error in validator.iter_errors(dict(arguments))
    )


def _items(call: ToolCall, name: str) -> set[str]:
    """A list argument's string items (empty when missing or not a list)."""
    value = call.arguments.get(name) if call.arguments is not None else None
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def _field(call: ToolCall, name: str) -> str | None:
    """A string argument, an integer one as text (`action_id` 7 is "7"), or None (absent,
    a boolean, or another type: values may be unhashable)."""
    value = call.arguments.get(name) if call.arguments is not None else None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    return value if isinstance(value, str) else None


def _value_in(call: ToolCall, rule: ValueRule) -> bool:
    return call.name == rule.tool and _field(call, rule.field) in rule.values


def _text_in(call: ToolCall, rule: TextRule) -> bool:
    if call.name != rule.tool:
        return False
    if rule.values and _field(call, rule.field) not in rule.values:
        return False
    text = (_field(call, rule.text) or "").casefold()
    return any(needle.casefold() in text for needle in rule.needles)


def _text_rule(rule: TextRule) -> str:
    """Our rule, never the model's text."""
    which = f" with {rule.field} in {sorted(rule.values)}" if rule.values else ""
    return f"{rule.tool} call{which} whose {rule.text} holds one of {sorted(rule.needles)}"


def _rule(rule: ValueRule) -> str:
    return f"{rule.tool}.{rule.field} in {sorted(rule.values)}"
