"""`ayo-llm-check`: check how reliably models call tools, through OpenRouter.

    ayo-llm-check models [--model ID ...]
    ayo-llm-check models --list [--all] [--match TEXT ...] [--sort COL,-COL]
    ayo-llm-check models --detail ID
    ayo-llm-check run --models A,B [--runs 3] [--out eval/llm/] [--max-calls 200] [--yes]
                      [--scenarios ID,ID] [--reasoning-effort EFFORT] [--include-raw]

`run` makes real, billed calls: it prints the plan and stops above `--max-calls` unless
`--yes`. The scenarios are drafts (see scenarios.py). Output and reports never hold the
key; reports hold no model output unless `--include-raw`.
"""

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any, TextIO, get_args

from ayo_copilot.config import LLMSettings, ReasoningEffort
from ayo_copilot.conversation.prompt_files import load_prompts
from ayo_copilot.llm.build import build_llm_provider
from ayo_copilot.llm.check.catalog import (
    CatalogError,
    EndpointInfo,
    ModelInfo,
    catalog_client,
    fetch_catalog,
    fetch_endpoints,
)
from ayo_copilot.llm.check.report import build_report
from ayo_copilot.llm.check.runner import (
    MAX_CALLS_PER_RUN,
    ModelSummary,
    Rate,
    RunResult,
    planned_calls,
    run_check,
    summarize,
)
from ayo_copilot.llm.check.scenarios import PROMPTS_VERSION, build_scenarios
from ayo_copilot.llm.provider import LLMProvider

DEFAULT_OUT = Path("eval/llm")
DEFAULT_MAX_CALLS = 200
EXIT_OK, EXIT_FAILED, EXIT_ABORTED = 0, 1, 2


def _default_catalog(settings: LLMSettings) -> dict[str, ModelInfo]:
    with catalog_client(settings.openrouter_base_url) as client:
        return fetch_catalog(client)


def _default_endpoints(settings: LLMSettings, model_id: str) -> list[EndpointInfo] | None:
    with catalog_client(settings.openrouter_base_url) as client:
        return fetch_endpoints(client, model_id)


@dataclass
class Deps:
    """What the command talks to; tests replace these."""

    settings: Callable[[], LLMSettings] = LLMSettings
    build_provider: Callable[[LLMSettings], LLMProvider] = build_llm_provider
    catalog: Callable[[LLMSettings], dict[str, ModelInfo]] = _default_catalog
    endpoints: Callable[[LLMSettings, str], list[EndpointInfo] | None] = _default_endpoints
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    stdout: TextIO = field(default_factory=lambda: sys.stdout)


