import io
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from ayo_copilot.config import LLMSettings
from ayo_copilot.llm import LLMProvider, LLMRateLimitError, LLMResponse
from ayo_copilot.llm.check.catalog import (
    CatalogError,
    EndpointInfo,
    ModelInfo,
    fetch_catalog,
    fetch_endpoints,
)
from ayo_copilot.llm.check.cli import Deps, main, sent_parameters, sort_models, unsupported
from ayo_copilot.llm.check.report import REPORT_VERSION, build_report
from ayo_copilot.llm.check.runner import run_check, summarize
from ayo_copilot.llm.check.scenarios import build_scenarios
from ayo_copilot.llm.fake import FakeLLMProvider, text_response, tool_call, tool_calls_response

PROJECT_ROOT = Path(__file__).resolve().parents[2]
KEY = "sk-or-v1-cli-test-key"
MISTRAL = "mistralai/mistral-small-3.2-24b-instruct"
QWEN = "qwen/qwen3-32b"
SECRET = "salida confidencial del modelo"
SCENARIO_COUNT = len(build_scenarios())

ACCEPTS_ALL = frozenset({"tools", "tool_choice", "max_tokens", "temperature", "reasoning"})
NO_TEMPERATURE = ACCEPTS_ALL - {"temperature"}
HAIKU = "anthropic/claude-haiku-5.5"

CATALOG = {
    MISTRAL: ModelInfo(MISTRAL, True, 256000, 1e-7, 3e-7, True, "-", ACCEPTS_ALL),
    HAIKU: ModelInfo(HAIKU, True, 1000000, 1e-7, 5e-7, True, "optional", NO_TEMPERATURE),
    QWEN: ModelInfo(QWEN, True, 131072, 8e-8, 2.8e-7, True, "optional"),
    "old/no-tools": ModelInfo("old/no-tools", False, 4096, 1e-6, 1e-6, False, "-"),
}


class Recording:
    """Builds providers for the command and remembers the settings it was given."""

    def __init__(self, make: Callable[[], LLMProvider]) -> None:
        self.make = make
        self.settings: list[LLMSettings] = []
        self.providers: list[LLMProvider] = []

    def __call__(self, settings: LLMSettings) -> LLMProvider:
        self.settings.append(settings)
        provider = self.make()
        self.providers.append(provider)
        return provider


class AlwaysRateLimited:
    def complete(self, **kwargs: Any) -> LLMResponse:
        raise LLMRateLimitError("OpenRouter returned HTTP 429 (rate limited)", status=429)


def answers(count: int) -> FakeLLMProvider:
    """Text with a question every time: passes the no-tool scenarios, fails the others."""
    return FakeLLMProvider([text_response(f"¿Puedes darme más datos? {SECRET}")] * count)


def make_deps(
    *,
    key: str | None = KEY,
    temperature: str | None = None,
    zdr: bool = False,
    builder: Recording | None = None,
    catalog: dict[str, ModelInfo] | Exception = CATALOG,
    endpoints: dict[str, list[EndpointInfo]] | Exception | None = None,
) -> tuple[Deps, io.StringIO, Recording]:
    out = io.StringIO()
    recording = builder or Recording(lambda: answers(500))

    def settings() -> LLMSettings:
        extra: dict[str, Any] = {} if temperature is None else {"llm_temperature": temperature}
        if zdr:
            extra["llm_zdr"] = True
        return LLMSettings(_env_file=None, openrouter_api_key=key, **extra)  # type: ignore[arg-type]

    def get_catalog(_: LLMSettings) -> dict[str, ModelInfo]:
        if isinstance(catalog, Exception):
            raise catalog
        return catalog

    def get_endpoints(_: LLMSettings, model_id: str) -> list[EndpointInfo] | None:
        if isinstance(endpoints, Exception):
            raise endpoints
        return (endpoints or {}).get(model_id)

    deps = Deps(
        settings=settings,
        build_provider=recording,
        catalog=get_catalog,
        endpoints=get_endpoints,
        now=lambda: datetime(2026, 11, 12, 10, 30, 0, tzinfo=UTC),
        stdout=out,
    )
    return deps, out, recording


@pytest.fixture(autouse=True)
def no_key_in_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


