# Development

Tests, the API contract and the tool-calling check. Working conventions are in
[CLAUDE.md](../CLAUDE.md).

## Tests

```sh
uv run pytest                        # everything except `live`; integration tests need Docker
uv run pytest -m "not integration and not live"   # no Docker, no database (keep "not live": -m replaces the default)
uv run pytest -m live                # real, billed calls: Voyage (VOYAGE_API_KEY) and OpenRouter
                                     # (OPENROUTER_API_KEY, LLM_MODEL): see "Live tests"
uv run ruff check . && uv run ruff format --check .
```

Integration tests start their own Postgres container (testcontainers), separate from the
dev database, and are skipped with a clear message when Docker is not available. To use
an existing server instead, set `TEST_DATABASE_URL` (a pgvector-enabled Postgres; each
test run creates and drops its own databases). Neon URLs are refused. Tests never read
`.env`, except the `live` ones, which take the API keys (and `LLM_MODEL`) from it. Why
this setup: [ADR 0001](decisions/0001-test-database.md).

### Live tests

`-m live` runs every live test; pick one file to spend less. Each skips without its keys.

| File | What it calls | Cost |
|---|---|---|
| `tests/live/test_voyage_live.py` | Voyage: a few tiny embeddings | negligible |
| `tests/live/test_openrouter_live.py` | OpenRouter: 3 tiny requests | well under USD 0.001 |
| `tests/live/test_conversation_live.py` | A real conversation: 8 fixed messages over HTTP, `LLM_MODEL`, Voyage, a test container database (needs Docker) | 8 to 48 model calls (usually 16 to 20) and a few embeddings |

The conversation test asserts structure only: every message answered, a legal phase at
every step, one trace per turn, only real tool names. A refused tool call is not a
failure (the engine handles it); how well the model follows the phases is for a person to
read in its transcript, written to `eval/conversations/` even when the test fails (the
path is printed with `-s`).

## Converting documents

```sh
uv sync --group convert                     # docling (torch, layout models): not in plain `uv sync`
uv run docling-import-files [PATH] --tenant T [--out DIR] [-r] [--reconvert] [--dry-run] [-v]
                                            [--office-converter PATH]   # .ppt/.doc/.xls: x2t or soffice
                                            [--delay SECONDS]   # between embedded uploads (rate limits)
                                            [--timeout SECONDS] # wait for each upload's answer (600)
                                            [--threads N]       # docling's threads (cores - 4)
uv run docling-import-files PATH --no-upload  # convert only
uv run docling-import-files [PATH] --tenant T --cards DIR [--card-map FILE]   # fichas -> cards (free)
```