def entrypoint() -> None:
    """The console script: the provider's per-call lines only show on WARNING (errors)."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    sys.exit(main())


def main(argv: Sequence[str] | None = None, *, deps: Deps | None = None) -> int:
    deps = deps or Deps()
    parser = _parser()
    args = parser.parse_args(_join_sort(sys.argv[1:] if argv is None else list(argv)))
    if args.command == "models" and not args.list and (args.all or args.match or args.sort):
        parser.error("--all, --match and --sort need --list")
    out = deps.stdout
    if args.command == "models":
        return _models(args, deps, out)
    return _run(args, deps, out)


def _join_sort(argv: list[str]) -> list[str]:
    """`--sort -in` -> `--sort=-in`: argparse reads a separate value with a leading `-`
    as an option."""
    joined: list[str] = []
    values = iter(argv)
    for arg in values:
        if arg == "--sort":
            value = next(values, None)
            joined.append(arg if value is None else f"--sort={value}")
        else:
            joined.append(arg)
    return joined


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ayo-llm-check",
        description="Check how reliably models call tools (OpenRouter), on the engine's prompts.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    models = sub.add_parser(
        "models",
        help="check the given models, or list the usable ones (free; no key)",
        description=(
            "Read OpenRouter's public models listing (free; no key). With --model (default"
            " LLM_MODEL): tool support, context, prices, ZDR, reasoning and the parameters we"
            " send that each model refuses; exits 1 if a model is not listed, declares no"
            " tool support or refuses a parameter. With --list: the models these settings can"
            " use (or every model with --all), sorted by id; always exits 0. With --detail:"
            " one model's details and its providers; exits 0 if at least one provider can"
            " take our calls, 1 otherwise."
        ),
    )
    which = models.add_mutually_exclusive_group()
    which.add_argument(
        "--model",
        action="append",
        dest="models",
        metavar="ID",
        help="repeatable; default LLM_MODEL",
    )
    which.add_argument(
        "--list",
        action="store_true",
        help="list the models our calls can use (tools, no refused parameter, ZDR if LLM_ZDR)",
    )
    which.add_argument(
        "--detail", metavar="ID", help="one model in detail, with one row per provider"
    )
    models.add_argument("--all", action="store_true", help="with --list: every listed model")
    models.add_argument(
        "--match",
        action="append",
        metavar="TEXT",
        help="with --list: ids containing TEXT (any case); repeatable, any of them",
    )
    models.add_argument(
        "--sort",
        type=_sort_keys,
        metavar="COL,-COL",
        help=(
            f"with --list: comma-separated columns ({', '.join(SORT_COLUMNS)}); prices"
            " cheapest first, context and max-out largest first, model A-Z; a leading -"
            " reverses one; missing values last, then by model"
        ),
    )

    run = sub.add_parser("run", help="run the scenarios against models (real, billed calls)")
    run.add_argument("--models", required=True, type=_id_list, help="comma-separated model ids")
    run.add_argument("--runs", type=_positive_int, default=3, help="runs per scenario (default 3)")
    run.add_argument("--out", type=Path, default=DEFAULT_OUT, help="report directory")
    run.add_argument(
        "--max-calls",
        type=_positive_int,
        default=DEFAULT_MAX_CALLS,
        help=(
            "stop before calling if more runs (first calls) are planned; follow-ups come on"
            f" top (default {DEFAULT_MAX_CALLS})"
        ),
    )
    run.add_argument("--yes", action="store_true", help="run even above --max-calls")
    run.add_argument("--scenarios", type=_id_list, help="comma-separated scenario ids")
    run.add_argument(
        "--reasoning-effort",
        choices=[*get_args(ReasoningEffort), "default"],
        help="override LLM_REASONING_EFFORT for this run ('default': the model's own)",
    )
    run.add_argument(
        "--include-raw", action="store_true", help="store model text and tool arguments"
    )
    return parser


@dataclass(frozen=True)
class SortColumn:
    value: Callable[[ModelInfo], str | float | None]
    descending: bool  # the column's usual order


SORT_COLUMNS: dict[str, SortColumn] = {
    "model": SortColumn(lambda m: m.id, descending=False),
    "context": SortColumn(lambda m: m.context_length, descending=True),
    "in": SortColumn(lambda m: m.prompt_price, descending=False),
    "out": SortColumn(lambda m: m.completion_price, descending=False),
    "max-out": SortColumn(lambda m: m.max_completion_tokens, descending=True),
}


def _sort_keys(value: str) -> list[tuple[str, bool]]:
    """`in,-context` -> [("in", False), ("context", True)]: (column, reversed)."""
    keys: list[tuple[str, bool]] = []
    for part in (p.strip() for p in value.split(",")):
        name = part.removeprefix("-")
        if name not in SORT_COLUMNS:
            choices = ", ".join(SORT_COLUMNS)
            raise argparse.ArgumentTypeError(f"unknown column {part!r} (choose from {choices})")
        if any(name == seen for seen, _ in keys):
            raise argparse.ArgumentTypeError(f"column {name!r} given twice")
        keys.append((name, part.startswith("-")))
    return keys


def sort_models(models: list[ModelInfo], keys: Sequence[tuple[str, bool]]) -> list[ModelInfo]:
    """Sorted by each key in turn, in its usual order unless reversed; missing values last
    whatever the order; model id breaks ties. Stable passes, the last key first."""
    ordered = sorted(models, key=lambda m: m.id)
    for name, reverse in reversed(keys):
        column = SORT_COLUMNS[name]
        present = [m for m in ordered if column.value(m) is not None]
        missing = [m for m in ordered if column.value(m) is None]
        present.sort(key=column.value, reverse=column.descending != reverse)  # type: ignore[arg-type]
        ordered = present + missing
    return ordered


def _id_list(value: str) -> list[str]:
    ids = list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    if not ids:
        raise argparse.ArgumentTypeError("expected one or more comma-separated ids")
    return ids


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {value!r}") from None
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


# --- models -----------------------------------------------------------------


def _models(args: argparse.Namespace, deps: Deps, out: TextIO) -> int:
    settings = deps.settings()
    try:
        catalog = deps.catalog(settings)
    except CatalogError as exc:
        print(f"error: {exc}", file=out)
        return EXIT_ABORTED
    sent = sent_parameters(settings)
    if args.detail:
        return _detail(args.detail, deps, settings, catalog, sent, out)
    if args.list:
        return _list_models(args, settings, catalog, sent, out)
    ids = list(dict.fromkeys(args.models or [settings.llm_model]))
    rows = []
    ok = True
    for model_id in ids:
        info = catalog.get(model_id)
        if info is None:
            ok = False
            rows.append([model_id, "NOT LISTED", "-", "-", "-", "-", "-", "-"])
            continue
        refused = unsupported(info, sent)
        ok = ok and info.tools and not refused
        rows.append(_model_row(info, refused))
    print(_table(MODEL_HEADERS, rows), file=out)
    if not ok:
        print(
            "Some models are not listed, declare no tool support or refuse a parameter we"
            " send (OpenRouter then finds no endpoint: HTTP 404).",
            file=out,
        )
    return EXIT_OK if ok else EXIT_FAILED


MODEL_HEADERS = ["model", "tools", "context", "$/M in", "$/M out", "zdr", "reasoning", "refuses"]


def _model_row(info: ModelInfo, refused: list[str] | None) -> list[str]:
    return [
        info.id,
        "yes" if info.tools else "NO",
        f"{info.context_length:,}" if info.context_length else "-",
        _per_million(info.prompt_price),
        _per_million(info.completion_price),
        "yes" if info.zdr else "no",
        info.reasoning,
        "?" if refused is None else ",".join(refused) or "-",
    ]


def _list_models(
    args: argparse.Namespace,
    settings: LLMSettings,
    catalog: dict[str, ModelInfo],
    sent: tuple[str, ...],
    out: TextIO,
) -> int:
    """Every listed model, sorted by `--sort` (default: id); by default only those our
    calls can use. A listing, not a check: it exits 0 even when nothing is shown."""
    needles = [text.lower() for text in args.match or []]
    shown: list[tuple[ModelInfo, list[str] | None]] = []
    for info in sort_models(list(catalog.values()), args.sort or []):
        if needles and not any(needle in info.id.lower() for needle in needles):
            continue
        refused = unsupported(info, sent)
        if not args.all and not usable(info, refused, zdr_required=settings.llm_zdr):
            continue
        shown.append((info, refused))
    if shown:
        headers = [*MODEL_HEADERS[:3], "max out", *MODEL_HEADERS[3:]]
        rows = []
        for info, refused in shown:
            row = _model_row(info, refused)
            max_out = info.max_completion_tokens
            rows.append([*row[:3], f"{max_out:,}" if max_out else "-", *row[3:]])
        print(_table(headers, rows), file=out)
    scope = "listed models" if args.all else "listed models usable with these settings"
    print(f"{len(shown)} of {len(catalog)} {scope} shown.", file=out)
    return EXIT_OK


def usable(info: ModelInfo, refused: list[str] | None, *, zdr_required: bool) -> bool:
    """Tools, no sent parameter refused (unknown parameters pass, as in the check) and a
    ZDR endpoint when `LLM_ZDR` asks for one."""
    return info.tools and not refused and (info.zdr or not zdr_required)


ENDPOINT_HEADERS = [
    "provider",
    "tag",
    "quant",
    "context",
    "max out",
    "$/M in",
    "$/M out",
    "zdr",
    "uptime 1d",
    "refuses",
    "usable",
]


def _detail(
    model_id: str,
    deps: Deps,
    settings: LLMSettings,
    catalog: dict[str, ModelInfo],
    sent: tuple[str, ...],
    out: TextIO,
) -> int:
    """One model and its providers. Exit 0 when at least one provider can take our calls."""
    try:
        endpoints = deps.endpoints(settings, model_id)
    except CatalogError as exc:
        print(f"error: {exc}", file=out)
        return EXIT_ABORTED
    info = catalog.get(model_id)
    if info is None and endpoints is None:
        print(f"{model_id}: NOT LISTED", file=out)
        return EXIT_FAILED
    if info is None:
        print(f"{model_id}: not in the models listing; its providers:", file=out)
    else:
        for label, value in _detail_lines(info, sent):
            print(f"{label + ':':<15}{value}", file=out)
    print(file=out)
    endpoints = endpoints or []
    usable_count = 0
    rows = []
    for endpoint in endpoints:
        refused = endpoint_refuses(endpoint, sent)
        ok = None if refused is None else not refused and (endpoint.zdr or not settings.llm_zdr)
        usable_count += ok is True
        rows.append(
            [
                endpoint.provider,
                endpoint.tag,
                endpoint.quantization or "-",
                f"{endpoint.context_length:,}" if endpoint.context_length else "-",
                f"{endpoint.max_completion_tokens:,}" if endpoint.max_completion_tokens else "-",
                _per_million(endpoint.prompt_price),
                _per_million(endpoint.completion_price),
                "yes" if endpoint.zdr else "no",
                "-" if endpoint.uptime_1d is None else f"{endpoint.uptime_1d:.1f}%",
                "?" if refused is None else ",".join(refused) or "-",
                "?" if ok is None else "yes" if ok else "no",
            ]
        )
    if rows:
        print(_table(ENDPOINT_HEADERS, rows), file=out)
    print(f"{usable_count} of {len(endpoints)} endpoints usable with these settings.", file=out)
    return EXIT_OK if usable_count else EXIT_FAILED


def _detail_lines(info: ModelInfo, sent: tuple[str, ...]) -> list[tuple[str, str]]:
    refused = unsupported(info, sent)
    marked = {"tools", *sent}
    parameters = (
        "-"
        if info.parameters is None
        else ", ".join(f"{p}*" if p in marked else p for p in sorted(info.parameters))
    )
    cache = [
        f"{label} {_per_million(price)}"
        for label, price in (("read", info.cache_read_price), ("write", info.cache_write_price))
        if price is not None
    ]
    return [
        ("model", info.id if info.name is None else f"{info.id} ({info.name})"),
        ("modality", info.modality or "-"),
        ("tokenizer", info.tokenizer or "-"),
        ("cutoff", info.knowledge_cutoff or "-"),
        ("context", f"{info.context_length:,}" if info.context_length else "-"),
        (
            "max out",
            f"{info.max_completion_tokens:,}" if info.max_completion_tokens else "-",
        ),
        ("moderated", "-" if info.moderated is None else "yes" if info.moderated else "no"),
        (
            "$/M in, out",
            f"{_per_million(info.prompt_price)}, {_per_million(info.completion_price)}",
        ),
        ("$/M cache", ", ".join(cache) or "-"),
        ("zdr", "yes" if info.zdr else "no"),
        ("tools", "yes" if info.tools else "NO"),
        ("reasoning", info.reasoning),
        ("defaults", ", ".join(f"{k} {v}" for k, v in info.default_parameters) or "-"),
        ("parameters", f"{parameters}  (* we send)"),
        ("refuses", "?" if refused is None else ",".join(refused) or "-"),
        ("description", info.description or "-"),
    ]


def endpoint_refuses(endpoint: EndpointInfo, sent: tuple[str, ...]) -> list[str] | None:
    """`tools` and the sent parameters the endpoint does not list; None when it lists none.
    With `require_parameters`, OpenRouter routes only to endpoints that list them all."""
    if endpoint.parameters is None:
        return None
    return [name for name in ("tools", *sent) if name not in endpoint.parameters]


def sent_parameters(settings: LLMSettings) -> tuple[str, ...]:
    """The optional parameters a call sends with these settings (`tools` has its own
    column). With `require_parameters`, one the model refuses leaves no endpoint."""
    sent = ["max_tokens", "tool_choice"]
    if settings.llm_temperature is not None:
        sent.append("temperature")
    if settings.llm_reasoning_effort is not None:
        sent.append("reasoning")
    return tuple(sent)


def unsupported(info: ModelInfo, sent: tuple[str, ...]) -> list[str] | None:
    """The sent parameters the model does not list; None when it lists none at all."""
    if info.parameters is None:
        return None
    return [name for name in sent if name not in info.parameters]


def _per_million(price: float | None) -> str:
    return "-" if price is None else f"{price * 1_000_000:.3f}"


# --- run --------------------------------------------------------------------


def _run(args: argparse.Namespace, deps: Deps, out: TextIO) -> int:
    settings = deps.settings()
    if args.reasoning_effort is not None:
        effort = None if args.reasoning_effort == "default" else args.reasoning_effort
        settings = settings.model_copy(update={"llm_reasoning_effort": effort})
    prompts = load_prompts()
    scenarios = build_scenarios(prompts)
    if args.scenarios:
        known = {s.id for s in scenarios}
        unknown = [s for s in args.scenarios if s not in known]
        if unknown:
            print(f"error: unknown scenarios {unknown}; known: {sorted(known)}", file=out)
            return EXIT_ABORTED
        scenarios = tuple(s for s in scenarios if s.id in args.scenarios)
    models: list[str] = args.models
    total = planned_calls(models, scenarios, args.runs)

    print(
        f"Plan: {len(models)} model(s) x {len(scenarios)} scenario(s) x {args.runs} run(s)"
        f" = {total} runs: {total} calls, plus a follow-up after each round of tool calls"
        f" (at most {MAX_CALLS_PER_RUN} calls a run). Real calls, billed by OpenRouter.",
        file=out,
    )
    if total > args.max_calls and not args.yes:
        print(
            f"Stopped: {total} runs is above --max-calls {args.max_calls}."
            " Lower --runs, or pass --yes.",
            file=out,
        )
        return EXIT_ABORTED
    if settings.openrouter_api_key is None:
        print("Stopped: OPENROUTER_API_KEY is not set (environment or .env).", file=out)
        return EXIT_ABORTED

    catalog = _catalog_or_empty(deps, settings, out)
    for model in models:
        info = catalog.get(model)
        if info is None:
            print(f"warning: {model} is not in the models listing; no price estimate", file=out)
        elif not info.tools:
            print(f"warning: {model} declares no tool support", file=out)

    provider = deps.build_provider(settings)
    started = deps.now()
    done = 0

    def progress(result: RunResult) -> None:
        nonlocal done
        done += 1
        print(f"[{done}/{total}] {_progress_line(result)}", file=out, flush=True)

    try:
        results = run_check(
            provider, models=models, scenarios=scenarios, runs=args.runs, on_result=progress
        )
    finally:
        close = getattr(provider, "close", None)
        if close is not None:
            close()
    finished = deps.now()

    prices = {m: catalog[m].pricing for m in models if m in catalog and catalog[m].pricing}
    summaries = summarize(results, scenarios, prices=prices)
    print("", file=out)
    print(_model_table(summaries), file=out)
    print("", file=out)
    print(_scenario_table(summaries, [s.id for s in scenarios]), file=out)
    for line in _failure_lines(summaries):
        print(line, file=out)
    print(
        f"\nOne turn per run on the engine's prompts ({PROMPTS_VERSION}): these numbers"
        " compare tool-calling discipline, not whole conversations. Read the 95% intervals;"
        " overlapping intervals cannot rank models. Approximate costs use the listed prices.",
        file=out,
    )

    config = {
        "models": models,
        "runs": args.runs,
        "scenarios": [s.id for s in scenarios],
        "planned_calls": total,
        "temperature": settings.llm_temperature,
        "max_tokens": settings.llm_max_tokens,
        "reasoning_effort": settings.llm_reasoning_effort,
        "data_collection": settings.llm_data_collection,
        "zdr": settings.llm_zdr,
        "base_url": settings.openrouter_base_url,
        "prompts_version": PROMPTS_VERSION,
        "prompts_sha256": prompts.sha256,
        "prices_per_token": {
            m: (
                {"prompt": catalog[m].prompt_price, "completion": catalog[m].completion_price}
                if m in catalog
                else None
            )
            for m in models
        },
        "started_at": _iso(started),
        "finished_at": _iso(finished),
        "ayo_copilot_version": version("ayo-copilot"),
    }
    report = build_report(
        config=config,
        scenarios=scenarios,
        results=results,
        summaries=summaries,
        include_raw=args.include_raw,
    )
    path = _write_report(report, args.out, started)
    print(f"Report: {path}", file=out)
    return EXIT_FAILED if all(r.passed is None for r in results) else EXIT_OK


def _catalog_or_empty(deps: Deps, settings: LLMSettings, out: TextIO) -> dict[str, ModelInfo]:
    try:
        return deps.catalog(settings)
    except CatalogError as exc:
        print(f"warning: {exc}; no price estimates", file=out)
        return {}


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_report(report: dict[str, Any], directory: Path, started: datetime) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stem = started.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"{stem}.json"
    suffix = 1
    while path.exists():
        path = directory / f"{stem}-{suffix}.json"
        suffix += 1
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# --- Output formatting ------------------------------------------------------


def _progress_line(result: RunResult) -> str:
    if result.passed is None:
        status = f"ERROR {result.error}"
    elif result.passed:
        status = "PASS"
    else:
        status = "FAIL " + ",".join(result.failures)
    latency = f" {result.latency_ms} ms" if result.latency_ms is not None else ""
    calls = f" ({result.llm_calls} calls)" if result.llm_calls > 1 else ""
    return f"{result.model} {result.scenario_id} #{result.run} {status}{latency}{calls}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(str(c)) for c in column) for column in zip(headers, *rows, strict=False)]

    def line(cells: list[str]) -> str:
        return "  ".join(str(c).ljust(w) for c, w in zip(cells, widths, strict=True)).rstrip()

    return "\n".join([line(headers), line(["-" * w for w in widths]), *map(line, rows)])


def _rate(r: Rate) -> str:
    if r.value is None or r.low is None or r.high is None:
        return "-"
    return f"{r.value:.0%} ({r.low:.0%}-{r.high:.0%}) {r.successes}/{r.total}"


def _number(value: float | None, digits: int = 0) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _usd(value: float | None) -> str:
    return "-" if value is None else f"${value:.6f}"


def _model_table(summaries: Sequence[ModelSummary]) -> str:
    headers = [
        "model",
        "pass (95% CI)",
        "bad args (95% CI)",
        "errors",
        "truncated",
        "calls",
        "p50/p95 ms",
        "tokens in/out/reasoning",
        "cost/run",
        "approx/run",
    ]
    rows = [
        [
            s.model,
            _rate(s.pass_rate),
            _rate(s.bad_argument_rate),
            str(s.errors),
            str(s.truncated),
            str(s.llm_calls),
            f"{_number(s.latency_p50_ms)}/{_number(s.latency_p95_ms)}",
            "/".join(
                _number(v)
                for v in (s.avg_prompt_tokens, s.avg_completion_tokens, s.avg_reasoning_tokens)
            ),
            _usd(s.avg_cost_reported),
            _usd(s.avg_cost_estimated),
        ]
        for s in summaries
    ]
    return _table(headers, rows)


def _scenario_table(summaries: Sequence[ModelSummary], scenario_ids: Sequence[str]) -> str:
    rows = []
    for scenario_id in scenario_ids:
        row = [scenario_id]
        for summary in summaries:
            s = next(x for x in summary.scenarios if x.scenario_id == scenario_id)
            cell = f"{s.pass_rate.successes}/{s.pass_rate.total}"
            if s.errors:
                cell += f" ({s.errors} err)"
            row.append(cell)
        rows.append(row)
    return _table(["scenario", *[s.model for s in summaries]], rows)


def _failure_lines(summaries: Sequence[ModelSummary]) -> list[str]:
    lines = []
    for summary in summaries:
        for s in summary.scenarios:
            if s.failures:
                reasons = ", ".join(f"{reason} x{count}" for reason, count in s.failures.items())
                lines.append(f"  {summary.model} {s.scenario_id}: {reasons}")
    return ["\nFailures:", *lines] if lines else []