# --- models -----------------------------------------------------------------


def test_models_lists_tools_context_prices_and_zdr() -> None:
    deps, out, _ = make_deps()

    code = main(["models", "--model", MISTRAL, "--model", QWEN], deps=deps)

    assert code == 0
    text = out.getvalue()
    assert MISTRAL in text
    assert "256,000" in text
    assert "0.100" in text  # USD per million prompt tokens
    assert "0.280" in text
    assert "optional" in text


def test_models_defaults_to_llm_model() -> None:
    deps, out, _ = make_deps()

    assert main(["models"], deps=deps) == 0
    assert MISTRAL in out.getvalue()


@pytest.mark.parametrize("model", ["old/no-tools", "made/up"])
def test_models_fails_without_tools_or_listing(model: str) -> None:
    deps, out, _ = make_deps()

    assert main(["models", "--model", MISTRAL, "--model", model], deps=deps) == 1
    assert "not listed, declare no tool support" in out.getvalue()


def test_models_flags_a_refused_temperature() -> None:
    deps, out, _ = make_deps()

    assert main(["models", "--model", MISTRAL, "--model", HAIKU], deps=deps) == 1
    text = out.getvalue()
    assert "refuses" in text
    haiku_row = next(line for line in text.splitlines() if line.startswith(HAIKU))
    assert haiku_row.rstrip().endswith("temperature")
    mistral_row = next(line for line in text.splitlines() if line.startswith(MISTRAL))
    assert mistral_row.rstrip().endswith("-")
    assert "HTTP 404" in text


def test_models_passes_when_the_temperature_is_left_to_the_model() -> None:
    deps, out, _ = make_deps(temperature="default")

    assert main(["models", "--model", HAIKU], deps=deps) == 0
    assert "HTTP 404" not in out.getvalue()


def test_sent_parameters_follow_the_settings() -> None:
    base = LLMSettings(_env_file=None)
    assert sent_parameters(base) == ("max_tokens", "tool_choice", "temperature")
    lean = LLMSettings(
        _env_file=None,
        llm_temperature="default",  # type: ignore[arg-type]
        llm_reasoning_effort="none",
    )
    assert sent_parameters(lean) == ("max_tokens", "tool_choice", "reasoning")


def test_unknown_parameters_are_not_a_failure() -> None:
    info = ModelInfo("x/unlisted-params", True, 1000, 1e-7, 1e-7, False, "-")
    assert unsupported(info, ("temperature",)) is None
    deps, out, _ = make_deps(catalog={**CATALOG, info.id: info})

    assert main(["models", "--model", info.id], deps=deps) == 0
    assert "?" in out.getvalue()


def test_models_reports_a_listing_failure() -> None:
    deps, out, _ = make_deps(catalog=CatalogError("OpenRouter models listing returned HTTP 503"))

    assert main(["models"], deps=deps) == 2
    assert "HTTP 503" in out.getvalue()


NO_ZDR = "acme/no-zdr"
LIST_CATALOG = {
    **CATALOG,
    NO_ZDR: ModelInfo(NO_ZDR, True, 8192, 1e-7, 1e-7, False, "-", ACCEPTS_ALL),
}


def listed_ids(text: str) -> list[str]:
    return [line.split()[0] for line in text.splitlines() if "/" in line.split(" ", 1)[0]]


def test_list_shows_only_usable_models_sorted() -> None:
    deps, out, _ = make_deps(catalog=LIST_CATALOG)

    assert main(["models", "--list"], deps=deps) == 0
    text = out.getvalue()
    # Haiku refuses the temperature we send, old/no-tools has no tools; Qwen lists no
    # parameters at all, which passes (as in the check).
    assert listed_ids(text) == [NO_ZDR, MISTRAL, QWEN]
    assert "3 of 5 listed models usable with these settings shown." in text


def test_list_follows_the_settings() -> None:
    deps, out, _ = make_deps(catalog=LIST_CATALOG, temperature="default", zdr=True)

    assert main(["models", "--list"], deps=deps) == 0
    assert listed_ids(out.getvalue()) == [HAIKU, MISTRAL, QWEN]


