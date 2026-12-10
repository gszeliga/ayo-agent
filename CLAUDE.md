# CLAUDE.md

AYO Plant Copilot: an AI agent that guides industrial plant teams through structured
problem solving. This repo holds the FastAPI service and the knowledge ingestion
pipeline (RAG): Markdown upload -> chunks -> Voyage embeddings -> Postgres + pgvector.

**Keep this file up to date.** When a step changes commands, layout, conventions or
working rules, update this file in that step's commit.

## Where things stand

- **Active (2026-12-01): retrieval quality** (R1-R6, plus R4b). No spec file; diagnosis,
  decisions, plan and log in `plans/retrieval-progress.md`. R1-R3 done; billed runs showed
  retrieval does not help yet. R4b-1a (`scripts/compare_search.py`) showed vector
  search finds method documents: R4b-1b/2/3 dropped. R4c done (search before explaining a
  method, `draft-13`). The fichas become document cards (decisions 9-13, steps F1-F5):
  F1a done (migration 0006, `cards/`, `PUT/GET/DELETE /admin/documents/{doc_id}/card`).
  F1b done (`docling-import-files --cards DIR [--card-map FILE]`). The dev branch is at
  0006 with 15 cards imported (2026-12-04). F1c-1 done (`has_card` on documents and as a
  list filter, `markdown` in the card, `GET /admin/cards/template`). F1c-2 done (the UI's
  Card tab, the list's card filter and icon). F2 done (a retrieved document's card,
  once, before its first chunk in the reference block; `draft-14`). F3 done (a catalog of
  the documents with a card in the cached prompt, behind `RETRIEVAL_CATALOG`, off;
  `draft-15`). F3b done (the 16 ficha documents deleted
  on the dev branch: tenant `ayo` has 34 documents, 18 cards since 2026-12-08). A pair of `ayo-llm-check`
  scenarios on the catalog is done (`analyse_method_search[_catalog]`, 22 scenarios).
  Its billed run (2026-12-06): the catalog took DeepSeek and Haiku from 0/5 to 5/5.
  `RETRIEVAL_CATALOG` is on by default (decision 18). T24 done (2026-12-06; a helping
  colleague's voice, documents named only when asked; decision 49 in
  `plans/chat-progress.md`, `draft-16`, 22 scenarios). Manual scripts: `eval/scripts/`.
  F2b done (2026-12-06; key ideas, guide questions and typical errors in the card excerpt,
  no file in the catalog; decision 19, `draft-17`). T25 done (2026-12-10; a cause the user
  brings in understand kept as a hypothesis, since is not the detection date; decision 50 in
  `plans/chat-progress.md`, `draft-18`). T26 done (2026-12-10; only a cause of this problem
  is a hypothesis, never people; `draft-19`, 24 scenarios). novice-supervisor was run on
  `draft-18` (the 8D search missed both 8D documents: evidence for R7). R7a done
  (2026-12-10; `search_knowledge` takes `documents`, up to 3 catalog ids, the catalog
  lines show them; decision 20, `draft-20`, 25 scenarios). R7b done (the Trace tab shows a
  search's documents). R7 checked live (2026-12-10: the model narrowed the 8D search to
  both 8D documents itself). T27 done (the material named, not offered, when the user asks
  for it; `draft-21`, 26 scenarios); its check run: 5/5 on both models. The manual scripts
  are in Spanish, with a demo (`eval/scripts/demo.md`, 2026-12-10); its rehearsal on
  `draft-21` led to T28 (a question only when needed, nothing taken as done; decision 51 in
  `plans/chat-progress.md`, `draft-22`, 29 scenarios). T29 done (a document named by its
  card's title, not its stored title, often a file name; decision 21, `draft-23`). T30 done
  (another problem set aside may come back in analyse as a process condition; no phase
  names; decision 52 in `plans/chat-progress.md`, `draft-24`). **Next:
  T28's scenarios' check run and a
  second rehearsal (billed, when the user says); the manual scripts on `draft-22`
  (billed; the user's run on `draft-15` is the baseline); R4c's check run (billed) when the user says. Planned: Q1, a corpus quality report
  (duplicates, noise, PII; reads only, free); R6b, local reranking, and C1, chunking strategies,
  after R6a's relabelling; R7, a document filter on
  `search_knowledge`; C2, small-to-big retrieval;
  C3, a multi-level index, after C1 and C2.** The retrieval
  labels still name deleted fichas: relabel before any `compare_search.py` run. The
  relabelling is by a model (RL, 2026-12-10): RL1 done (`scripts/label_queries.py`, section
  labels in `compare_search.py`); RL2, the billed run with DeepSeek and Haiku (~$0.10), when
  the user says; RL3, the user's review of the disputes. R6a run (2026-12-05):
  no-go by decision 17's rule, but the labels are too narrow: to continue, a blind,
  broader relabelling of the queries, then a rerun ("Next" in the plan). Then F4a
  (`voyage-context-4` vs `voyage-4`, an experiment; decision 15). Chat side
  steps done; T23 (the trace per model call: migration 0005, the engine, `get_case_turns`,
  the transcript, the Trace tab; decision 48) is done. Done: T18 (one reply per turn), T19 (the
  validation bar: one clear test plus the user's agreement; decision 45, `draft-10`), T20
  (a summary that hits `SUMMARY_MAX_TOKENS` is `502 summary_truncated`; decision 46), T21
  (the hop cap's refusal kept from the user; `draft-11`) and T22 (prompt caching: a
  cached and a variable part, `cache_control` for `anthropic/` models, `cached_tokens` in
  `Usage` and the log; decision 47, `draft-12`).
- Done (2026-12-02): `ayo-llm-check` follow-ups L8-L13 (`models --list/--detail/--sort`,
  the scenarios on the engine's prompt files, a run is a whole turn, scenarios from the
  manual conversations); log in `plans/llm-progress.md`. After the second billed run the
  user's local `.env` uses `LLM_MODEL=deepseek/deepseek-v4.1-flash-1017` (`LLM_ZDR` off,
  the user's choice; the code default is still Mistral Small 3.2).
- Done (2026-11-30): U14, **Download** (Markdown) on a document's Content tab (edit offline,
  then Replace); log in `plans/ui-progress.md`. Online editing was evaluated, not planned.
- **Side steps of the test chat (2026-11-27):** T6 (the fake embedder's vectors are
  labelled `fake/document/<dims>`, so search skips them; decision 42 in
  `plans/chat-progress.md`) and T7 (`seed_demo_cases.py --embedder voyage`, billed, opt-in)
  are done; the dev branch was reseeded with Voyage (2026-11-27). T8 (the pool checks each
  connection before handing it out, so Neon closing idle ones no longer fails a request;
  decision 43) is done. T9 (2026-12-01: the action prompt suggests candidate actions,
  `PROMPTS_VERSION=draft-2`) and T10 (prompts: unknown facts, record at once, answer the
  user; `draft-3`) are done; findings of two manual conversations are in "Open items" of
  `plans/chat-progress.md`. T11 (a calendar of today ±7 days in the turn prompt for
  relative dates; `draft-4`) and T12 (`LLM_TEMPERATURE=default` for models that refuse it;
  `ayo-llm-check models` shows refused parameters) and T13 ("Para avanzar" in the case
  record, facts in their own field, shorter replies; `draft-5`) and T14 (no hypotheses about
  people, no re-recording after a hop; `draft-6`) and T15 (a refused tool call's
  `argument_errors` codes in the trace, the API and the Trace tab) and T16 (a closing style
  reminder; `draft-7`) and T17 (what counts as evidence and as a validated cause;
  `draft-8`) are done. Otherwise nothing is active: ask the user (candidates: the "Open
  items" below, or the parked E11, S3-S5 and D1).
- Done (2026-11-27): the UI from another device on the network (H1: the Vite dev and
  preview servers proxy the API's paths, one origin, no CORS; the API stays on
  `127.0.0.1`). Decisions and log in `plans/lan-progress.md`. Front end only.
- Done (2026-11-27): header navigation (N1-N3, option D: one row of tabs, a status pill, a
  connection menu with theme, language and Disconnect). No spec file; decisions, log, final
  report and "Open items" in `plans/nav-progress.md`. Front end only.
- Done (2026-11-30): docling import follow-ups K8 (the text inside pictures kept in the
  Markdown), K9-K11 (embedding requests capped by tokens, a per-minute rate limiter for
  Voyage's free tier, an upload `--timeout`), K12 (a failure report at the end of a run) and
  K13 (`--threads`, RapidOCR on onnxruntime: ~3x faster conversion). **Planned, not
  started: K14** (an experiment with docling's formula, chart and picture enrichments);
  plan in "Next" in `plans/kb-import-progress.md`, start with its brief.
- Done (2026-11-27): docling import follow-ups K3 (progress lines, `-v`, skipped files
  listed), K4 (old Office formats through OnlyOffice `x2t` or LibreOffice) and K6 (Voyage
  429s: `Retry-After`, capped backoff, a retry budget; decision 11) and K7 (`--delay`
  between embedded uploads; decision 12). Done
  (2026-11-26): docling import (`docling-import-files`: documents -> Markdown -> upload;
  K1-K2). No spec file; decisions, log and "Open items" in
  `plans/kb-import-progress.md`. Uploads make billed Voyage calls on the server: never run
  it against a real server without the user's OK.
- Done (2026-11-24): UI languages, English + Spanish (I1-I8). No spec file; plan,
  decisions, glossary, log, final report and "Open items" in `plans/i18n-progress.md`.
  Front end only.
- Done (2026-11-23): test chat and case inspector (`/chat`; C1-C10, T0-T5b and side
  steps). Spec `plans/claude-code-prompt-test-chat.md`; decisions, log, final report and
  "Open items" in `plans/chat-progress.md`. `POST /admin/cases/{case_id}/summary` and every
  chat message make real, billed model calls: never call them against a configured
  provider without the user's OK. Demo data: `scripts/seed_demo_cases.py` (no cost unless
  `--embedder voyage`).
- **Paused (2026-11-16): conversation engine core.** Spec
  `plans/claude-code-prompt-conversation-engine.md`; decisions (which override the spec where
  they differ), steps E1-E11 and log in `plans/engine-progress.md`. **Read both first.**
  E1-E10 are done. E11 (billed: live test, manual conversations, `ayo-llm-check` rerun) is
  **parked**: do not resume it without the user saying so; then give call counts and a
  cost estimate and wait for the user's OK.
- Done (2026-11-12): LLM provider through OpenRouter (L1-L6; spec
  `plans/claude-code-prompt-llm-provider.md`, decisions and log in `plans/llm-progress.md`).
  L7, the billed check run, is superseded by E11 of the engine milestone (decision 10 in
  `plans/engine-progress.md`). Do not run `ayo-llm-check run` or the OpenRouter live tests
  without the user's OK.
- Done (2026-11-10): test search screen in the UI (`/search`; decision 8 and steps
  U12-U13 in `plans/ui-progress.md`).
- **Paused (2026-11-10): search and retrieval evaluation.** Spec
  `plans/claude-code-prompt-search-eval.md`; decisions (which override the spec where they
  differ), steps S1-S5 and log in `plans/search-progress.md`. **Read both first.** S1 and S2
  are done (`POST /admin/search` is live). The evaluation harness (S3-S5) is parked until
  the user has agreed the case format with ayo (decision 10 there); do not resume it
  without the user saying so. Exact vector search:
  `docs/decisions/0002-filtered-vector-search.md`.
- Done (2026-11-10): status filter and bulk reprocess (B5, U10, U11; decision 7 in
  `plans/ui-progress.md`). Deployment (D1) is parked (decision 6 there).
- Done (2026-11-05): admin UI (React + Vite + TS in `ui/`, details in `ui/README.md`).
  Decisions (deployment: decision 5), progress log, final report and "Open items" in
  `plans/ui-progress.md`.
- Done (2026-11-02): documents CRUD. Spec `plans/claude-code-prompt-documents-crud.md`;
  plan, agreed deviations, progress log, final report and "Open items" in
  `plans/crud-progress.md` (the reference for its decisions).
- Done: the ingestion slice. Spec `plans/claude-code-prompt-markdown-ingestion.md`; its
  decisions and log in `plans/progress.md` (still the reference for earlier decisions).
- The spec files (`plans/claude-code-prompt-*.md`) are intentionally **untracked**; never
  commit them.
- Decision records: `docs/decisions/`.

## How we work (user's rules)

- **Baby steps.** One small step at a time. Before starting a step, write a short brief:
  what it delivers, files, design choices and deviations, tests. Wait for approval.
- Keep the docs current, in the same commit: `README.md` is the entry point (quick start,
  the endpoint table, everyday commands, layout) and links to topic docs in `docs/`. A new
  or changed endpoint goes in the README table and its topic doc (`knowledge-base.md`,
  `search.md`, `copilot.md`); a setting in `docs/configuration.md`; a command in the
  README and `docs/development.md` or `docs/operations.md`. A new topic doc is listed in
  the README's "Where to find what" (`tests/unit/test_docs_links.py` checks the links).
- After the step: update the active milestone's progress file (now
  `plans/<milestone>-progress.md`), make **exactly one commit** (code + tests + log together),
  summarise what changed and what to check, then **stop** for review.
  Never chain steps, even when told to "continue".
- **Push only when the user asks**, and never force-push.
- Tell the user before deviating from the spec; record agreed deviations under
  "Decisions" in that progress file.
- Commit messages end with the `Co-Authored-By` line given by the harness.

## Safety rules

- **Neon = production.** Tests never touch it. Manual runs may use the Neon **dev
  branch** only. Anything destructive on a remote database (downgrades, drops) needs the
  user's explicit OK first, after checking what is there.
- Secrets live only in the gitignored `.env` (also ignored: `ayodb.connect`, `voyage.ai`).
  Never print, log, commit or paste them into the chat. Show URLs with the password
  redacted (`sed -E 's#://[^@]*@#://***@#g'`) or print only the host.
- Never log document content (customer data) or API keys. Query strings can carry content
  (`?q=`): the access log drops them (`access_log.py`); keep it that way. Logs carry `doc_id`, tenant,
  counts and durations.

## Commands

```sh
uv sync                                   # install
uv run pytest                             # unit + API + integration (testcontainers); `live` deselected
uv run pytest -m "not integration and not live"   # no Docker, no database (a -m replaces the default "not live": keep it)
uv run pytest -m live                     # real, BILLED Voyage + OpenRouter calls, incl. the live conversation (ask first)
uv run ruff check . && uv run ruff format --check .
scripts/dev_db.sh up|down                 # local dev DB: pgvector/pgvector:0.8.7-pg18-trixie on localhost:5433
scripts/db_shell.sh [local|remote|migrations] [--write] [-- psql args]   # psql; remote is read-only by default
uv run alembic upgrade head               # migrations (uses MIGRATIONS_DATABASE_URL, else DATABASE_URL)
uv run ayo-copilot                        # run the API on 127.0.0.1:8000
uv run python scripts/export_openapi.py   # regenerate docs/openapi.json (--check: verify only)
uv run ayo-llm-check models --model ID     # OpenRouter listing: tools, context, prices, ZDR (free)
uv run ayo-llm-check models --list [--match TEXT] [--all] [--sort COL,-COL]   # every usable model (--all: every listed one; free)
uv run ayo-llm-check models --detail ID    # one model: listing details + one row per provider, usable or not (free)
uv run ayo-transcript SESSION_ID          # a session's transcript -> eval/conversations/ (reads only)
uv sync --group convert                   # docling + onnxruntime, optional (torch): plain `uv sync` removes it
uv run docling-import-files [PATH] --tenant T [--cards DIR [--card-map FILE]] [--out DIR] [-r] [--dry-run] [--no-upload] [-v] [--office-converter PATH] [--delay S] [--timeout S] [--threads N]   # docling -> Markdown -> upload (BILLED embeddings; ask first); --cards: fichas -> cards (free)
uv run python -u scripts/compare_search.py eval/retrieval/queries.json --host HOST [--rerank-only] [--wide] [--no-rerank]   # search comparison (BILLED query embeddings and reranks; ask first)
uv run python scripts/label_queries.py label eval/retrieval/queries.json --model ID --host HOST [--dry-run]   # the queries labelled per section by a model (BILLED unless --dry-run; ask first)
uv run python scripts/label_queries.py merge eval/retrieval/queries.json A.json B.json [--review FILE]   # two models' labels -> a new queries file + a review sheet (free)
uv run python scripts/seed_demo_cases.py  # demo cases (no model call); --host for the dev branch, --reset [--yes], --embedder voyage (BILLED; ask first)
uv run ayo-llm-check run --models A,B --runs 3   # tool-calling check: REAL, billed calls (cap: --max-calls)
# UI (in ui/, pnpm; details in ui/README.md)
pnpm install && pnpm dev                  # http://localhost:5173, API paths proxied to 127.0.0.1:8000 (no CORS)
pnpm dev --host                           # the same on your network (a phone): plain HTTP, trusted networks only
pnpm check                                # gen:api:check + lint + format:check + typecheck + test
pnpm gen:api                              # regenerate ui/src/api/schema.d.ts from docs/openapi.json
```

Integration tests start a Postgres container (Docker daemon required; no Compose here)
and are skipped with a clear message without Docker. `TEST_DATABASE_URL` overrides the
container; Neon URLs are refused.

`.env` currently points `DATABASE_URL` at the Neon dev branch (pooled endpoint) with
`ALLOW_REMOTE_DATABASE=true`. For the local DB, override in the shell:
`DATABASE_URL=postgresql://ayo:ayo@localhost:5433/ayo ALLOW_REMOTE_DATABASE=false uv run ...`.
Migrations on Neon must use the direct endpoint (host without `-pooler`).

## Layout

```
src/ayo_copilot/
  __init__.py          main(): logging.basicConfig + uvicorn (factory=True, log_config)
  access_log.py        DropQueryString: uvicorn's access log without query strings
  app.py               create_app(settings=None, *, docs_enabled=None), API description/tags,
                       CORS middleware, lifespan: prompts, pool, embedder, LLM provider, DB_LOG_LEVEL, dimension check
  retry_after.py       parse_retry_after (shared by the OpenRouter and Voyage clients)
  errors.py            ApiError + handlers: every error is {"detail": [{type, loc, msg}]}; LLM_FAILURES
  schemas.py           IngestResponse, Document, Chunk, DocumentUpdate, Page[T] -> *Page, Search*, errors
  dependencies.py      get_settings / get_pool / get_embedder / get_embedding_monitor / get_llm_provider / get_prompts (request.state), get_today
  routers/admin.py     /admin: upload, list, get, content, chunks, rename, reprocess, delete, bulk delete, search, tenants, settings, health (provisional X-API-Key auth, size limits)
  routers/copilot.py   /copilot: send a message, get a session (own key dependency), LLM errors -> 502/503
  routers/cases.py     /admin/cases: list, get, page turns, delete, generate the summary (billed); every channel
  routers/cards.py     /admin/documents/{doc_id}/card: put (a ficha), get, delete; /admin/cards/template
  documents.py         admin read/write operations on stored documents (own transactions)
  cards/               document cards: template.py (the ficha template as data: sections, rows,
                       fields), template.md (AYO's blank template through docling), model.py
                       (CardFields, also the API schema), parse.py (parse_ficha, strict;
                       CARD_PARSER_VERSION), store.py (put, read, remove; own transactions)
  cases.py             admin read operations on the copilot's cases (own transactions): page, detail, turns, delete
  health.py            /admin/health: check_database, EmbeddingMonitor (cached probe), TrackedEmbedder
  search.py            search(): embed_query, then exact vector search in one read-only transaction
  openapi.py           render_openapi() for the committed contract docs/openapi.json
  config.py            DatabaseSettings (Alembic), BuildSettings (app build: docs, CORS),
                       LLMSettings (ayo-llm-check), ConversationSettings < Settings
  db/pool.py           open_pool (register_vector per connection, check on checkout), set_db_log_level
  db/repository.py     hand-written SQL: upsert_document, replace_chunks, search_chunks, ...
  db/cards.py          hand-written SQL for document cards (lock_document, upsert_card, get_card, delete_card)
  db/conversations.py  hand-written SQL for cases, events, actions, links, traces, summaries (TraceRecord, StoredTrace, SummaryRecord)
  db/schema.py         SCHEMA_REVISIONS (every Alembic revision; the head is expected) + the startup log line
  ingestion/chunking.py    normalize_markdown, chunk_markdown (header + recursive splitters, small-chunk policy)
  ingestion/signatures.py  content/chunk/embed signatures, make_doc_id, CHUNKER_VERSION
  ingestion/embedding.py   Embedder protocol (embed_documents, embed_query), VoyageEmbedder (httpx2;
                           retries: Retry-After, capped backoff, budget; token-capped batches),
                           FakeEmbedder
  ingestion/rate_limit.py  RateLimiter: per-minute requests/tokens, slots booked in order (free tier)
  ingestion/storage.py     tenant and source_key validation (name is historical)
  ingestion/service.py     the pipeline: ingest_document, reprocess_document and their stages
  llm/types.py         ToolSpec, ToolCall, Message, Usage, LLMResponse (self-validating; content not in repr)
  llm/errors.py        LLMError and subclasses (safe messages, optional status)
  llm/provider.py      LLMProvider protocol (sync), check_request
  llm/build.py         build_llm_provider (no request, no key check), describe_llm_provider (startup log)
  llm/fake.py          FakeLLMProvider (scripted, records calls) and response helpers
  llm/check/           ayo-llm-check core: scenarios.py (the engine's tools and prompt files, 29 scenarios),
                       evaluate.py (verdicts), runner.py (runs as turns, follow-up calls; metrics, Wilson CIs), report.py,
                       catalog.py (models listing, per-model endpoints), cli.py (ayo-llm-check)
  conversation/case.py     CaseSnapshot (Case, Event, Action) and TurnChanges (what a turn accepted)
  conversation/phases.py   TRANSITIONS, exit criteria (missing_for), describe_missing / describe_targets
  conversation/tools.py    TOOLS (one ToolDef per tool: spec, phases, handler), tools_for_phase, execute_tool
  conversation/prompt_files.py  load_prompts (string.Template, once at startup) -> PromptSet
  conversation/prompts/    draft prompt files (Spanish): base.md, one per phase, glossary.md, summary.md
  conversation/context.py  build_system_prompt (parts, delimited data blocks), build_messages (window)
  conversation/query.py    build_query: the retrieval query from the case state
  conversation/reply.py    compose_reply and the fallback message
  conversation/summary.py  the case summary: build_summary_prompt, generate_summary (one call, no tools)
  conversation/store.py    resolve_case (race-safe), load_snapshot, commit_turn (version check), read_session, read_traces
  conversation/engine.py   TurnEngine.handle_turn: model loop, phase hops, caps, retrieval, trace, commit
  conversation/channels.py IncomingMessage, ChannelAdapter, WebAdapter, handle_message (resolve case + turn)
  conversation/transcript.py     render_transcript (view + traces -> Markdown), write_transcript
  conversation/transcript_cli.py ayo-transcript (read-only; eval/conversations/, git-ignored)
  docling_import/      docling-import-files: plan.py (scan, Markdown names, up to date, clashes, skipped, excluded folders),
                       cards.py (--cards: a ficha's document by --card-map or its name; same-text and shared conflicts),
                       converter.py (Converter protocol, DoclingConverter, write_markdown),
                       office.py (.ppt/.doc/.xls -> new format: x2t or soffice, UpgradingConverter),
                       upload.py (Uploader: POST /admin/documents, list, put_card; rejected vs aborted), cli.py
  llm/openrouter.py    OpenRouterProvider (httpx2): serializers, error mapping, parse_completion,
                       retries (Retry-After, budget), one log line per call with generation ids
migrations/            Alembic; 0001 = documents + chunks (vector(1024), HNSW cosine)
                       0002 = documents.chunk_count/size_bytes/*_config + list index
                       0003 = problems, problem_events, actions, conversation_links, turn_traces
                       0004 = case_summaries (one AI summary per case)
                       0005 = turn_traces.calls (one entry per model call), embed_ms, search_ms
                       0006 = document_cards (one card per document: the ficha and its fields)
scripts/               dev_db.sh, db_shell.sh (psql; no tests, a personal tool), export_openapi.py,
                       seed_demo_cases.py (demo cases for the test chat; no tests; fake or Voyage embeddings),
                       compare_search.py (vector vs full-text vs hybrid vs reranked on labelled queries; reads only; billed query embeddings and reranks),
                       label_queries.py (the queries labelled per section by two models, merged, disputes to a review; reads only; billed model calls)
docs/                  topic docs: knowledge-base, search, copilot, configuration, operations,
                       development (.md); openapi.json (generated, committed), decisions/
eval/llm/              ayo-llm-check reports (git-ignored) and example-report.json (scripted)
eval/conversations/    transcripts (git-ignored: they hold conversation content)
eval/retrieval/        compare_search.py's labelled queries and reports (git-ignored: they name documents)
eval/scripts/          manual evaluation scripts and a demo script (demo.md), in Spanish (tracked: invented cases, no document names)
tests/{unit,api,integration,live}/, tests/fixtures/ (Spanish Markdown)
ui/                    admin UI: React + Vite + TS, Tailwind v4 + shadcn/ui; layout in ui/README.md
  src/i18n/            i18next set-up and the catalogs, locales/{en,es}/<area>.ts (typed keys)
  src/api/schema.d.ts  generated from docs/openapi.json (never edit)
  src/apiPaths.ts      the API's path prefixes: the Vite proxy (vite.config.ts) and the route-clash test
```

## Conventions

- Python 3.12, uv, ruff (line length 100). Type annotations on new code. English for
  code, comments, logs and API messages; test fixtures use realistic Spanish text.
- psycopg 3 + psycopg_pool + pgvector, hand-written SQL, **no ORM** (SQLAlchemy is only
  there because Alembic needs it).
- Repository functions take a connection and never commit; the service owns transactions.
  The embedding provider is called outside any transaction.
- LLM calls log metadata only (models, attempts, tokens, cost, tool names, generation
  ids): never prompts, messages, tool arguments, text or reasoning; tests check every path.
- **Keep the `ayo-llm-check` scenarios current** (`llm/check/scenarios.py`). They run on the
  engine's prompt files and tools, so most changes reach them by themselves; but when a
  step changes what a phase expects (prompt rules, a `PROMPTS_VERSION` bump, tools, exit
  criteria, a decision such as T19's validation bar) or a manual conversation finds a new
  model mistake, check whether a scenario's case, messages or expectations must change,
  or a scenario should be added, and do it in that step (or name it as a follow-up).
  Keep the ids stable so runs stay comparable; retire one rather than reuse its id.
- Vector search is exact (ADR 0002): never rely on the HNSW index for filtered queries.
  Search queries are as sensitive as documents: never log the query or the chunks found.
- HTTP client is `httpx2` (pydantic's fork), not `httpx`; tests mock it with `MockTransport`.
- Changing what a ficha parses to: bump `CARD_PARSER_VERSION` (`cards/parse.py`); a change to
  AYO's template means updating `cards/template.md` and `cards/template.py` together
  (`tests/unit/test_cards_template.py` checks they agree).
- Changing chunking behaviour or the embedded text format: bump `CHUNKER_VERSION`.
  Changing the vector size needs a new migration (startup checks it).
- A new migration also goes at the end of `SCHEMA_REVISIONS` (`db/schema.py`); startup logs
  whether the database is current, and `tests/unit/test_db_schema.py` checks the chain.
- Settings tests pass `_env_file=None` (or a tmp file) so they never read the real `.env`.
  `.env` is read from the project root whatever the cwd (`AYO_ENV_FILE` overrides it);
  empty values count as unset.
- Errors: raise `ApiError(status, type, msg, loc)` in routers; never `HTTPException` with a
  string detail. Service validation raises `InvalidInputError(msg, field=..., code=...)`.
- OpenAPI is part of the product: every endpoint has summary, description, tags,
  `operation_id` and every status in `responses` with examples; every schema field has a
  description (`tests/api/test_openapi.py` enforces it). **Never put `null` in an
  object-level example** (FastAPI drops it: `exclude_none` in `get_openapi`): a model with
  nullable fields gets examples per field only, and Swagger builds the sample from them.
  Every example must validate against its schema (tested, strictly). After any API change, re-export
  `docs/openapi.json` and commit it in the same commit (a snapshot test fails otherwise);
  every documented status must be triggered for real in `tests/api/test_contract.py`.
  Then run `pnpm gen:api` in `ui/` and commit `ui/src/api/schema.d.ts` too
  (`pnpm gen:api:check` fails otherwise). The UI's routes share the origin with these paths
  in production, so a new top-level API path must not clash with a UI route
  (`ui/src/paths.test.ts`). Tests build the app with
  `create_app(docs_enabled=True)` so they never read `.env` (CORS is then off).
- `{doc_id}` path parameters use `DOC_ID_PATTERN` (malformed -> 422, unknown -> 404
  `document_not_found`). Every `/admin` and `/copilot` route needs the key:
  `tests/api/test_admin_auth.py` and `test_copilot_auth.py` enumerate them from the OpenAPI
  document, so never hide such a route from it. The contract test covers both prefixes.
- UI (`ui/`): TypeScript strict, ESLint type-aware + Prettier (width 100, no semicolons,
  single quotes); `pnpm check` must pass. TypeScript stays on 5.x until typescript-eslint
  and openapi-typescript support 7. Theme colours only through the tokens in
  `src/index.css`. Tests use MSW; unhandled requests fail. UI copy goes through the
  i18next catalogs (`src/i18n/locales/{en,es}/`: English source, Spanish typed against
  it; details in `ui/README.md`, "Languages"); `i18next/no-literal-string` fails lint on
  a literal in JSX, and formatters take the language (no default). API calls go
  through `useApiClient()` + `unwrap()`, errors are `ApiError`. UI routes never start with
  an API path (`/admin`, `/health`, `/docs`, `/redoc`, `/openapi.json`).
- Integration tests (`tests/integration/`, `tests/api/`; fixtures in `tests/conftest.py`)
  use the `db_pool` fixture (tables truncated before each test) or `scratch_database_url`
  (a throwaway database) for migration-level tests.
