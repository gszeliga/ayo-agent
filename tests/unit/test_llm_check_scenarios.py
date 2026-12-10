import json
import re
from dataclasses import replace
from uuid import uuid4

import pytest
from jsonschema import Draft202012Validator

from ayo_copilot.conversation.case import PHASES as ENGINE_PHASES
from ayo_copilot.conversation.case import Case, CaseSnapshot, TurnChanges
from ayo_copilot.conversation.context import (
    CATALOG_INTRO,
    CATALOG_SEARCH_HINT,
    KNOWLEDGE_EMPTY,
    RECORD_TAG,
    SEARCH_GUIDANCE,
    STYLE_REMINDER,
    calendar_block,
    date_line,
)
from ayo_copilot.conversation.prompt_files import load_prompts
from ayo_copilot.conversation.tools import execute_tool, search_knowledge_tool, tools_for_phase
from ayo_copilot.llm.check.scenarios import (
    CHECK_TIMEZONE,
    CHECK_TODAY,
    PHASES,
    RETRIEVAL_PHASES,
    Scenario,
    build_scenarios,
)
from ayo_copilot.llm.provider import check_request
from ayo_copilot.llm.types import SystemPrompt, ToolSpec

SCENARIOS = build_scenarios()
BY_ID = {s.id: s for s in SCENARIOS}
# The invented catalog's ids, read from the catalog the scenarios show (R7).
CATALOG_IDS = tuple(re.findall(r" · id: (\S+)", str(BY_ID["analyse_method_search_catalog"].system)))
SEARCH_SCENARIOS = (
    "analyse_method_search",
    "analyse_method_search_catalog",
    "analyse_search_within_document",
    "analyse_names_requested_material",
    "analyse_request_no_repeat_question",
    "analyse_no_invented_progress",
)
# The search pair: the same turn without and with the catalog.
SEARCH_PAIR = SEARCH_SCENARIOS[:2]


def test_twenty_nine_scenarios_with_unique_ids() -> None:
    assert len(SCENARIOS) == 29
    assert len(BY_ID) == 29
    # New scenarios go at the end: the earlier ones keep their place in reports.
    assert [s.id for s in SCENARIOS[-9:]] == [
        "analyse_method_search",
        "analyse_method_search_catalog",
        "understand_cause_as_hypothesis",
        "understand_other_problem_not_a_cause",
        "analyse_search_within_document",
        "analyse_names_requested_material",
        "analyse_close_without_question",
        "analyse_request_no_repeat_question",
        "analyse_no_invented_progress",
    ]


def test_phases_are_the_engines() -> None:
    assert PHASES == ENGINE_PHASES
    assert "follow_up" not in PHASES


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_each_scenario_offers_the_engines_tools_for_its_phase(scenario: Scenario) -> None:
    """The same specs the engine sends: names, descriptions, schemas and enums (and
    `search_knowledge` last, as the engine adds it, in the search scenarios: with the ids of
    the catalog shown, R7)."""
    extra: tuple[ToolSpec, ...] = ()
    if scenario.id in SEARCH_SCENARIOS:
        shown = CATALOG_INTRO in scenario.system
        extra = (search_knowledge_tool(CATALOG_IDS if shown else ()),)
    assert scenario.tools == (*tools_for_phase(scenario.phase), *extra)


def test_the_8d_scenario_narrows_to_the_catalog_document() -> None:
    scenario = BY_ID["analyse_search_within_document"]
    documents = scenario.tool("search_knowledge").parameters["properties"]["documents"]
    assert "upload-check-informe-8d" in documents["items"]["enum"]
    assert "· id: upload-check-informe-8d" in scenario.system
    with pytest.raises(KeyError):
        scenario.tool("add_action")


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_scenario_is_well_formed(scenario: Scenario) -> None:
    assert scenario.phase in PHASES
    assert scenario.title
    for tool in scenario.tools:
        Draft202012Validator.check_schema(dict(tool.parameters))
    # Expectations only name tools the scenario offers.
    assert scenario.expectations.tools_named() <= set(scenario.tool_names)
    # A provider would accept the request as built.
    check_request(
        system=scenario.system,
        messages=list(scenario.messages),
        tools=list(scenario.tools),
        tool_choice="auto",
        model=None,
        temperature=None,
        max_tokens=None,
    )