def test_list_all_shows_every_model() -> None:
    deps, out, _ = make_deps(catalog=LIST_CATALOG)

    assert main(["models", "--list", "--all"], deps=deps) == 0
    text = out.getvalue()
    assert listed_ids(text) == sorted(LIST_CATALOG)
    assert "5 of 5 listed models shown." in text
    assert "NO" in next(line for line in text.splitlines() if line.startswith("old/no-tools"))


def test_list_match_keeps_ids_containing_any_text() -> None:
    deps, out, _ = make_deps(catalog=LIST_CATALOG)

    assert (
        main(["models", "--list", "--all", "--match", "MISTRAL", "--match", "old/"], deps=deps) == 0
    )
    assert listed_ids(out.getvalue()) == [MISTRAL, "old/no-tools"]


def test_list_with_nothing_to_show_still_exits_zero() -> None:
    deps, out, _ = make_deps(catalog=LIST_CATALOG)

    assert main(["models", "--list", "--match", "nothing-like-this"], deps=deps) == 0
    text = out.getvalue()
    assert "model" not in text.splitlines()[0].split()  # no table, only the count
    assert "0 of 5" in text


def sortable(
    model_id: str, context: int | None, price_in: float | None, max_out: int | None
) -> ModelInfo:
    return ModelInfo(
        model_id, True, context, price_in, 1e-6, True, "-", max_completion_tokens=max_out
    )


SORTABLE = [
    sortable("b/cheap-small", 8000, 1e-7, 4096),
    sortable("a/cheap-big", 128000, 1e-7, None),
    sortable("c/dear-big", 128000, 5e-6, 16384),
    sortable("d/unpriced", None, None, 8192),
]


def ids(models: list[ModelInfo]) -> list[str]:
    return [m.id for m in models]


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        ([], ["a/cheap-big", "b/cheap-small", "c/dear-big", "d/unpriced"]),
        ([("model", True)], ["d/unpriced", "c/dear-big", "b/cheap-small", "a/cheap-big"]),
        # Cheapest first, missing last, ties by id.
        ([("in", False)], ["a/cheap-big", "b/cheap-small", "c/dear-big", "d/unpriced"]),
        # Reversed: dearest first, missing still last.
        ([("in", True)], ["c/dear-big", "a/cheap-big", "b/cheap-small", "d/unpriced"]),
        # Largest context first, ties by id; missing last.
        ([("context", False)], ["a/cheap-big", "c/dear-big", "b/cheap-small", "d/unpriced"]),
        ([("context", True)], ["b/cheap-small", "a/cheap-big", "c/dear-big", "d/unpriced"]),
        # The second key breaks the first one's ties.
        (
            [("in", False), ("context", True)],
            ["b/cheap-small", "a/cheap-big", "c/dear-big", "d/unpriced"],
        ),
        ([("max-out", False)], ["c/dear-big", "d/unpriced", "b/cheap-small", "a/cheap-big"]),
    ],
)
def test_sort_models(keys: list[tuple[str, bool]], expected: list[str]) -> None:
    assert ids(sort_models(SORTABLE, keys)) == expected


@pytest.mark.parametrize("argv", [["--sort", "-in,context"], ["--sort=-in,context"]])
def test_list_sorts_by_columns(argv: list[str]) -> None:
    deps, out, _ = make_deps(catalog={m.id: m for m in SORTABLE})

    assert main(["models", "--list", "--all", *argv], deps=deps) == 0
    text = out.getvalue()
    assert listed_ids(text) == ["c/dear-big", "a/cheap-big", "b/cheap-small", "d/unpriced"]
    assert "max out" in text.splitlines()[0]
    assert "16,384" in row(text, "c/dear-big")


def test_list_reports_a_listing_failure() -> None:
    deps, out, _ = make_deps(catalog=CatalogError("OpenRouter models listing returned HTTP 503"))

    assert main(["models", "--list"], deps=deps) == 2
    assert "HTTP 503" in out.getvalue()


def test_models_help_explains_both_modes(capsys: pytest.CaptureFixture[str]) -> None:
    deps, _, _ = make_deps()

    with pytest.raises(SystemExit) as excinfo:
        main(["models", "--help"], deps=deps)
    assert excinfo.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "--model" in text and "--list" in text
    assert "exits 1 if a model is not listed" in text
    assert "always exits 0" in text
    assert "no key" in text