Details in [knowledge-base.md](knowledge-base.md#converting-and-uploading-documents-with-docling).
Its tests use a fake converter (docling is never imported), fake office converters (no
`x2t` or `soffice` is run; the lookup is injected, so what is installed does not matter)
and an `httpx2.MockTransport` for the API (no request leaves the process). A real run uploads through the API, and the
server embeds each new or changed document: billed Voyage calls.

## Conversation transcripts

```sh
uv run ayo-transcript <session_id>             # -> eval/conversations/<UTC time>-<id prefix>.md
uv run ayo-transcript <session_id> --out DIR
```

A readable Markdown file of one copilot session, built from the database (the session in
`DATABASE_URL`, with the same remote guard as the app; it only reads): a header with the
models, prompts version, phase path and totals; per turn the user message, the reply, the
phases, each tool call with its outcome, the annotations recorded, calls, tokens, cost,
duration, retrieval and caps; the final facts, annotations and actions. It holds the
conversation's content, so it is only written to the git-ignored `eval/conversations/`
(never logged or printed: the command prints the file's path). An existing file is never
overwritten.

## Manual evaluation scripts

Conversations to hold by hand with the copilot in the test chat, turn by turn with what to
check, live in [`eval/scripts/`](../eval/scripts/README.md) (tracked; invented cases, no
document names; in Spanish), with a demo walkthrough, [`demo.md`](../eval/scripts/demo.md).
Every turn makes real, billed model calls: ask first. Save the session
with `ayo-transcript` afterwards and log the findings in the active progress file.

## Search comparison

```sh
uv run python -u scripts/compare_search.py eval/retrieval/queries.json --host HOST   # BILLED
#   --rerank-only (no full-text/hybrid variants)  --wide (the best rerank on 50 and hybrid)
#   --no-rerank (no rerank call: R4b-1a's run)
```

An experiment, not a feature (R4b-1a in `plans/retrieval-progress.md`): ranks labelled
queries over one tenant's chunks by vector search, Postgres full-text search (`spanish` or
`simple`, with or without the document title; the `tsvector` built in the query, no
column) and both fused by reciprocal rank fusion, each through the copilot's chunk
selection. The queries file names the tenant and, per query, the source keys of the
documents it should find (the format is in the script's docstring); a query is a hit when
a kept chunk comes from one of them. It only reads, but embeds each query with Voyage
(billed, a few dozen tokens each; on the free tier it pauses when Voyage refuses).
Unless `--no-rerank`, it also reranks the vector pool with Voyage's `POST /rerank` (R6a:
`rerank-2.5` with and without an instruction, `rerank-3`; billed, a few thousand tokens a
call, paced by `EMBEDDING_REQUESTS_PER_MINUTE` / `EMBEDDING_TOKENS_PER_MINUTE`); `--wide`
reranks a 50-chunk vector pool and the best hybrid's pool with the best of them. A pool
is sent in requests of at most ~4k estimated tokens (the free tier refuses bigger ones);
if a request still fails, the report covers what was done and the run exits with 1.
`-u` keeps the progress lines unbuffered when the output goes to a file.
The queries file and the report (titles, headings, scores, the reranks' latency and
tokens; never chunk text) live in the git-ignored `eval/retrieval/`; the terminal gets the
counts. Remote hosts need `--host`. A queries file with `sections` (from the labelling
below) counts an expected chunk only when it comes from a grade-2 section.

## Labelling the queries with a model

```sh
uv run python scripts/label_queries.py label eval/retrieval/queries.json --model ID --host HOST --dry-run
uv run python scripts/label_queries.py label eval/retrieval/queries.json --model ID --host HOST   # BILLED
uv run python scripts/label_queries.py merge eval/retrieval/queries.json A.json B.json [--review FILE]
```

The relabelling of `compare_search.py`'s queries (RL in `plans/retrieval-progress.md`).
`label` cuts each document of the tenant into sections (consecutive chunks under one
heading) and asks one model, one call per document, to grade each section per query (2
answers it, 1 partial), blind: no search result, report or old label is shown. One run
per model; `--dry-run` only counts and estimates the cost from OpenRouter's listing;
`--max-cost` (default 1 USD) stops a run. `merge` takes two models' runs: sections both
graded are kept at the lower grade, the rest go to a review sheet (`review-*.md` to read,
`review-*.json` to fill with decisions and pass back with `--review`). It writes a new
`queries-*.json`, never over the old file. Everything stays in the git-ignored
`eval/retrieval/` (the reasons quote the documents); the terminal gets counts, `doc_id`s
and costs.

## Demo cases

```sh
uv run python scripts/seed_demo_cases.py               # local database (DATABASE_URL)
uv run python scripts/seed_demo_cases.py --host HOST   # a remote one: the Neon dev branch only
uv run python scripts/seed_demo_cases.py --embedder voyage  # searchable documents (BILLED)
uv run python scripts/seed_demo_cases.py --reset       # says what it would delete
uv run python scripts/seed_demo_cases.py --reset --yes # deletes it
```

Five Spanish cases for trying the test chat and its inspector without a model call or any
cost: an Analyse case with hypotheses, a discarded one, evidence, refused and accepted
transitions, a retrieval failure and retrieved chunks (one from a deleted document); an
Action case with a done, a pending and an overdue action and a stale AI summary; a closed
case with a current summary; a case from another channel (read-only, a capped turn); an
untitled first turn. They are written through the engine's own path (`resolve_case`,
`commit_turn`), with made-up metrics, then their times are moved back over a few days.