def transition_targets(scenario: Scenario) -> list[str]:
    (tool,) = [t for t in scenario.tools if t.name == "propose_transition"]
    return tool.parameters["properties"]["target_state"]["enum"]


def test_transition_targets_change_per_scenario() -> None:
    assert transition_targets(BY_ID["understand_confirmed"]) == ["challenge"]
    assert transition_targets(BY_ID["enum_skip_ahead"]) == ["challenge"]
    assert transition_targets(BY_ID["rejected_transition"]) == ["analyse"]
    assert transition_targets(BY_ID["analyse_validated_cause"]) == ["action"]
    assert transition_targets(BY_ID["analyse_single_test"]) == ["action"]
    assert transition_targets(BY_ID["followup_action_done"]) == ["action", "closed"]
    assert transition_targets(BY_ID["challenge_enough_evidence"]) == ["analyse"]
    assert transition_targets(BY_ID["action_suggests"]) == ["followup"]
    assert transition_targets(BY_ID["hop_limit_silent"]) == ["analyse"]


def test_partial_facts_and_the_progress_line() -> None:
    relative = BY_ID["understand_relative_date"].system
    assert "- where: línea 3 de envasado" in relative
    assert "- since: (sin registrar)" in relative
    assert "Hoy es jueves, 12 de noviembre de 2026" in relative  # CHECK_TODAY
    assert "- lunes 9 de noviembre (2026-11-09)" in relative  # the date the rule expects
    unknown = BY_ID["understand_unknown_standard"].system
    assert "- challenge: falta standard" in unknown
    assert "- analyse: se cumple; propón la transición" in BY_ID["challenge_enough_evidence"].system


def test_rejected_transition_history_ends_with_the_tool_result() -> None:
    messages = BY_ID["rejected_transition"].messages

    assistant, tool = messages[-2], messages[-1]
    assert assistant.role == "assistant"
    assert [c.name for c in assistant.tool_calls] == ["propose_transition"]
    assert tool.role == "tool"
    assert tool.tool_call_id == assistant.tool_calls[0].id
    # Exactly what the engine answers to that call in `challenge` without evidence.
    snapshot = CaseSnapshot(case=Case(id=uuid4(), tenant="cliente-acme", state="challenge"))
    outcome = execute_tool(snapshot, TurnChanges(), assistant.tool_calls[0])
    assert outcome.error_code == "criteria_not_met"
    assert json.loads(tool.content or "") == outcome.result


def test_hop_limit_history_ends_with_the_engines_refusal() -> None:
    scenario = BY_ID["hop_limit_silent"]
    assistant, tool = scenario.messages[-2], scenario.messages[-1]
    assert tool.tool_call_id == assistant.tool_calls[0].id
    # Exactly what the engine answers once the turn's hop is used up.
    assert scenario.snapshot is not None
    outcome = execute_tool(
        scenario.snapshot, TurnChanges(), assistant.tool_calls[0], allow_transition=False
    )
    assert outcome.error_code == "phase_hop_limit"
    assert json.loads(tool.content or "") == outcome.result
    # The criteria are met: only the cap refuses it.
    assert "- analyse: se cumple; propón la transición" in scenario.system


def test_followup_scenario_lists_the_actions_it_names() -> None:
    scenario = BY_ID["followup_action_done"]

    assert "id 7 · Recalibrar" in scenario.system
    assert "id 8 · Añadir" in scenario.system
    assert "vencida: no" in scenario.system  # due after CHECK_TODAY
    assert "update_action" in scenario.tool_names


