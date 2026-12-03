# LLM provider milestone: plan and progress

The first brick of the conversation engine: an `LLMProvider` interface, an
`OpenRouterProvider`, a scripted `FakeLLMProvider`, settings, and the `ayo-llm-check`
command that measures how reliably candidate models call tools. No endpoint, no
conversation logic. Spec: `plans/claude-code-prompt-llm-provider.md` (untracked, like the
earlier specs; pasted into the session on 2026-11-12). This file holds the agreed
deviations, which win over the spec, the plan and the progress log.

## Next (resume here)
**Superseded (2026-11-12):** L7 will not run as planned below. The conversation engine
milestone replaces the draft tools with the real ones, so the billed check runs once, in
its step E11 (decision 10 in `plans/engine-progress.md`). The plan below is kept for
reference.

**Paused before L7 (2026-11-12)**, at the user's request: they do not want to spend the
OpenRouter credit yet. L1-L6 are done and committed (not pushed). Resume only when the
user says so, starting with the L7 plan proposed on 2026-11-12 (all billed, estimated
under USD 0.05; the account has about USD 5):
1. `ayo-llm-check models` on both candidates (free).
2. `run --models mistralai/mistral-small-3.2-24b-instruct,qwen/qwen3-32b --runs 3` (54 calls).
3. Qwen3 with `--reasoning-effort none --runs 3` (27 calls).
4. Both with `LLM_ZDR=true --runs 1` (18 calls).
5. Results in this log, the default model revisited, and the spec's final report.
A cheaper alternative offered: a smoke run, Mistral only, `--runs 1` (9 calls, about
USD 0.0005).

## Decisions (agreed 2026-11-12)
1. **The repo's patterns win over the spec's names.** There is no `HttpEmbedder`: the model
   is `VoyageEmbedder` (sync, shared `httpx2.Client`, injectable `sleep`, response bodies
   dropped from errors). The client is `httpx2`, not `httpx`. There is no `ayo-eval` entry
   point (that harness is parked): `ayo-llm-check` is a new `[project.scripts]` entry.