# --- models --detail ---------------------------------------------------------

DETAILED = ModelInfo(
    MISTRAL,
    True,
    256000,
    7.5e-8,
    2e-7,
    True,
    "-",
    ACCEPTS_ALL | {"top_p"},
    name="Mistral: Mistral Small 3.2 24B",
    modality="text+image->text",
    tokenizer="Mistral",
    knowledge_cutoff="2023-10-31",
    max_completion_tokens=16384,
    moderated=False,
    cache_read_price=1e-8,
    default_parameters=(("temperature", "0.3"),),
    description="Un modelo de 24B parámetros.",
)
EVERYTHING = frozenset({"tools", "tool_choice", "max_tokens", "temperature"})


def endpoint(
    provider: str,
    tag: str,
    parameters: frozenset[str] | None = EVERYTHING,
    *,
    zdr: bool = True,
) -> EndpointInfo:
    return EndpointInfo(provider, tag, "fp8", 128000, 16384, 6e-8, 1.6e-7, zdr, parameters, 99.9)


ENDPOINTS = {
    MISTRAL: [
        endpoint("DeepInfra", "deepinfra/fp8"),
        endpoint("DeepInfra", "deepinfra/fp8/flex", EVERYTHING - {"tool_choice"}),
        endpoint("Parasail", "parasail/bf16", frozenset({"max_tokens"})),
        endpoint("Venice", "venice/fp8", zdr=False),
        endpoint("Odd", "odd", None),
    ]
}


def row(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start + " "))


def test_detail_shows_the_model_and_its_providers() -> None:
    deps, out, _ = make_deps(catalog={MISTRAL: DETAILED}, endpoints=ENDPOINTS)

    assert main(["models", "--detail", MISTRAL], deps=deps) == 0
    text = out.getvalue()
    assert "Mistral: Mistral Small 3.2 24B" in text
    assert "text+image->text" in text
    assert "2023-10-31" in text
    assert "16,384" in text
    assert "read 0.010" in text  # cached input, USD per million
    assert "temperature 0.3" in text
    params = row(text, "parameters:")
    assert "tools*" in params and "tool_choice*" in params and "temperature*" in params
    assert "top_p" in params and "top_p*" not in params
    assert "Un modelo de 24B parámetros." in text
    assert row(text, "DeepInfra  deepinfra/fp8").rstrip().endswith("yes")
    flex = row(text, "DeepInfra  deepinfra/fp8/flex").split()
    assert flex[-2:] == ["tool_choice", "no"]
    assert row(text, "Parasail").split()[-2:] == ["tools,tool_choice,temperature", "no"]
    assert row(text, "Venice").rstrip().endswith("yes")  # ZDR not required by default
    assert row(text, "Odd").split()[-2:] == ["?", "?"]
    assert "2 of 5 endpoints usable with these settings." in text


def test_detail_follows_llm_zdr_and_the_temperature() -> None:
    deps, out, _ = make_deps(
        catalog={MISTRAL: DETAILED}, endpoints=ENDPOINTS, zdr=True, temperature="default"
    )

    assert main(["models", "--detail", MISTRAL], deps=deps) == 0
    text = out.getvalue()
    assert row(text, "Venice").rstrip().endswith("no")
    assert row(text, "Parasail").split()[-2] == "tools,tool_choice"
    assert "temperature*" not in row(text, "parameters:")
    assert "1 of 5 endpoints usable" in text


def test_detail_fails_when_no_provider_is_usable() -> None:
    only_flex = {MISTRAL: ENDPOINTS[MISTRAL][1:3]}
    deps, out, _ = make_deps(catalog={MISTRAL: DETAILED}, endpoints=only_flex)

    assert main(["models", "--detail", MISTRAL], deps=deps) == 1
    assert "0 of 2 endpoints usable" in out.getvalue()


def test_detail_of_an_unknown_model() -> None:
    deps, out, _ = make_deps(endpoints={})

    assert main(["models", "--detail", "made/up"], deps=deps) == 1
    assert "made/up: NOT LISTED" in out.getvalue()


def test_detail_with_providers_but_no_listing_entry() -> None:
    deps, out, _ = make_deps(catalog={}, endpoints=ENDPOINTS)

    assert main(["models", "--detail", MISTRAL], deps=deps) == 0
    assert "not in the models listing" in out.getvalue()


