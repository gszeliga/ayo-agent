# Retrieval quality milestone: plan and progress

The knowledge the copilot retrieves during a conversation, made useful. There is no spec
file: the request ("how can we improve the quality of the retrieved chunks? They all look
useless to me", 2026-12-01), the diagnosis below and the decisions are the agreement. It
follows the test chat's side steps T9-T17 (`plans/chat-progress.md`).

## Next (resume here)
Plan agreed 2026-12-01. R1 (variety and junk filter), R2 (the `search_knowledge` tool,
engine part) and R3 (the search guidance, `draft-9`, and the comparison run) are done.
The comparison (log below): `engine`'s chunks were useless (the user: "those chunks
suck") and cost ~35% more per turn; in `model` mode Haiku never searched. Proposed next,
the user to choose the order: the chat's T18 (the doubled reply) and T19 (the validation
threshold), both in `plans/chat-progress.md`'s "Open items"; then R4 (cleaner chunks),
then R6 (proposed default: `model`).

## The problem (2026-12-01)
Seen in turns 7-9 of case `f76b0b5b…` (dev branch, tenant `ayo`, 50 documents, ~3,500
chunks), read from the stored chunks without any Voyage call:
1. **The query describes the incident, so it finds other incidents.** `build_query` joins
   what, where, the last message, the evidence and the hypotheses (up to 2,000
   characters). It matches training examples of other problems (napkin waste, a
   breakdown), not method guidance (how to analyse short stops, material variation).
2. **Noisy chunks from converted slide decks**: a table of contents ("5.2 Manufacturing
   Process problems ……"), VSM number grids ("1 seg 0,05d 1 seg 0,05d…"), `<!-- image -->`
   placeholders.
3. **The same chunks every turn, from one document**: turns 7, 8 and 9 got nearly the same
   five, three from "Problem Solving" (the stable what/where dominate the query; no cap
   per document).
4. **Nothing stands out**: similarities 0.64-0.69. No validated threshold
   (`RETRIEVAL_MIN_SIMILARITY` unset; the evaluation harness S3-S5 is parked). The
   knowledge base is training material, so some answers may simply not be in it.

## Decisions (agreed 2026-12-01)
1. **Chunks seen in earlier turns are not skipped.** The model only sees the current
   turn's knowledge (earlier turns' blocks are not in its context), so skipping them would
   hide the best ones.
2. **`POST /admin/search` stays unfiltered** (the test search screen shows the raw ranking,
   useful to judge the knowledge base); the copilot's selection applies to conversations.
3. **Search queries are never logged.** *Amended 2026-12-01 (R2, the user):* the
   model's `search_knowledge` query **is stored** in the turn's trace (`tool_calls[].query`,
   jsonb) and shown in the inspector's Trace tab, so its searches can be judged; it is
   customer content like the messages, kept out of `repr` and never logged. Engine-built
   queries stay unstored.
4. **The model-written search comes behind a switch**, `RETRIEVAL_MODE=engine|model`
   (named by the user, 2026-12-01, instead of `auto|tool`), default `engine` (today's
   behaviour); a new default only after a comparison, as its own step.
5. **Billed runs stay the user's call** (persona runs, re-embedding, evaluation queries):
   call counts and a cost estimate first.
6. **The junk rule's letter minimum is 40, not the brief's 80** (R1, 2026-12-01, told to
   the user): on the dev branch's 3,486 chunks, 80 letters skipped 31% including real short
   sentences ("Possible causes documented in structured form and completed in Ishikawa
   diagram(s)"); 40 skips 21% (518 too short, 142 mostly digits or symbols, 59 tables of
   contents), and the samples were table borders, form templates and number rows.

## Plan (one commit per step, brief first, stop after each)
- [x] **R1** Variety and junk filter at retrieval (option B). `conversation/retrieval.py`:
  `select_chunks(results, top_k, max_per_document)` and `is_low_content(text)` (after
  dropping `<!-- image -->`: fewer than 40 letters (decision 6), letters under half the characters, or a
  dot leader of 6+ dots). The engine asks `search()` for `top_k x 4` (at most 50) and keeps
  `RETRIEVAL_TOP_K`. Setting `RETRIEVAL_MAX_PER_DOCUMENT` (default 2). No billed call;
  checked on the stored pools of existing traces.