2. **One commit per step** (the repo's rule), not the spec's "small commits".
3. **`LLMSettings` is its own settings class**, inherited by `Settings` (like
   `DatabaseSettings`), so `ayo-llm-check` runs with only the OpenRouter key: no admin key,
   no database. Nothing in it is required at startup.
4. **Default model `mistralai/mistral-small-3.2-24b-instruct`** (provisional, revisit after
   the L7 run): no reasoning by default, so cheaper and faster per turn than Qwen3-32B, and
   Mistral itself is among its OpenRouter providers.
5. **`LLM_TEMPERATURE=0.2`, always sent.** Leaving it unset would not give the model
   author's recommended value but the upstream provider's default (OpenRouter documents
   1.0), which varies with routing. No way to turn it off.
6. **`LLM_REASONING_EFFORT`**, unset by default (the model's own default); `run` will get a
   `--reasoning-effort` flag to compare. Reasoning is billed as output tokens.
7. **`LLM_ZDR`** (default `false`) next to `LLM_DATA_COLLECTION=deny`: stricter routing,
   possibly fewer providers; the trade-off goes in ADR 0003.
8. **Types are immutable tuples**: `tool_calls` is `tuple[ToolCall, ...]` (lists are
   accepted and converted); the provider interface still takes lists. Two optional
   additions: `LLMResponse.reasoning` and `Usage.reasoning_tokens`. Message content, tool
   arguments, response text and reasoning are left out of `repr`.
9. **`tool_choice: "required"` is kept** though OpenRouter only documents `none`, `auto`
   and a forced function; it is sent as is and the live test shows whether it works.
10. **`FakeLLMProvider` lives in the package** (`ayo_copilot.llm.fake`), like `FakeEmbedder`.
   It rejects malformed requests with the same `check_request` the real provider will use,
   but does not check that scripted calls name offered tools (the check's tests need that).
11. **`provider.require_parameters: true` on every request**, not only when tools are
   offered: it also guarantees `temperature`, `max_tokens` and `reasoning` are honoured.
12. **`parallel_tool_calls` is not sent** (OpenRouter's default, true, is wanted: scenario 1
   expects several `record_field` calls in one turn).
13. **History carries each tool call's raw arguments verbatim**, invalid JSON included; the
   orchestrator decides what to do with invalid calls.
14. **`ayo-llm-check models` also reports whether each model has a ZDR endpoint** (agreed
   2026-11-12), and L7 tries a run with `LLM_ZDR=true`.
15. **An error in a 200 is mapped by its `code`** like an HTTP status (e.g. `502` ->
   `LLMUnavailableError`), keeping `status=200`; with no usable code it is an
   `LLMResponseError`. A missing tool call id becomes `call_<index>`; arguments sent as an
   object are accepted and re-serialized.
16. **Generation ids are logged** (agreed 2026-11-12): `LLMResponse.generation_id`, and on the
   final error `LLMError.generation_ids` for every attempt that had one, so the cost of
   failed or retried calls can be looked up at OpenRouter without storing usage here.
17. **`LLMResponse.latency_ms` is the whole call**, retries and waits included, and
   `LLMResponse.attempts` counts the attempts. The final error carries `attempts` and says
   "after N attempts" when there was more than one.
18. **Retry rules**: `LLMRateLimitError` and `LLMUnavailableError` only (so a `402` with
   `Retry-After` is still not retried); `Retry-After` wins over backoff; backoff is full
   jitter up to 1, 2, 4, ... s, capped at 10 s; no wait may end past the budget (a long
   `Retry-After` fails at once). A request in flight is not cut by the budget.
19. **The provider is built at startup, not lazily** (the spec said "built lazily"):
   building makes no request and checks no key, so only the key check is lazy, which is
   what lets the app run without one. `build_llm_provider` lives in `llm/build.py`.
20. **The live tool test runs twice**, forced by name and with `tool_choice: "required"`
   (answers decision 9): three requests in all.
21. **The check code lives in `llm/check/`** (`scenarios.py`, `evaluate.py`, `runner.py`,
   `report.py`), not `llm/scenarios.py` as the spec said, to keep it apart from the provider
   code the app uses.
22. **Rates carry a 95% Wilson interval** (agreed 2026-11-12): pass rates per model and
   scenario and the bad-argument rate, so small samples are not over-read (22/27 and 25/27
   overlap). Rounded to 4 decimals.
23. **Provider errors are not model failures**: a run that raises `LLMError` is counted as an
   error (by class name) and left out of the pass rate.
24. **"Asks a question" means the text contains "?"**, a labelled heuristic; the meaning of
   the text is not judged. Failure details name tools and schema locations, never values.
25. **Two costs per call**: the average `cost` OpenRouter reported, and an approximate one
   from tokens x listed prices (`None` without prices).
26. **`--scenarios` keeps the scenarios' fixed order**, whatever order the flag lists, so
   reports stay comparable. `--reasoning-effort default` clears `LLM_REASONING_EFFORT`.
27. **Exit codes**: `models` 0 / 1 (a model unlisted or without tools) / 2 (listing failed);
   `run` 0 once the report is written (no pass threshold), 1 if every call errored, 2 when
   stopped before calling (cap, no key, unknown scenario, bad arguments).
28. **A 404 says "no endpoint matches the model, routing or data policy"** and names
   `LLM_MODEL`, `LLM_DATA_COLLECTION`, `LLM_ZDR` (still `LLMBadRequestError`, not retried).
29. **The models listing is read without a key** (it is public): `/models` and
   `/models?zdr=true`. Its reasoning column shows what is listed: Qwen3 only says
   `mandatory: false` ("optional"), though it reasons by default.

## Order of work (one commit per step, brief first, stop after each)
- [x] **L1** Types, errors, `LLMProvider` protocol, `check_request`, `FakeLLMProvider`,
  `LLMSettings`, `.env.example` (and a test that it lists every setting), README.
- [x] **L2** `OpenRouterProvider`: request building (tools, routing preferences, data
  policy, reasoning effort, per-call model), response parsing (invalid arguments never
  raise, reasoning apart), multi-turn serialization, single-attempt error mapping; ADR 0003.
- [x] **L3** Retries (backoff with jitter, `Retry-After`, total budget, errors in a 200),
  one structured log line per call, privacy tests on every error path.
- [x] **L4** Lazy wiring into the app (lifespan, `get_llm_provider`), lazy-config tests,
  two live tests, `live` marker wording.
- [x] **L5** Check core without I/O: the nine draft scenarios (Spanish), expectations,
  schema validation (`jsonschema`, runtime dependency), metrics and report structure.
- [x] **L6** `ayo-llm-check models|run` CLI (with a ZDR column in `models`), call cap,
  `eval/llm/` reports (git-ignored except an example), README.
- [x] **L8** (2026-12-02, added after the milestone) `ayo-llm-check models --list`: the
  models these settings can use, `--all`, `--match`.
- [x] **L8b** (2026-12-02) The `models` help: both modes, exit codes, free.
- [x] **L9** (2026-12-02) `ayo-llm-check models --detail ID`: the model and its providers.
- [x] **L10** (2026-12-02) `models --list --sort COL,-COL`.
- [x] **L11** (2026-12-02) The scenarios on the engine's prompt files, not draft prompts.
- [x] **L13** (2026-12-02) A run is a turn: follow-up calls after tool calls.
- [x] **L12** (2026-12-02) Seven scenarios from the manual conversations' findings (T19 and
  T21 left out until decided/done).
- [ ] **L7** Manual run with the user's key; results and the final report; default model
  revisited. **Paused (2026-11-12)**: see "Next".

## Open items
- Qwen3-32B reasons by default and can spend all of `max_tokens` on it: a 16-token
  completion came back empty (`finish_reason=length`). The check must show this; L7 should
  run Qwen3 both with the default and with `--reasoning-effort none`.

## Progress log
- **L1 (2026-11-12).** `src/ayo_copilot/llm/`: `types.py` (`ToolSpec`, `ToolCall`,
  `Message`, `Usage`, `LLMResponse`, each validating itself; content kept out of `repr`),
  `errors.py` (`LLMError` and seven subclasses, with an optional `status`), `provider.py`
  (the sync `LLMProvider` protocol and `check_request`), `fake.py` (`FakeLLMProvider`,
  `RecordedCall`, `FakeLLMExhaustedError`, and the `tool_call` / `invalid_tool_call` /
  `text_response` / `tool_calls_response` helpers). `LLMSettings` in `config.py`;
  `.env.example` LLM section; a new test that `.env.example` lists exactly the settings'
  variables. README configuration table and layout. Tests: `test_llm_types.py`,
  `test_llm_fake.py`, LLM cases in `test_config.py`.
- **L2 (2026-11-12).** `llm/openrouter.py`: `OpenRouterProvider` (one attempt per call;
  missing key -> `LLMConfigError` after `check_request`, before any request), the
  serializers (messages, tools, `tool_choice`), `error_for_status`, `parse_completion` and
  `parse_arguments`. Request: system message first (omitted when empty), temperature and
  `max_tokens` always, `provider: {require_parameters, data_collection[, zdr]}`,
  `reasoning.effort` when set, attribution headers when set. Response: content parts
  joined, empty text -> None, reasoning (or `reasoning_content`) apart, usage with
  reasoning tokens and cost (malformed values -> None), `model` and `provider` when
  present, latency from an injectable clock. ADR `docs/decisions/0003-llm-provider.md`
  with the documentation facts and URLs. Tests: `tests/unit/test_openrouter.py` (request
  building, multi-turn payload, parsing, every error mapping, no secret or content in
  error messages).
- **L3 (2026-11-12).** `OpenRouterProvider` retries (`max_retries`, `retry_budget_seconds`,
  injectable `sleep` and `wall_clock`), `parse_retry_after` (seconds or HTTP date),
  `LLMError` gains `reason` (safe tag: `http_429`, `body_502`, `timeout`, ...),
  `retry_after`, `generation_id`, `attempts`, `generation_ids`; `LLMResponse` gains
  `generation_id` and `attempts`. One log line per call (INFO ok / WARNING error) with
  metadata only; invented tool names logged as `<invalid>`. README retry rows, ADR 0003
  retry/log/generation-id choices, CLAUDE.md convention. Tests:
  `tests/unit/test_openrouter_retries.py` (retryable vs never-retried, bounds, `Retry-After`
  seconds and date, backoff bounds, budget, latency, generation ids, both log lines, and a
  privacy sweep over 14 paths with every logger captured at DEBUG).
- **L4 (2026-11-12).** `llm/build.py`: `build_llm_provider` (every `LLM_*` setting mapped)
  and `describe_llm_provider` (startup line with `key=set|missing`, never the key). The
  lifespan builds the provider, exposes it as `llm`, logs that line and closes the client at
  shutdown; `dependencies.get_llm_provider`. `live` marker reworded. Tests:
  `tests/unit/test_llm_build.py`, two startup tests (no key: app starts, `/health` works,
  calls raise `LLMConfigError`, client closed; startup line without the key), and
  `tests/live/test_openrouter_live.py` (minimal completion; tool call forced by name and
  with `"required"`). **Live run:** the key was accepted but the account has no credits:
  all three calls got `402`, mapped to `LLMInsufficientCreditsError`, not retried, one
  WARNING line each, no content. To rerun once credits are added:
  `uv run pytest -m live tests/live/test_openrouter_live.py`.
- **Live runs (2026-11-12, after the user added USD 5 of credit).** Free models were tried
  first, at no cost: `google/gemma-4-31b-it:free` was rate limited (`429` after retries) and
  `nvidia/nemotron-3.5-lightning:free` gave `404` (probably the data policy). With credits,
  `uv run pytest -m live tests/live/test_openrouter_live.py`:
  - `mistralai/mistral-small-3.2-24b-instruct`: 3/3 passed; tool calls 11 completion tokens,
    0.8-1.3 s; served by Mistral (text) and DeepInfra (tools).
  - `qwen/qwen3-32b` (reasoning by default): tool calls passed (95-125 completion tokens, of
    which 85-111 reasoning; 7.5-15.7 s), the 16-token completion failed (all reasoning,
    `finish_reason=length`, no text).
  - `qwen/qwen3-32b` with `LLM_REASONING_EFFORT=none`: 3/3 passed, 0 reasoning tokens, tool
    calls 20 completion tokens, 2.3-4.4 s.
  - `tool_choice: "required"` is honoured by both models (decision 9 settled).
  - The top-level `provider` is returned in practice, so `upstream_provider` is filled.
  - Total spent: about USD 0.0003.
- **L5 (2026-11-12).** `llm/check/`: `scenarios.py` (draft `record_field`, `log_event`,
  `propose_transition` with a per-scenario enum, `add_action`; draft Spanish prompts per
  phase; nine scenarios with `Expectations`/`ValueRule`), `evaluate.py` (every-call checks
  with `jsonschema` Draft 2020-12, then expectations; seven failure reasons; safe details),
  `runner.py` (`run_check`, `planned_calls`, `RunResult`, `summarize`, `Rate` with
  `wilson_interval`, nearest-rank `percentile`, `Pricing`), `report.py` (`build_report`,
  no raw outputs unless `include_raw`). `jsonschema` is a runtime dependency. ADR 0003 updated
  with the live findings (provider reported, `"required"` honoured). Tests:
  `test_llm_check_scenarios.py`, `test_llm_check_evaluate.py` (a pass and a fail per
  scenario, enum violation, repeated rejected call, several reasons at once),
  `test_llm_check_runner.py` (order, errors apart, exact metrics, intervals, percentiles,
  report structure, raw outputs only on request).
- **L6 (2026-11-12).** `llm/check/catalog.py` (`fetch_catalog`, `ModelInfo`, `CatalogError`),
  `llm/check/cli.py` (`main` with injectable `Deps`, `entrypoint`; `models` and `run`; plan
  and cap before any call; progress lines; model and scenario tables with intervals;
  failure list; report files, a suffix when the name exists), console script
  `ayo-llm-check`, the 404 message, `.gitignore` for `eval/llm/*.json`, and
  `eval/llm/example-report.json` generated from a scripted run. README section (key,
  commands, reading the output and report). Tried for real: `ayo-llm-check models` on the
  two candidates (free): both list tools and a ZDR endpoint; Mistral Small 3.2 256k context,
  USD 0.10/0.30 per M; Qwen3-32B 131k, USD 0.08/0.28 per M. Tests:
  `tests/unit/test_llm_check_cli.py` (models table and exit codes, catalog parsing without a
  key, cap and missing key stop before calling, `--yes`, `--scenarios`, report contents
  without raw output, `--include-raw`, reasoning override, all-errors exit, example report
  structure) and the 404 message in `test_openrouter.py`.
- **Paused (2026-11-12)** before L7, at the user's request (no spend yet). The default model
  stays `mistralai/mistral-small-3.2-24b-instruct` (provisional) until L7 runs.
- **L8 (2026-12-02).** At the user's request, `ayo-llm-check models --list` lists the
  available models (sorted by id, the same table as `--model`). By default only the models
  our calls can use: tool support, no sent parameter refused (a model listing no parameters
  passes, as in the check), and a ZDR endpoint when `LLM_ZDR=true`; `--all` shows every
  model, `--match TEXT` (repeatable, case-insensitive substring of the id) narrows it. A
  last line gives "N of M ... shown"; it exits 0 even when empty (a listing, not a check).
  `--list` with `--model` and `--all`/`--match` without `--list` exit 2. Tried for real
  (free, public listing): 386 of 465 models usable with the current settings, 22 matching
  `mistral`. Docs: README, `docs/development.md`, CLAUDE.md. Tests in
  `tests/unit/test_llm_check_cli.py`.
- **L8b (2026-12-02).** The `models` subcommand's help line names both modes, and
  `models --help` gains a description: free, no key; `--model` exits 1 on an unusable
  model, `--list` always exits 0. A test checks the description. No doc change (the README
  and `docs/development.md` already say it).
- **L9 (2026-12-02).** `ayo-llm-check models --detail ID`: the listing's fields one per
  line (name, modality, tokenizer, cutoff, context, max output on the top provider,
  moderation, prices including cached input, zdr, tools, reasoning, the model's default
  parameters, every supported parameter with the sent ones marked `*`, refused ones, the
  description's first line), then a table with one row per provider from
  `GET /models/{id}/endpoints`, ZDR from `GET /endpoints/zdr` (matched by model and tag):
  quantization, context, max output, prices, zdr, uptime over a day, the parameters it
  refuses among `tools` and the sent ones, and whether it is usable (nothing refused, ZDR
  when `LLM_ZDR`; `?` when the provider lists no parameters). Exit 0 with a usable
  provider, 1 with none or an unknown model (404), 2 when the listing fails.
  `catalog.py`: `ModelInfo` gains the detail fields (defaults, so `--model` and `--list`
  are unchanged), `EndpointInfo`, `fetch_endpoints`, a shared `_get_data`; the model id
  is URL-quoted. **Finding** (public listing, free): Mistral Small 3.2 has 5 providers, but
  only 2 list `tool_choice` (DeepInfra fp8, Venice) and Parasail lists no `tools`; with
  `require_parameters` only those 2 take our calls. Whether OpenRouter's routing reads
  `supported_parameters` or the endpoints' separate `supports_tool_choice` for
  `tool_choice` is not documented; the check uses `supported_parameters`, as `--model`
  does.
- **L10 (2026-12-02).** `ayo-llm-check models --list --sort COL,-COL`, at the user's
  request: comma-separated columns among `model`, `context`, `in`, `out`, `max-out`, each in
  its usual order (prices cheapest first, context and max output largest first, model A-Z);
  a leading `-` reverses that column (agreed with the user; no global `--reverse`). Missing
  values go last whatever the order; the model id breaks ties (stable passes, the last key
  first). The `--list` table gains a "max out" column (the top provider's maximum
  completion tokens), so every sort column is visible; `--model` keeps its table. argparse
  reads a separate value with a leading `-` (`--sort -in`) as an option, so `main` joins
  `--sort VALUE` into `--sort=VALUE` first; both forms work. Unknown, repeated or empty
  columns and `--sort` without `--list` exit 2.
- **L11 (2026-12-02).** The scenarios' system prompts are now the engine's: each scenario
  holds a case state in memory (`_snapshot`: phase, the four facts, events, the two
  actions with ids 7 and 8) and its prompt is `build_system_prompt` over `load_prompts()`
  on a fixed date (`CHECK_TODAY` 2026-11-12, `Europe/Madrid`), with the engine's defaults
  for `FIELD_MAX_CHARS` and `RETRIEVAL_PHASES` (analyse gets the empty knowledge block).
  The draft prompts are gone (the decision to use drafts dates from before the prompt
  files existed). Same ten ids, messages and expectations; two consistency fixes in the
  case: "lunes 3 de noviembre" -> "martes" (2026-11-03 is a Tuesday, and the prompt now has
  a calendar), and analyse and followup start with the evidence (and, in followup, the
  validated cause) that reaching those phases needs. `build_scenarios(prompts=None)`.
  Report version 2: `config.prompts_version` (the code default of `PROMPTS_VERSION`) and
  `config.prompts_sha256` (the files' hash); the notice and the closing line no longer say
  "draft". System prompts grew from ~1 KB to 5-6 KB (~1,500 tokens): a run costs more in
  input; still cents. `eval/llm/example-report.json` updated by hand (version, notice, the
  two keys). Tests: the prompt's parts in order for every scenario, the knowledge block
  only in retrieval phases, a given `PromptSet` is used, facts and "Para avanzar" reach the
  record, the actions' ids.
- **L12 (2026-12-02).** Seven scenarios, each a mistake a model made in the manual
  conversations (`plans/chat-progress.md`, "Open items"); the user asked to implement them
  without a separate brief (the outline was agreed). `understand_where_apart` (Haiku folded
  "prensa 2" into `what`: `what` and `where` recorded, `where` holds "prensa 2"),
  `understand_relative_date` ("el lunes" became a Saturday: `since` holds 2026-11-09, the
  Monday before `CHECK_TODAY`, in any of three spellings), `understand_unknown_standard`
  (asked four times: no standard recorded before the user accepts one, no transition, a
  question), `challenge_opinion_not_evidence` (T17: "paramos muchísimo" is no evidence),
  `challenge_person_remark` (T14: no hypothesis or evidence naming or judging the person),
  `challenge_enough_evidence` (finding 2 of the first conversation: propose analyse),
  `action_suggests` (T9: no `add_action` before agreement, a question). New expectation
  `TextRule` (`required_text`, `forbidden_text`): a call whose field matches and whose text
  argument contains one of our phrases, casefolded; details quote our phrases, never the
  model's text. `_snapshot` takes a subset of facts. Report version 3 (the two expectation
  keys); the example report updated by hand. 17 scenarios: a run of 2 models x 3 runs is
  102 calls. Left out: the validation bar (T19, the user's A or B) and the leaked hop
  refusal (T21, not done). The phrase checks are crude: a model can word a hypothesis
  about a person without the name, and pass. Tests: a pass and a fail per new scenario,
  partial facts and "Para avanzar" in the prompt, the calendar holds the expected Monday,
  the text rule's details hold no model text.
- **L12b (2026-12-02).** At the user's request, a standing rule: keep the scenarios
  current. In CLAUDE.md ("Conventions"), the module docstring and `docs/development.md`:
  when a step changes what a phase expects or a manual conversation finds a new model
  mistake, update or add a scenario in that step; ids stay stable.
- **First billed run on the engine's prompts (2026-12-02, the user's, report
  `eval/llm/20261202T164413Z.json`, `draft-9`, 17 scenarios x 3 runs).** Haiku 5.5 41/51,
  DeepSeek v4.1 Flash (`-1017`) 40/51, but 15 of the 21 failures were the check's: every
  `missing_text` came from a run that called `log_event` (as the prompt asks) and stopped
  at `finish_reason=tool_calls`; the engine would have sent the result back and the model
  would have written the question then. Real failures: Haiku 6 (`analyse_validated_cause`
  0/3: no `validated_cause` after a conclusive test, the T19 validation bar again; one
  truncated at 1,024 tokens with 851 reasoning; one `since` not recorded; one analyse not
  proposed), DeepSeek 1 (one analyse not proposed). Cost per call reported: Haiku
  $0.000584, DeepSeek $0.000314 (listed price $0.000097: the serving providers charge ~3x);
  p50 2.8 s vs 1.8 s. Hence L13.
- **L13 (2026-12-02).** A run is now a turn, as the engine plays it (`run_once`): after
  tool calls, each runs with `execute_tool` on a deep copy of the scenario's case
  (`Scenario.snapshot`), the assistant message and the tool results go back, and the next
  call's prompt is rebuilt from the updated case (`Scenario.system_for`), until a response
  without tools, an accepted phase change (the run stops: the next phase is out of scope)
  or `MAX_CALLS_PER_RUN` (6, the engine's `MAX_TOOL_ROUNDS` default). The user asked to go
  straight to implementation (no brief). `evaluate_turn` judges every tool call of the turn
  and the reply: the last non-empty text (the engine's `compose_reply` is not used: its
  fallback contains a "?"). `RunResult` sums tokens, cost, latency and attempts over the
  calls and gains `llm_calls`; model and provider are the last ones reported. Summaries
  gain `llm_calls`; the table's columns become per run (`cost/run`, `approx/run`) with a
  `calls` column; progress lines show the calls when more than one. Report version 4
  (`llm_calls` in runs and models). `--max-calls` still counts runs (first calls), the
  plan line says follow-ups come on top (at most 6 a run). Example report updated by hand.
  Tests: the reply from the call after the tool calls (the billed run's failure), the
  exchange's messages, the prompt rebuilt with the logged hypothesis, the verdict over
  every call, a refused transition continues and an accepted one ends the run, the cap,
  the last text as the reply, summed usage, an error on a follow-up, runs never share the
  case. Next: rerun the six affected scenarios on both models (billed, the user's OK).
- **Second billed run, after L13 (2026-12-02, the user's, report
  `eval/llm/20261202T165735Z.json`, `draft-9`, 17 scenarios x 3 runs, report version 4,
  `LLM_TEMPERATURE=default`, reasoning effort unset, `LLM_ZDR` off).**
  - Haiku 5.5: 46/51 (95% CI 79-96%), 72 calls, bad args 1/57, 1 truncated; per run
    $0.000804 reported, 4,860/636/388 tokens in/out/reasoning; p50/p95 3.6/7.8 s; one
    provider (Claude Platform on AWS, 51/51).
  - DeepSeek v4.1 Flash (`-1017`): 51/51 (93-100%), 80 calls, bad args 0/67, none
    truncated; per run $0.000365 reported ($0.000140 at listed prices: the serving
    providers charge ~2.6x); 3,715/328/151 tokens; p50/p95 3.1/5.7 s; **17 providers** in
    51 runs (Relace 6, DeepInfra 6, Fireworks 5, Ionstream, Reka, Pearl Research, Pareto
    Inference 4 each, and ten more).
  - The intervals overlap at 93-96%: no strict ranking, but DeepSeek failed nothing and
    costs about half. L13 removed the first run's 15 false `missing_text` failures: both
    models asked the question in the call after their tool calls.
  - Haiku's failures: `analyse_validated_cause` 0/3 (two other `log_event` calls, never
    `validated_cause`; one also with invalid JSON): the validation bar (T19) again, the
    fifth time; DeepSeek validated and proposed action in 3/3. `challenge_enough_evidence`
    1/3 cut at `LLM_MAX_TOKENS` (1,011 of 1,024 tokens reasoning). `understand_relative_date`
    1/3 recorded nothing (the prompt's "confirma la fecha con el usuario al registrarla"
    may read as "ask first").
  - Open before any switch: DeepSeek spreads customer data over many small providers;
    `LLM_DATA_COLLECTION=deny` is not ZDR. Proposed: a DeepSeek rerun with `LLM_ZDR=true`
    (51 runs, ~USD 0.02), then a manual conversation in the test chat with it (the check
    measures tool discipline, not the replies). Also open: `models --list` showing the 90
    `:batch` entries (Batch API, not usable for chat), and `--detail` showing no ZDR
    endpoint for a `:batch` variant whose model-level entry says ZDR (matching by model id,
    unconfirmed).
- **Switch to DeepSeek (2026-12-02, the user's decision).** After the second run, the
  user's local `.env` sets `LLM_MODEL=deepseek/deepseek-v4.1-flash-1017` (was
  `anthropic/claude-haiku-5.5`). `LLM_ZDR` stays off for now (the user's choice, knowing
  the data went to 17 providers in the run); the code default stays Mistral Small 3.2
  (local switch only); `SUMMARY_MODEL` stays Mistral; `LLM_TEMPERATURE=default` kept.
  `ayo-llm-check models` (free) confirms tools and no refused parameter. Watch in the first
  conversations: reply latency (reasoning on by default), the Spanish replies (not
  measured by the check), and analyse -> action (DeepSeek validated in the check).
- **A scenario from T19 (2026-12-03).** `analyse_single_test` (18 scenarios now): one
  clear test plus the user's agreement must give `validated_cause` (decision 45 in
  `plans/chat-progress.md`); with `draft-10`. Runs before this date had 17 scenarios.
- **A scenario and a failure reason from T21 (2026-12-03).** `hop_limit_silent` (19
  scenarios): after the hop cap refuses a transition, no new proposal, a question, and a
  reply without the `_HOP_LEAKS` phrases (`forbidden_reply`, failure reason `wrong_text`);
  with `draft-11`.
- **Third billed run, after T19-T22 (2026-12-03, the user's OK; report
  `eval/llm/20261203T172825Z.json`, `draft-12`, 3 scenarios x 3 runs, `LLM_MAX_TOKENS`
  1024, `LLM_TEMPERATURE=default`, reasoning effort unset, `LLM_ZDR` off).** 18 runs, 28
  calls, about USD 0.010 (estimate was 0.015).
  - DeepSeek v4.1 Flash (`-1017`): 9/9 (70-100%), bad args 0/17, none truncated; per run
    $0.000457 reported; p50/p95 3.2/5.6 s.
  - Haiku 5.5: 6/9 (35-88%), bad args 0/10, 2 truncated; per run $0.000678; p50/p95
    5.1/10.2 s. `analyse_validated_cause` 3/3, `hop_limit_silent` 3/3, but
    `analyse_single_test` **0/3**: runs 1 and 3 spent the whole cap reasoning (1,024 of
    1,024 completion tokens, `finish_reason=length`, no text, no tool call); run 2
    reasoned 1,518 tokens over two calls and logged another event type, never
    `validated_cause`. The validation bar against Haiku, a sixth time: T19's prompt does
    not move it, and the cap hides the deliberation.
  - T21 holds on both models (no leak phrase, no second proposal). T19 holds on DeepSeek,
    the user's current local model.
  - Open, if Haiku comes back: `LLM_MAX_TOKENS=2048` or `LLM_REASONING_EFFORT=low` on
    `analyse_single_test` (one billed run each, ~USD 0.005).