def test_detail_reports_an_endpoints_failure() -> None:
    error = CatalogError("OpenRouter models listing returned HTTP 503")
    deps, out, _ = make_deps(endpoints=error)

    assert main(["models", "--detail", MISTRAL], deps=deps) == 2
    assert "HTTP 503" in out.getvalue()


# --- catalog ----------------------------------------------------------------


def listing(models: list[dict[str, Any]]) -> dict[str, Any]:
    return {"data": models}


def test_fetch_catalog_parses_the_listing_without_a_key() -> None:
    requests: list[httpx2.Request] = []
    full = listing(
        [
            {
                "id": QWEN,
                "context_length": 131072,
                "pricing": {"prompt": "0.00000008", "completion": "0.00000028"},
                "supported_parameters": ["tools", "tool_choice", "reasoning"],
                "reasoning": {"mandatory": False},
            },
            {
                "id": "x/mandatory",
                "context_length": None,
                "pricing": {"prompt": "nope"},
                "supported_parameters": ["temperature"],
                "reasoning": {"mandatory": True, "default_enabled": True},
            },
            {"id": "x/default-on", "reasoning": {"default_enabled": True}},
            {"no": "id"},
        ]
    )
    zdr_only = listing([{"id": QWEN}])

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        zdr = request.url.params.get("zdr") == "true"
        return httpx2.Response(200, json=zdr_only if zdr else full)

    client = httpx2.Client(
        base_url="https://or.test/api/v1", transport=httpx2.MockTransport(handler)
    )
    catalog = fetch_catalog(client)

    qwen = catalog[QWEN]
    assert qwen.tools is True
    assert qwen.context_length == 131072
    assert qwen.prompt_price == pytest.approx(8e-8)
    assert qwen.completion_price == pytest.approx(2.8e-7)
    assert qwen.pricing is not None
    assert qwen.zdr is True
    assert qwen.reasoning == "optional"
    assert qwen.parameters == {"tools", "tool_choice", "reasoning"}
    assert catalog["x/default-on"].parameters is None
    other = catalog["x/mandatory"]
    assert (other.tools, other.zdr, other.reasoning) == (False, False, "mandatory")
    assert other.context_length is None
    assert other.pricing is None
    assert catalog["x/default-on"].reasoning == "default on"
    assert len(catalog) == 3
    assert all("authorization" not in r.headers for r in requests)
    assert {str(r.url) for r in requests} == {
        "https://or.test/api/v1/models",
        "https://or.test/api/v1/models?zdr=true",
    }


@pytest.mark.parametrize(
    "response",
    [httpx2.Response(500), httpx2.Response(200, content=b"<html>"), httpx2.Response(200, json=[])],
)
def test_fetch_catalog_errors(response: httpx2.Response) -> None:
    client = httpx2.Client(
        base_url="https://or.test/api/v1", transport=httpx2.MockTransport(lambda r: response)
    )
    with pytest.raises(CatalogError):
        fetch_catalog(client)


def test_fetch_catalog_keeps_the_detail_fields() -> None:
    model = {
        "id": MISTRAL,
        "name": "Mistral: Mistral Small 3.2 24B",
        "architecture": {"modality": "text+image->text", "tokenizer": "Mistral"},
        "knowledge_cutoff": "2023-10-31",
        "top_provider": {"max_completion_tokens": 16384, "is_moderated": False},
        "pricing": {"prompt": "0.000000075", "completion": "0.0000002", "input_cache_read": "1e-8"},
        "default_parameters": {"temperature": 0.3, "top_p": None, "nested": {"a": 1}},
        "description": "Primera línea.\n\nSegunda línea.",
    }
    client = httpx2.Client(
        base_url="https://or.test/api/v1",
        transport=httpx2.MockTransport(lambda r: httpx2.Response(200, json=listing([model]))),
    )

    info = fetch_catalog(client)[MISTRAL]

    assert info.name == "Mistral: Mistral Small 3.2 24B"
    assert (info.modality, info.tokenizer) == ("text+image->text", "Mistral")
    assert info.knowledge_cutoff == "2023-10-31"
    assert (info.max_completion_tokens, info.moderated) == (16384, False)
    assert info.cache_read_price == pytest.approx(1e-8)
    assert info.cache_write_price is None
    assert info.default_parameters == (("temperature", "0.3"),)
    assert info.description == "Primera línea."