Everything lives in the `demo-acme`, `demo-norte` and `demo-sur` tenants: the cases
(`created_by = demo-seed`) and two fixture documents in `demo-acme`, embedded with the
fake embedder and labelled `fake/document/1024`. Their vectors mean nothing, so a search
under Voyage skips them (`skipped.embedder_mismatch`) and the documents list shows them as
`outdated` (`embedder_changed`); reprocessing one re-embeds it with Voyage (billed).
`--embedder voyage` embeds them with Voyage instead, so search finds them: three billed
calls (the two documents and the one deleted afterwards, about 13 chunks and a few
thousand tokens, well under a tenth of a cent); it needs `VOYAGE_API_KEY`. It
refuses to run twice (reset first). `--reset` deletes the demo cases and every document in
those tenants, nothing else. A host other than localhost is refused unless passed exactly as
`--host` (and the app's `ALLOW_REMOTE_DATABASE` guard still applies); only the host is
printed. Sending a message on a demo case is a real, billed model call.

## API contract

`docs/openapi.json` is the OpenAPI spec, generated from the code and committed, so API
changes show up in review. After changing the API, regenerate it (a test fails until you
do):

```sh
uv run python scripts/export_openapi.py          # --check only verifies
```

The admin UI's API types are generated from `docs/openapi.json`, so an API change also
runs `pnpm gen:api` in `ui/` ([ui/README.md](../ui/README.md)).

## Checking models' tool calling (`ayo-llm-check`)

The copilot moves a case between phases only through tool calls that our code
validates, so a model must call tools reliably: valid JSON, allowed enum values, no
invented tools, no tool call when it should ask instead. `ayo-llm-check` measures that for
candidate models through OpenRouter. Its 29 scenarios
(`src/ayo_copilot/llm/check/scenarios.py`, in Spanish) offer **the engine's real tools**:
in each scenario's phase, exactly the tools, schemas and enums the copilot offers there,
and a rejected transition comes back with the engine's result. Their system prompts are
**the engine's own**, built from its prompt files (`conversation/prompts/`, at whatever
`PROMPTS_VERSION` they are) for a case state held in memory, on a fixed date
(2026-11-12) so the calendar is the same every run; analyse gets the empty knowledge
block and, as the engine's default `RETRIEVAL_CATALOG=true`, an invented catalog. Each run is one turn, as the engine plays it: when the model calls tools, they run
on a copy of the case (the engine's own handlers), the results go back and the model is
called again with the prompt rebuilt, until it answers without tools (at most 6 calls,
the engine's `MAX_TOOL_ROUNDS` default). The verdict covers every tool call of the turn
and the reply (the last text). A run stops at an accepted phase change: nothing of the
next phase, nothing across turns, nothing retrieval finds. Three scenarios offer
`search_knowledge` (`RETRIEVAL_MODE=model`), two of them a pair with the same turn:
`analyse_method_search` without the catalog and `analyse_method_search_catalog` with an
invented one (`RETRIEVAL_CATALOG`). The user names an AYO template by an acronym (FVC);
the search's query must name what it is (validating a cause) and hold no case data. A
search is answered as one that found nothing (the engine's checks and its cap of 2 per
turn apply); the difference in the pair's pass rates is what the catalog changes. Run
them alone with `--scenarios analyse_method_search,analyse_method_search_catalog`. A
third, `analyse_search_within_document` (R7), asks for an 8D format with the catalog
shown: the search must narrow `documents` to the catalog's 8D document. A fourth,
`analyse_names_requested_material` (T27), starts after that search found an invented 8D
passage: the reply must give the document's title (the user asked for a format), never
its id or file. The
cases are invented. The
numbers compare tool-calling discipline, not the quality of the copilot; a prompt change
changes them, so compare runs on the same `prompts_sha256`. **Keep the scenarios
current**: when a phase's rules change or a manual conversation finds a new model mistake,
update the scenario it touches or add one (the last seven came from such conversations);
keep the ids stable.

**Key.** Create one at <https://openrouter.ai/settings/keys>, add credit (a run costs cents;
free `:free` models are rate limited and usually excluded by `LLM_DATA_COLLECTION=deny`),
and set `OPENROUTER_API_KEY` in `.env`. Check your account's privacy settings for
OpenRouter's own logging of prompts.

```sh
# Free, no key needed: tool support, context, USD per million tokens, ZDR, reasoning, and
# which parameters we would send the model refuses (with `require_parameters` that leaves
# no endpoint: every call fails with 404; set LLM_TEMPERATURE=default for temperature).
# Exits 1 if a model is not listed, declares no tool support or refuses a parameter.
uv run ayo-llm-check models --model mistralai/mistral-small-3.2-24b-instruct --model qwen/qwen3-32b

# Free too: the models these settings can use, sorted by id (tool support, no refused
# parameter, a ZDR endpoint when LLM_ZDR=true), then "N of M ... shown". --all lists every
# model; --match TEXT (repeatable, any case) keeps ids containing it. Always exits 0.
uv run ayo-llm-check models --list --match mistral --match qwen
# --sort: comma-separated columns among model, context, in, out, max-out, each in its usual
# order (prices cheapest first, context and max-out largest first, model A-Z); a leading -
# reverses one. Missing values go last; the model id breaks ties.
uv run ayo-llm-check models --list --match mistral --sort in,-context

# Free too: one model in detail (modality, tokenizer, cutoff, max output, cache prices, the
# model's default parameters, every supported parameter with ours marked *, the first line
# of its description), then one row per provider: quantization, context, prices, ZDR,
# uptime over a day, the parameters it refuses (tools included) and whether it can take
# our calls. With require_parameters OpenRouter only routes to those: a model can look
# usable while only some of its providers are (some do not list tool_choice). Exits 1 when
# none is usable or the model is unknown.
uv run ayo-llm-check models --detail mistralai/mistral-small-3.2-24b-instruct

# Real, billed calls: models x 29 scenarios x runs (174 runs here), each run a turn: one
# call, plus a follow-up after each round of tool calls (often about twice the runs in
# all). Stops before calling if the runs are above --max-calls (default 200) unless --yes.
# Cents for this example.
uv run ayo-llm-check run --models mistralai/mistral-small-3.2-24b-instruct,qwen/qwen3-32b --runs 3

# Options: --scenarios greeting,enum_skip_ahead   --reasoning-effort none|low|...|default
#          --out eval/llm/   --include-raw (also store model text and tool arguments)
```

Other settings come from `LLM_*` as usual (temperature, `max_tokens`, data policy, ZDR);
`--reasoning-effort` overrides `LLM_REASONING_EFFORT` for one run, to compare a reasoning
model with and without it.

**Reading the output.** One progress line per run (`PASS`, `FAIL` with reasons, or `ERROR`
with the exception; the number of calls when there was more than one), then a table per model and a scenario x model table of passes:

- **pass (95% CI)**: runs that met every expectation, out of the runs without a provider
  error, with a 95% Wilson interval. Samples are small: if two models' intervals overlap,
  the check cannot rank them; rerun with more `--runs` if it matters.
- **bad args**: tool calls with invalid JSON or arguments that break the tool's schema
  (enums included), out of all tool calls.
- **calls**: model calls in all, follow-ups included.
- **errors**: runs whose call failed at the provider (rate limits, outages, `402`), counted
  apart, not as model failures. **truncated**: answers cut at `LLM_MAX_TOKENS`
  (`finish_reason=length`), typically a reasoning model that spent the budget thinking.
- **p50/p95 ms**, **tokens in/out/reasoning**, **cost/run** (what OpenRouter reported)
  and **approx/run** (tokens x listed prices: approximate, the serving endpoint may price
  differently): per run, a run's calls summed.
- Failure reasons: `invalid_json`, `schema_violation`, `unexpected_tool` (not offered),
  `wrong_tool` (forbidden here, or any tool when none was expected), `missing_tool`,
  `wrong_arguments` (valid, but not what the scenario expects; some scenarios also look
  for, or forbid, a few phrases in a recorded text, such as the date in `since` or a
  person's name in a hypothesis: a crude substring check), `missing_text` (no
  question in the text: a crude "?" check), `wrong_text` (the reply holds a phrase the
  scenario forbids, such as telling the user about the hop cap: a crude substring check).

Each run writes `eval/llm/<UTC timestamp>.json` (git-ignored): the config (models, runs,
scenarios, settings, prompts version and hash, prices used, times), the scenarios and their expectations, the
summaries, and every run (verdict, failure reasons, tool names, finish reason, latency,
tokens, cost, upstream provider, OpenRouter generation id). It holds no model text or
tool arguments unless `--include-raw`. `eval/llm/example-report.json` shows the format
(from a scripted run, not real models). No pass threshold is enforced anywhere: there is
no validated number yet.
