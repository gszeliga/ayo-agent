"""The per-call entries of a turn trace (T23): what is stored, and reading it back."""

import pytest

from ayo_copilot.db.conversations import ModelCallTrace

FULL = ModelCallTrace(
    phase="analyse",
    model="deepseek/deepseek-v4.1-flash-1017",
    provider="DeepInfra",
    latency_ms=1830,
    attempts=2,
    finish_reason="length",
    prompt_tokens=7840,
    cached_tokens=6400,
    completion_tokens=312,
    reasoning_tokens=190,
    cost=0.00041,
    generation_id="gen-1",
    tool_calls=3,
)


def test_round_trip() -> None:
    assert ModelCallTrace.from_json(FULL.as_json()) == FULL


def test_only_metadata_is_stored() -> None:
    assert set(FULL.as_json()) == {
        "phase",
        "model",
        "provider",
        "latency_ms",
        "attempts",
        "finish_reason",
        "prompt_tokens",
        "cached_tokens",
        "completion_tokens",
        "reasoning_tokens",
        "cost",
        "generation_id",
        "tool_calls",
    }


@pytest.mark.parametrize("phase", [None, "follow_up", 3])
def test_an_entry_without_a_known_phase_is_dropped(phase: object) -> None:
    assert ModelCallTrace.from_json({**FULL.as_json(), "phase": phase}) is None


def test_malformed_values_read_as_unknown_or_the_default() -> None:
    call = ModelCallTrace.from_json(
        {
            "phase": "understand",
            "model": 7,
            "latency_ms": -1,
            "attempts": "2",
            "prompt_tokens": True,
            "cached_tokens": 1.5,
            "cost": "0.1",
            "tool_calls": None,
        }
    )

    assert call == ModelCallTrace(phase="understand")