def endpoints_client(
    endpoints: httpx2.Response, zdr: httpx2.Response, requests: list[httpx2.Request]
) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return zdr if request.url.path.endswith("/endpoints/zdr") else endpoints

    return httpx2.Client(base_url="https://or.test/api/v1", transport=httpx2.MockTransport(handler))


def test_fetch_endpoints_parses_providers_and_zdr_without_a_key() -> None:
    raw = {
        "data": {
            "id": MISTRAL,
            "endpoints": [
                {
                    "provider_name": "DeepInfra",
                    "tag": "deepinfra/fp8",
                    "quantization": "fp8",
                    "context_length": 128000,
                    "max_completion_tokens": 16384,
                    "pricing": {"prompt": "0.00000006", "completion": "0.00000016"},
                    "supported_parameters": ["tools", "tool_choice"],
                    "uptime_last_1d": 99.9,
                },
                {"provider_name": "Odd", "tag": "odd", "uptime_last_1d": None},
                {"no": "provider"},
            ],
        }
    }
    zdr = {
        "data": [{"model_id": MISTRAL, "tag": "deepinfra/fp8"}, {"model_id": QWEN, "tag": "odd"}]
    }
    requests: list[httpx2.Request] = []
    client = endpoints_client(
        httpx2.Response(200, json=raw), httpx2.Response(200, json=zdr), requests
    )

    found = fetch_endpoints(client, MISTRAL)

    assert found is not None
    first, odd = found
    assert (first.provider, first.tag, first.quantization) == ("DeepInfra", "deepinfra/fp8", "fp8")
    assert (first.context_length, first.max_completion_tokens) == (128000, 16384)
    assert first.prompt_price == pytest.approx(6e-8)
    assert first.zdr is True and first.tools is True
    assert first.uptime_1d == pytest.approx(99.9)
    assert (odd.zdr, odd.parameters, odd.tools, odd.uptime_1d) == (False, None, False, None)
    assert all("authorization" not in r.headers for r in requests)
    assert [str(r.url) for r in requests] == [
        f"https://or.test/api/v1/models/{MISTRAL}/endpoints",
        "https://or.test/api/v1/endpoints/zdr",
    ]


def test_fetch_endpoints_of_an_unknown_model_is_none() -> None:
    requests: list[httpx2.Request] = []
    client = endpoints_client(httpx2.Response(404), httpx2.Response(500), requests)

    assert fetch_endpoints(client, "made/up") is None
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("endpoints", "zdr"),
    [
        (httpx2.Response(500), httpx2.Response(200, json={"data": []})),
        (
            httpx2.Response(200, json={"data": {"endpoints": {}}}),
            httpx2.Response(200, json={"data": []}),
        ),
        (httpx2.Response(200, json={"data": {"endpoints": []}}), httpx2.Response(503)),
        (
            httpx2.Response(200, json={"data": {"endpoints": []}}),
            httpx2.Response(200, json={"data": {}}),
        ),
    ],
)
def test_fetch_endpoints_errors(endpoints: httpx2.Response, zdr: httpx2.Response) -> None:
    client = endpoints_client(endpoints, zdr, [])
    with pytest.raises(CatalogError) as excinfo:
        fetch_endpoints(client, MISTRAL)
    assert "<" not in str(excinfo.value)


def test_fetch_endpoints_unreachable() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("boom")

    client = httpx2.Client(
        base_url="https://or.test/api/v1", transport=httpx2.MockTransport(handler)
    )
    with pytest.raises(CatalogError, match="unreachable"):
        fetch_endpoints(client, MISTRAL)


# --- run --------------------------------------------------------------------


def test_run_stops_above_max_calls_without_calling(tmp_path: Path) -> None:
    deps, out, recording = make_deps()

    code = main(
        ["run", "--models", f"{MISTRAL},{QWEN}", "--runs", "20", "--out", str(tmp_path)],
        deps=deps,
    )

    planned = 2 * SCENARIO_COUNT * 20
    assert code == 2
    assert f"= {planned} runs: {planned} calls" in out.getvalue()
    assert "above --max-calls 200" in out.getvalue()
    assert recording.providers == []
    assert list(tmp_path.iterdir()) == []