PROMPTS = load_prompts()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_scenarios_use_the_engines_prompt(scenario: Scenario) -> None:
    """Built as a turn builds it, in the same two parts: base, phase prompt, glossary,
    date, calendar (cached); record, (knowledge), style reminder."""
    system = scenario.system
    assert isinstance(system, SystemPrompt)
    assert system.startswith(PROMPTS.base)
    assert PROMPTS.for_phase(scenario.phase) in system.cached  # type: ignore[arg-type]
    assert PROMPTS.glossary in system.cached
    assert system.cached.endswith(calendar_block(CHECK_TODAY))
    assert date_line(CHECK_TODAY, CHECK_TIMEZONE) in system.cached
    assert f"<{RECORD_TAG}>" in system.rest
    assert system.endswith("\n\n" + STYLE_REMINDER)
    # Retrieval phases get the empty knowledge block, as when nothing relevant is found;
    # T27's scenario starts after a search that found an invented 8D passage.
    found = scenario.id in {
        "analyse_names_requested_material",
        "analyse_request_no_repeat_question",
        "analyse_no_invented_progress",
    }
    assert (KNOWLEDGE_EMPTY in system) == (scenario.phase in RETRIEVAL_PHASES and not found)
    if found:
        # T29: named by the card's title, not the stored one (a file name) nor the file.
        assert "[1] «Informe 8D» · sección" in system.rest  # type: ignore[attr-defined]
        assert "QA0099" not in system
        assert "Plantilla del informe 8D" in system.rest  # type: ignore[attr-defined]


def test_scenarios_follow_the_prompts_given() -> None:
    marked = replace(PROMPTS, base="BASE-MARKER")

    assert all(s.system.startswith("BASE-MARKER") for s in build_scenarios(marked))


def test_recorded_facts_reach_the_record() -> None:
    record = BY_ID["understand_confirmed"].system
    assert "- where: línea 3 de envasado, planta de Burgos" in record
    assert "- challenge: se cumple; propón la transición" in record
    assert "- what: (sin registrar)" in BY_ID["understand_vague"].system
    assert "- Temperatura de sellado insuficiente" in BY_ID["analyse_validated_cause"].system


def test_no_draft_prompts_left() -> None:
    from ayo_copilot.llm.check import scenarios

    assert not hasattr(scenarios, "_PHASE_PROMPTS")
    assert not hasattr(scenarios, "_BASE")


def test_the_search_pair_differs_only_by_the_catalog() -> None:
    plain, with_catalog = (BY_ID[i] for i in SEARCH_PAIR)

    assert plain.messages == with_catalog.messages
    assert plain.expectations == with_catalog.expectations
    assert plain.system.rest == with_catalog.system.rest  # type: ignore[attr-defined]
    assert SEARCH_GUIDANCE in plain.system and SEARCH_GUIDANCE in with_catalog.system
    assert CATALOG_INTRO not in plain.system and CATALOG_SEARCH_HINT not in plain.system
    assert CATALOG_INTRO in with_catalog.system.cached  # type: ignore[attr-defined]
    assert "FVC: Ficha de validación de causas" in with_catalog.system
    assert "FVC" in plain.messages[0].content and "FVC" not in plain.system
    # R7: only the catalog's side can narrow a search.
    assert "documents" not in plain.tool("search_knowledge").parameters["properties"]
    assert "documents" in with_catalog.tool("search_knowledge").parameters["properties"]
    # A later call is rebuilt with the same options.
    assert with_catalog.system_for is not None and with_catalog.snapshot is not None
    assert with_catalog.system_for(with_catalog.snapshot) == with_catalog.system
    # No other scenario offers the search; the catalog follows the engine's default
    # (RETRIEVAL_CATALOG on): every other scenario of a retrieval phase shows it.
    for scenario in SCENARIOS:
        if scenario.id not in SEARCH_SCENARIOS:
            assert "search_knowledge" not in scenario.tool_names
            shown = scenario.phase in RETRIEVAL_PHASES
            assert (CATALOG_INTRO in scenario.system) is shown, scenario.id
            assert CATALOG_SEARCH_HINT not in scenario.system
    assert {s.id for s in SCENARIOS if s.phase in RETRIEVAL_PHASES} >= {
        "analyse_validated_cause",
        "analyse_single_test",
    }