- [x] **R2** The model writes the search, engine part (option A, first half): a
  `search_knowledge(query)` tool (at most 300 characters) in the phases of
  `RETRIEVAL_PHASES` when `RETRIEVAL_MODE=model`; the engine runs it (R1's selection) and
  returns the chunks as the tool result inside the same `<referencia>` data block,
  neutralized, with titles; at most `RETRIEVAL_MAX_SEARCHES` per turn (default 2); the
  trace records the chunks, the call and the query (decision 3), never the logs. Tested with the fake model.
- [x] **R3** The model writes the search, prompts (option A, second half): when to search
  (a method question, not the incident; only when it helps), cite the document;
  `PROMPTS_VERSION` bump. Then a comparison run, `engine` vs `model` (billed, the
  user's call).
- [ ] **R4** Cleaner chunks at ingestion (option C): drop tables of contents, image
  placeholders and number-only content when chunking; `CHUNKER_VERSION` bump; reprocess the
  knowledge base (billed re-embedding of ~3,500 chunks, cents; the user's OK). To plan
  together with K14 (docling enrichments, `plans/kb-import-progress.md`).
- [ ] **R5** Measure (option D): a small Spanish evaluation set (10-15 questions with the
  documents expected) run through `/admin/search`. **Blocked**: S3's case format is to be
  agreed with ayo (decision 10 in `plans/search-progress.md`); unpark only when the user
  says so. Needed before a similarity threshold or reranking.
- [ ] **R6** Decide: the default `RETRIEVAL_MODE`, `RETRIEVAL_PHASES` (today only
  `analyse`), a threshold, reranking. Each a small step of its own, after R3-R5.

## Open items
- A query embedding took 5.7 s in one turn (`embed_ms=5687`, Voyage free tier: the rate
  limiter or a slow answer); not looked into (also in `plans/chat-progress.md`).
- **R1's junk rule misses a number grid with a few words at the end** (`DMAIC - Measure`,
  "Value Stream Mapping": "1 seg 0,05d 1 seg 0,05d … Tasa de servicio baja …") and a list
  of process-step labels ("El Flujo convertido a VSM"): two of the five chunks of every
  `engine` turn in the R3 comparison. For R4.
- Retrieval only runs in `analyse` by default; whether challenge and action should search
  is part of R6 (the user's `.env` has a commented `RETRIEVAL_PHASES=challenge,analyse,action`).

## Progress log
- **Plan (2026-12-01).** Diagnosis from the stored chunks of case `f76b0b5b…`; options B, A,
  C, D proposed in the chat; the user asked for a trackable plan before starting. This
  file; `CLAUDE.md` points to it.
- **R1 (2026-12-01): variety and a junk filter at retrieval.** New
  `conversation/retrieval.py`: `pool_size` (`top_k x POOL_FACTOR` (4), at most 50),
  `is_low_content` (image placeholders dropped, then a dot leader of 6+ dots or `……`,
  fewer than `MIN_LETTERS` (40) letters, or letters under half the visible characters) and
  `select_chunks` (search order, at most `max_per_document` per document, junk skipped,
  ranked again from 1, fewer when the pool runs out). The engine asks for the pool and
  keeps `RETRIEVAL_TOP_K`; the trace and the reference block get the selection. Setting
  `RETRIEVAL_MAX_PER_DOCUMENT` (default 2, 1-50; `.env.example`, `configuration.md`);
  `copilot.md`. `POST /admin/search` unchanged (decision 2). Calibrated on the dev branch's
  chunks read locally (decision 6); the brief's check on stored pools was not possible (a
  trace keeps only the 5 chunks kept, not the pool), so the effect on a conversation shows
  in the next persona run. Tests: the junk shapes and kept prose, the pool size, the cap
  and order, junk skipped, `top_k`; the engine's pool request and two chunks of one
  document; settings. The engine tests' one-line chunk fixtures became sentences (they
  were junk by the new rule). Full suite 1798, ruff green. No billed call.
- **R2 (2026-12-01): `search_knowledge`, engine part.** `tools.py`: the spec (`query`, at
  most `SEARCH_QUERY_MAX` 300 characters; description: a method question, not the
  incident), `validate_search` (the same schema checks and argument codes as the other
  tools, plus `query:empty`), `search_done` / `search_refused`; `ToolOutcome.query`
  (out of repr). `engine.py`: `_tools` adds the spec when `RETRIEVAL_MODE=model` and the
  phase is in `RETRIEVAL_PHASES`; `_search_call` runs it (`tool_not_offered`,
  `search_limit` past `RETRIEVAL_MAX_SEARCHES`, `search_failed` on an embedder error with
  `retrieval_error`), merges new chunks into the turn's knowledge without duplicates and
  answers `{"ok": true, "found": n}`; the results reach the next call through the same
  `<referencia>` block (one path, one neutralization); `_retrieve` (the engine's own
  search) only runs in `engine` mode, so a hop drops the knowledge in `model` mode;
  `_search` shared by both. Settings `RETRIEVAL_MODE` (`engine`/`model`, default
  `engine`) and `RETRIEVAL_MAX_SEARCHES` (1-5, default 2). The query in
  `ToolCallTrace` (jsonb, out of repr), `CaseToolCall.query` in `list_case_turns`
  (OpenAPI and `schema.d.ts` regenerated), the Trace tab ("query: “…”" / "consulta:")
  and `ayo-transcript`. Docs: `configuration.md`, `.env.example`, `copilot.md` (tools
  table, retrieval, the trace's one exception). No prompt change (R3). Tests (fake model and
  embedder, `test_conversation_search_tool.py`): offered only in model mode and retrieval
  phases; the query searched with the right tenants and pool, chunks in the next call's
  block, no engine search; two searches merged, a third refused; invalid arguments and a
  failed embedding; `tool_not_offered`; the query never in the logs (caplog). Plus
  settings, the trace round trip and repr, the transcript, the API field, the UI in both
  languages. No billed call.
- **R3, code (2026-12-01): the search guidance.** `context.SEARCH_GUIDANCE` (Spanish): when
  a search helps (a method: how to analyse this kind of problem, which tool fits, how to
  validate a cause, how to structure an action plan), a method question in few words and
  without case data (no names, figures or plant: also keeps customer details out of the
  stored queries), not every turn, ignore useless results, cite the document. Added after
  the phase prompt only when `search_knowledge` is offered (`build_system_prompt(...,
  search_tool=True)`, set by the engine's `_searchable`), so `engine` mode's prompt is
  unchanged and the comparison clean. Phase prompt files unchanged. `PROMPTS_VERSION` ->
  `draft-9`; `copilot.md`. Tests: the guidance only with the flag, after the phase prompt
  and before the date; the engine sets it exactly when the tool is offered. Full suite
  1810, ruff green. The comparison (billed) is next: same 15-step persona, Haiku 5.5,
  `RETRIEVAL_PHASES=analyse`, once per mode; judged per analyse turn on useful chunks
  (the user), citation, searches and their queries, cost and reply length.
- **R3, comparison (2026-12-01, billed, the user's OK).** The same persona (Haiku 5.5,
  `draft-9`, `RETRIEVAL_PHASES=analyse`), sent by the user; run 2 first, run 1 with the
  same messages. Analyse turns only:

  | | Run 1 `engine` (`54423e03…`, turns 8-12) | Run 2 `model` (`d49f15af…`, turns 10-16) |
  |---|---|---|
  | Analyse turns | 5 | 7 |
  | Chunks given to the model | 5 per turn, 6 distinct in all | 0 (no search) |
  | Useful (the user) | none ("those chunks suck") | n/a |
  | Reply cites a document | never | n/a |
  | Prompt tokens / turn | 12,210 | 8,484 |
  | Output tokens / turn | 1,169 | 968 |
  | Cost / turn | USD 0.0018 | USD 0.0013 |
  | Time / turn | 11.5 s | 9.1 s |

  `engine`: the same chunks every turn (the case record dominates the query): two napkin
  incidents and a "validate causes" example from `03 Problem Solving`, OEE loss
  definitions, and two slide-deck leftovers that R1 let through (open item). The model
  ignored them. `model`: Haiku did not search once in 7 turns, not even when choosing how
  to validate the cause (a case the guidance names). Both runs reached the same
  conclusions without the knowledge base; with today's chunks, retrieval adds cost and no
  value. Proposal for R6: default `model`; revisit after R4. Seen in both runs, outside
  retrieval (in `plans/chat-progress.md`): the doubled reply and a validation bar above
  T17's. Total spend of both runs about USD 0.035.