def test_run_stops_without_a_key(tmp_path: Path) -> None:
    deps, out, recording = make_deps(key=None)

    code = main(["run", "--models", MISTRAL, "--runs", "1", "--out", str(tmp_path)], deps=deps)

    assert code == 2
    assert "OPENROUTER_API_KEY is not set" in out.getvalue()
    assert recording.providers == []


def test_yes_lifts_the_cap(tmp_path: Path) -> None:
    deps, _, recording = make_deps()

    code = main(
        [
            "run",
            "--models",
            MISTRAL,
            "--runs",
            "2",
            "--max-calls",
            "3",
            "--yes",
            "--out",
            str(tmp_path),
        ],
        deps=deps,
    )

    assert code == 0
    (provider,) = recording.providers
    assert isinstance(provider, FakeLLMProvider)
    assert len(provider.calls) == 2 * SCENARIO_COUNT


def test_unknown_scenarios_are_refused(tmp_path: Path) -> None:
    deps, out, recording = make_deps()

    code = main(["run", "--models", MISTRAL, "--scenarios", "greeting,nope"], deps=deps)

    assert code == 2
    assert "unknown scenarios ['nope']" in out.getvalue()
    assert recording.providers == []


def run_small(
    tmp_path: Path, *extra: str, builder: Recording | None = None
) -> tuple[int, str, Recording]:
    deps, out, recording = make_deps(builder=builder)
    code = main(
        [
            "run",
            "--models",
            f"{MISTRAL},{QWEN}",
            "--runs",
            "2",
            "--scenarios",
            "greeting,understand_vague,understand_confirmed",
            "--out",
            str(tmp_path),
            *extra,
        ],
        deps=deps,
    )
    return code, out.getvalue(), recording


def test_run_writes_the_report_and_prints_the_tables(tmp_path: Path) -> None:
    code, text, recording = run_small(tmp_path)

    assert code == 0
    (provider,) = recording.providers
    assert isinstance(provider, FakeLLMProvider)
    assert [c.model for c in provider.calls] == [MISTRAL] * 6 + [QWEN] * 6
    assert "Plan: 2 model(s) x 3 scenario(s) x 2 run(s) = 12 runs: 12 calls" in text
    assert f"[1/12] {MISTRAL} understand_vague #1 PASS" in text
    assert f"[3/12] {MISTRAL} understand_confirmed #1 FAIL missing_tool" in text
    assert "67% (" in text  # 4 of 6 runs pass per model
    assert "understand_confirmed  0/2" in text
    assert "Failures:" in text
    assert "on the engine's prompts (draft-" in text
    (path,) = tmp_path.iterdir()
    assert path.name == "20261112T103000Z.json"
    assert f"Report: {path}" in text

    report = json.loads(path.read_text())
    config = report["config"]
    assert config["models"] == [MISTRAL, QWEN]
    assert config["runs"] == 2
    # The scenarios keep their fixed order, whatever the order of --scenarios.
    assert config["scenarios"] == ["understand_vague", "understand_confirmed", "greeting"]
    assert config["planned_calls"] == 12
    assert config["data_collection"] == "deny"
    assert config["reasoning_effort"] is None
    assert config["prices_per_token"][MISTRAL] == {"prompt": 1e-7, "completion": 3e-7}
    assert config["started_at"] == "2026-11-12T10:30:00Z"
    assert config["include_raw"] is False
    assert [m["model"] for m in report["models"]] == [MISTRAL, QWEN]
    assert report["models"][0]["pass_rate"]["successes"] == 4
    assert SECRET not in path.read_text()
    assert KEY not in path.read_text()
    assert KEY not in text


def test_include_raw_stores_model_output(tmp_path: Path) -> None:
    run_small(tmp_path, "--include-raw")

    (path,) = tmp_path.iterdir()
    assert SECRET in path.read_text()


def test_a_second_report_in_the_same_second_gets_a_suffix(tmp_path: Path) -> None:
    run_small(tmp_path)
    run_small(tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "20261112T103000Z-1.json",
        "20261112T103000Z.json",
    ]


@pytest.mark.parametrize(("flag", "expected"), [("none", "none"), ("default", None)])
def test_reasoning_effort_override(tmp_path: Path, flag: str, expected: str | None) -> None:
    _, _, recording = run_small(tmp_path, "--reasoning-effort", flag)

    (settings,) = recording.settings
    assert settings.llm_reasoning_effort == expected


def test_all_errors_exit_one(tmp_path: Path) -> None:
    code, text, _ = run_small(tmp_path, builder=Recording(AlwaysRateLimited))

    assert code == 1
    assert "ERROR LLMRateLimitError" in text
    (path,) = tmp_path.iterdir()
    report = json.loads(path.read_text())
    assert report["models"][0]["errors"] == 6


def test_run_continues_without_the_listing(tmp_path: Path) -> None:
    deps, out, _ = make_deps(catalog=CatalogError("OpenRouter models listing unreachable"))

    code = main(
        [
            "run",
            "--models",
            MISTRAL,
            "--runs",
            "1",
            "--scenarios",
            "greeting",
            "--out",
            str(tmp_path),
        ],
        deps=deps,
    )

    assert code == 0
    assert "no price estimates" in out.getvalue()


def test_run_warns_about_unlisted_or_toolless_models(tmp_path: Path) -> None:
    deps, out, _ = make_deps()

    main(
        [
            "run",
            "--models",
            "made/up,old/no-tools",
            "--runs",
            "1",
            "--scenarios",
            "greeting",
            "--out",
            str(tmp_path),
        ],
        deps=deps,
    )

    text = out.getvalue()
    assert "made/up is not in the models listing" in text
    assert "old/no-tools declares no tool support" in text


@pytest.mark.parametrize(
    "argv",
    [
        ["run", "--models", ","],
        ["run", "--models", MISTRAL, "--runs", "0"],
        ["run", "--models", MISTRAL, "--reasoning-effort", "extreme"],
        ["run"],
        ["models", "--list", "--model", MISTRAL],
        ["models", "--all"],
        ["models", "--model", MISTRAL, "--match", "mistral"],
        ["models", "--detail", MISTRAL, "--model", MISTRAL],
        ["models", "--detail", MISTRAL, "--list"],
        ["models", "--detail", MISTRAL, "--all"],
        ["models", "--sort", "in"],
        ["models", "--list", "--sort", "price"],
        ["models", "--list", "--sort", "in,-in"],
        ["models", "--list", "--sort", "in,"],
        ["models", "--list", "--sort"],
    ],
)
def test_bad_arguments_exit_two(argv: list[str]) -> None:
    deps, _, _ = make_deps()

    with pytest.raises(SystemExit) as excinfo:
        main(argv, deps=deps)
    assert excinfo.value.code == 2


# --- The committed example report -------------------------------------------


def keys(report: dict[str, Any]) -> dict[str, Any]:
    model = report["models"][0]
    return {
        "top": sorted(report),
        "config": sorted(report["config"]),
        "model": sorted(model),
        "scenario_summary": sorted(model["scenarios"][0]),
        "run": sorted(model["runs_detail"][0]),
    }


def test_the_example_report_matches_the_current_structure(tmp_path: Path) -> None:
    example = json.loads((PROJECT_ROOT / "eval/llm/example-report.json").read_text())
    run_small(tmp_path)
    (path,) = tmp_path.iterdir()
    current = json.loads(path.read_text())

    assert example["report_version"] == REPORT_VERSION
    assert keys(example) == keys(current)


def test_build_report_is_reachable_from_a_fake_run() -> None:
    """Guards the helpers the example report was generated with."""
    scenarios = build_scenarios()[:1]
    provider = FakeLLMProvider(
        [tool_calls_response(tool_call("record_field", {})), text_response("¿Qué ocurre?")]
    )
    results = run_check(provider, models=[MISTRAL], scenarios=scenarios, runs=1)

    report = build_report(
        config={}, scenarios=scenarios, results=results, summaries=summarize(results, scenarios)
    )

    assert report["models"][0]["runs_detail"][0]["failures"] == [
        "schema_violation",
        "wrong_arguments",
    ]
