# Test chat milestone: plan and progress

A test chat and case inspector in the admin UI (`/chat`), and first the cases API it
needs. Spec: `plans/claude-code-prompt-test-chat.md` (untracked, like the earlier specs;
pasted into the session on 2026-11-16). The spec assumes a cases API "from the previous
backend task"; there is no such task or spec, so the C steps below fill that gap and this
file is their reference. The decisions here win over the spec, the plan and the log.

## Next (resume here)
C1-C8 and the access-log side step done and pushed (2026-11-17, up to `7cc0378`); the
clickable prototype T0 is approved (2026-11-17); C9 (`chunk_index`) and C10 (one usage
shape) are done and pushed. T1 (route, nav, cases list, the `cost` wording) and the
schema-revision side step are done and pushed (2026-11-19, up to `a62e26f`); T2 (a case,
read-only) is done (2026-11-19); T3 (sending) is done (2026-11-19). T4 was split (decision
37); T4a (the inspector's frame, State and Actions) is done (2026-11-23). Demo cases are
seeded on the Neon dev branch (side step, 2026-11-23); the inspector and the cases list are
resizable (T4a fix, decision 38). T4b (the Trace tab) is done
(2026-11-23). T5 is split (decision 39); the summary model in `GET /admin/settings` (side
step, decision 40) is done (2026-11-23). T5a (the Summary tab) and T5b
(delete, export, the final report) are done (2026-11-23): **the milestone is done**; see
"Final report" below. Side steps after it (2026-11-27): T6 (the fake embedder's vectors
labelled as such, decision 42) and T7 (`seed_demo_cases.py --embedder voyage`) are done;
the dev branch was reseeded with Voyage on 2026-11-27 (the user's OK; search ranks the demo
documents by meaning now, confirmed by the user). T9 (2026-12-01: the action prompt suggests
candidate actions, `PROMPTS_VERSION=draft-2`) is done; the findings of that day's manual
conversation are in "Open items". T10 (2026-12-01: prompts for unknown facts, recording
at once, answering the user, proposing analyse; `draft-3`) is done. T11 (2026-12-01: a calendar
of today ±7 days in the turn prompt, for relative dates; `draft-4`) is done. T12
(`LLM_TEMPERATURE=default` for models that refuse it; a "refuses" column in
`ayo-llm-check models`; decision 44) is done. T13 ("Para avanzar" in the case record,
facts in their own field, shorter replies; `draft-5`) is done. T14 (no hypotheses about
people; no re-recording after a phase change; `draft-6`) is done. Proposed next: T15
(which argument a rejected tool call failed on, as codes, in the trace; an API change) is
done. T16 (a closing style reminder, last in the turn prompt; `draft-7`) is done; the
`LLM_REASONING_EFFORT=none` experiment is the user's call. T17 (what counts as evidence and
as a validated cause; `draft-8`) is done. T18 (the reply is the turn's last text, not
all of them joined) is done and checked live. Proposed side steps, each briefed first:
**T19** the validation bar (done 2026-12-03, option A, decision 45); **T20** a clearer
summary failure when the output cap is hit (done 2026-12-03, decision 46); **T21** never tell the user about a refused transition (done
2026-12-03). **T22** prompt caching (done 2026-12-03, decision 47). **T23** the trace per
model call, split (decision 48): T23a (migration 0005, the engine, the API, the
transcript) and T23b (the Trace tab) done 2026-12-03. **T24** a helping colleague's
voice, room to explain proposals, documents named only when asked (done 2026-12-06,
decision 49, `draft-16`). **T25** a cause brought in understand kept as a hypothesis, and
since is not the detection date (done 2026-12-10, decision 50, `draft-18`). **T26** only
a cause of this problem is a hypothesis (done 2026-12-10, `draft-19`). The Neon dev branch is at 0004:
`alembic upgrade head` there (direct endpoint) needs the user's OK; until then its
copilot messages and case turn pages fail. Retrieval's next step is R4b-1 (`plans/retrieval-progress.md`).
Retrieval quality continues as its own milestone: `plans/retrieval-progress.md`.

What the UI steps start from:
- The approved prototype (T0 below: link, version and what it settles) and the spec's UI
  sections (layout, actions, errors, quality, tests), with the decisions below overriding
  both: no mock layer (1), `/copilot/*` and `/admin/cases/*` (2), title from `what` (4),
  the structured summary built from `get_case` (5), messages numbered by turn (7, 13), the
  stored AI summary with `stale` (8, 16), no e2e test (9), and 18-25.
- Endpoints (types in `ui/src/api/schema.d.ts`, generated): `list_cases`, `get_case`
  (header, facts, events, actions, `summary`), `list_case_turns` (oldest first; latest page
  at `offset = max(0, turns - limit)`, older pages at `offset -= limit`, a new turn at
  `offset = turns`), `delete_case`, `generate_case_summary` (billed when a real provider
  is configured), `POST /copilot/messages`, `GET /copilot/sessions/{session_id}`.
- After a turn: refetch `get_case` and fetch the new turn (decision 13). A case with
  `web_session_id: null` or a closed one opens read-only (decision 19). After a delete,
  start a new `session_id` (decision 15).
- Read `ui/README.md` and the existing UI code first (routes in `ui/src/paths.ts`, the
  API client, MSW tests); UI routes must not clash with API paths.

## Decisions (agreed 2026-11-16)
1. **Backend first.** The cases API does not exist, so it is built (C1-C8) before the UI,
   which then uses generated types only: no mock layer with hand-written types.
2. **Names follow the code, not the spec**: the channel is `/copilot/*` (engine decision
   23), not `/web/*`; the inspection API is `/admin/cases/*` (every channel, admin key).
   A case is the problem (`problems`, `case_id`); a session is the web channel's thread
   (`session_id`, generated by the client), linked to its case in `conversation_links`.
3. **One commit per step**, brief first, stop after each (the repo's rule).
4. **No title column**: `title` is derived from `what` (cut to 80 characters), null until
   `what` is recorded. No migration for it.
5. **No `get_case_summary` endpoint**: the structured summary would repeat `get_case`; the
   UI builds it from that response.
6. **The trace records the proposed phase** of each `propose_transition` call (a phase name,
   never content; null in older traces), so a rejected transition shows its target and
   error code. Done before `get_case` (C3) so the trace shape is final when it is exposed.
7. **Messages carry their turn number** in `get_case`: each committed turn writes exactly
   one user message, one reply and one trace (`commit_turn`), so the API numbers them and
   the UI never pairs by guessing.
8. **The AI summary is stored** (agreed 2026-11-16), one per case, regenerated only on
   request: `case_summaries` (migration 0004) with `source_version`; `get_case` returns it
   with `stale` when the case version moved on. Writing it never bumps the case version (so
   it cannot cause `409 case_changed`). Generating it is the only billed path; tests use the
   fake provider and no real call is made without the user's OK. Migrations 0003 and 0004
   reach the Neon dev branch only with the user's OK.
9. **No e2e test**: the UI has no e2e tooling (Vitest + MSW only), and Playwright would be
   a heavy addition.
10. **Turns are paged apart from the case** (agreed 2026-11-17, C4 brief): `get_case`
    carries the header, facts, annotations and actions only. Messages and traces come
    from `GET /admin/cases/{case_id}/turns` (C5), one item per turn (user message, reply,
    trace), so the UI loads older turns as you scroll. This adds a step: delete, summary
    table and summary generation move to C6-C8.
11. **`chunk_id` is exposed** in the trace's retrieved chunks (an id, never text), next to
    `doc_id`, the document title and `document_deleted` (agreed 2026-11-17).
12. **The admin view is cross-tenant**: no tenant parameter on `/admin/cases/*`
    (agreed 2026-11-17).
13. **Turns page oldest first with `offset`** (agreed 2026-11-17, C5 brief), in the usual
    `Page` shape. Turns are only added at the end, so offsets never move while chatting
    (newest first would shift every page by one per new turn; a cursor would need a new
    page shape). The UI loads the latest with `offset = max(0, turns - limit)`, steps back
    by `limit`, and after a turn fetches `offset = turns`. Pages are chosen by the SQL
    (`order by turn_no limit offset`), not by sorting in code.
14. **A turn missing its user message or reply is a server error** (500,
    `MissingTurnMessage`), not a null field: `commit_turn` writes both with the trace, so
    a gap is a bug.
15. **Deleting a case frees its session** (agreed 2026-11-17, C6 brief): the link goes with
    the case (`on delete cascade`), so a later message on the same `session_id` opens a new
    case; no tombstone. A turn running during the delete fails its version check and
    answers `409 case_changed`, storing nothing.
16. **Summary storage** (agreed 2026-11-17, C7 brief): `case_summaries` keyed by
    `problem_id` (one per case, cascade on delete) with `content`, `source_version`,
    `model`, `prompts_version`, `total_tokens`, `cost`, `created_at`. The API exposes
    `content`, `model`, `generated_at`, `source_version` and `stale` (source version below
    the case's); tokens and cost are stored for cost tracking only. The upsert never
    replaces a summary made from a newer case version (racing generations: the later case
    wins). The summary prompt gets its own version string in C8.
17. **Summary generation** (agreed 2026-11-17, C8 brief): `409 case_empty` for a case with
    no turns (no call made); the model gets the whole case record and the latest
    `SUMMARY_MAX_MESSAGES` (40) messages; `SUMMARY_PROMPTS_VERSION` apart from
    `PROMPTS_VERSION`; `SUMMARY_MODEL` (unset: `LLM_MODEL`) and `SUMMARY_MAX_TOKENS` (800).
    Model failures map as in `/copilot` (the table moved to `errors.py`).
18. **Prototype first** (agreed 2026-11-17): the screen is settled on the U1 Artifact (T0)
    before any UI code, as U1 and U12 were. It is a reference, not code to port.
19. **Read-only cases**: one from another channel (`web_session_id: null`) and a closed one
    (the API answers `409 case_closed`) open with the input disabled and the reason shown.
20. **Hypotheses as the API has them**: the State tab lists hypotheses, then discarded ones
    (a discard is its own event, not linked to its hypothesis; a note says so), the
    validated cause and the evidence. No "confirmed" group: that is the validated cause.
    The facts are `what`, `where`, `since`, `standard` (the spec's "impact" does not exist).
21. **Navigation** (superseded 2026-11-27 by decision 1 in `plans/nav-progress.md`: Test
    chat is an ordinary tab, the divider stays, the group is "Knowledge base"): "Test chat" comes first, as an accent pill with an icon, then a divider
    and the "Knowledge" group (Documents, Search, Indexing settings). The landing page
    after connecting stays Documents; a link to `/chat/:caseId` survives the connect screen.
22. **Generating the AI summary asks first**: a dialog names the model and says the call is
    billed; Cancel or Generate.
23. **Retrieved chunks link to their document** (from the trace): the document opens on its
    Chunks tab at the chunk's page with the chunk outlined, and "Back to the chat" returns
    to the case. Chunk ids are random and replaced on every reprocess or replace, so the
    API resolves `chunk_index` at read time (C9): null when the chunk is no longer stored
    ("Changed since": the link opens the document), no link for a deleted document.
24. **Usage per case, one shape** (revised 2026-11-17 at the C10 brief): `LLMUsage`
    (`llm_calls`, prompt, completion and total tokens, `cost`; null when not reported)
    mirrors `llm/types.Usage` and is used three times: a turn's `trace.usage` (replacing
    its flat fields), the AI summary's `summary.usage` (one call, total tokens and cost
    only) and the case's `usage` (every turn plus the summary). A total sums what was
    reported, null only when nothing did; no extra counters. The chat header shows the
    case's cost and tokens; the Trace tab's "Case totals" shows cost, tokens and calls,
    with one line each for the turns and the summary. Latency, capped turns, retrieval
    failures and failed tool calls stay per turn. A regenerated summary replaces the
    stored one (its cost leaves the total); billing reports stay with OpenRouter (spend
    per key and model, generation ids in our logs). No cost column or sort in the list.
25. **Layout**: the cases list collapses to a rail (show, new conversation, a count); the
    inspector can be hidden and is a drawer on narrow screens. "Load earlier turns" is a
    button, not loading on scroll. Export (Markdown, JSON) fetches the turns not loaded
    yet first (reads only), so the file has the whole case.
26. **The list's filters live in memory** (agreed 2026-11-19, T1 brief): search, tenant,
    phase and state are page state, never in the URL (the search is content; the others
    would have to ride along on every case switch). They survive switching cases, not a
    reload. The page is a layout route, so the loaded pages survive too.
27. **"New conversation" comes with T3** (agreed 2026-11-19, T1 brief), where it works; the
    T1 rail shows only Show cases and the count.
28. **The collapsed list is not remembered** (agreed 2026-11-19, T1 brief): memory only.
29. **Refresh starts the turns over** (agreed 2026-11-19, T2 brief): it re-reads the case,
    then resets the turns to the latest page (computed from the case's new turn count when
    fetched); re-fetching the loaded offsets would miss turns added elsewhere.
30. **Scroll position** (agreed 2026-11-19, T2 brief, as browser scroll anchoring; built
    as a `flex-col-reverse` scroll area instead, which does the same in every browser,
    Safari included, without scroll code): opens at the newest turn, keeps its place when
    older turns load.
31. **Usage format** (agreed 2026-11-19, T2 brief): `$0.0021` below a cent, `$0.02` from a
    cent, `<$0.0001` for less; `850 tokens`, `12.3k tokens`, `1.2M tokens`.
32. **The header grows with its steps** (agreed 2026-11-19, T2 brief): T2 has Refresh only;
    Export, Delete and the inspector toggle come with T4 and T5. The tab title stays "Test
    chat" (a case title is content and tab titles reach the browser's history).
33. **`/chat/new` is its own route** (agreed 2026-11-19, T3 brief); the draft (`session_id`,
    tenant) lives in the chat page's memory, passed to the view as outlet context, never in
    the URL or location state. Without a draft it offers to start one.
34. **A turn is not cancelled by leaving its case** (agreed 2026-11-19, T3 brief): the cache
    updates run from the mutation's own options (they outlive the view); the alert, the
    text put back and the navigation of a new conversation run from `mutate`'s callbacks,
    only while the view is shown.
35. **The new conversation's tenant comes from `/admin/tenants`** (agreed 2026-11-19, T3
    brief): tenants with documents only; no free typing. The last one is remembered as a
    name in `localStorage` (`ayo.chat.last-tenant`).
36. **No trace chip yet** (agreed 2026-11-19, T3 brief): "Turn N" opens the trace in T4.
37. **T4 is split** (agreed 2026-11-23, T4 brief): T4a is the inspector's frame (column,
    toggle, drawer below 1024 px), State and Actions; T4b the Trace tab, case totals, chunk
    links and the "Turn N" chip. The inspector's hidden state and tab live in the chat
    page's memory (as decision 28); the drawer starts closed on each case.
38. **Resizable columns** (agreed 2026-11-23, after T4a: the inspector's content did not fit,
    and the user asked for the cases list too): both are resized by a handle on their inner
    edge, mouse and keyboard, with fixed limits and a share of the row; each width is kept in
    `localStorage` as a number only (the user's choice over memory only). The actions are
    cards instead of a table (the user's choice), so they fit any width.
39. **T5 is split** (agreed 2026-11-23, T5 brief): T5a is the Summary tab (structured summary
    from `get_case`, the AI summary and its billed-call dialog); T5b delete, export, the
    storage and axe tests, the README section and the final report.
40. **The summary model comes from `GET /admin/settings`** (agreed 2026-11-23, T5 brief: the
    user chose a backend step over naming it vaguely): a `copilot` section (`configured`,
    `model`, `summary_model` with `summary_model_source`, both prompt versions,
    `SUMMARY_MAX_TOKENS`; never the key), shown on the Settings page as a "Copilot" card.
    The schema keeps its name `IndexingSettings` and the nav its label. **Cached** (agreed
    the same day): the T5a dialog reads it from the `['settings']` query with its own
    `staleTime: Infinity` (it changes only with a restart), prefetched when the Summary tab
    opens; the Settings page keeps the default refresh (its document counts change).
41. **One pattern for both side panels** (agreed 2026-11-23 after the milestone, the user:
    the two collapse buttons were different and confusing; "mirrored rails" chosen from
    three mock-ups): each panel's toggle is an icon button at its inner top corner ("Hide
    cases" / "Hide inspector", `aria-expanded`, a tooltip); hidden, each leaves a rail on
    its page edge led by "Show cases" / "Show inspector"; the inspector rail has a button
    per tab and the API's overdue dot; narrow screens always show the inspector rail, which
    opens the drawer. The case header's "Inspector" button is gone.
42. **Fake vectors carry their own label** (agreed 2026-11-27, the user: "control del
    sellado" ranked the `gszeliga` README above the demo PRO-014 in an all-tenants search).
    The seed script embedded the demo documents with `FakeEmbedder` but stored the
    configured label `voyage-4/document/1024`, so search compared random vectors with real
    ones (on the dev branch, the demo chunks' mean similarity to their own siblings was
    -0.015, the README's 0.57). `embedder_descriptor` now takes the provider: `fake` gives
    `fake/document/<dimensions>` whatever the model; Voyage labels are unchanged (no
    reprocess of real documents). The seed script ingests with `embedding_provider="fake"`
    settings, so its label matches its vectors. The label still comes from the settings,
    not the embedder object (a per-embedder label would touch the protocol and every
    `current_configs` caller; not now). Option agreed: this (T6), then
    `--embedder voyage` on the seed script (T7, billed, opt-in).
43. **The pool checks connections before handing them out** (agreed 2026-11-27, the user:
    a docling upload against the Neon dev branch failed with 500, `SSL connection has been
    closed unexpectedly`, in `get_embed_signature`, after `discarding closed connection`).
    Neon closes idle connections; the pool had no `check`, so it handed one out dead.
    `open_pool` now passes `check=ConnectionPool.check_connection` (one round-trip per
    checkout) and `max_idle=240` s (below Neon's suspend). No retry of failed statements
    (unsafe inside a transaction); a connection that dies mid-request still fails it.

44. **`LLM_TEMPERATURE=default` leaves the temperature to the model** (T12, agreed
    2026-12-01; deviation from its brief, told to the user): the brief had an empty value
    meaning "not sent", but empty values count as unset here (`env_ignore_empty`), so it
    would silently mean 0.2. The word follows the CLI's `--reasoning-effort default`.

45. **The validation bar: one clear test and the user's agreement** (T19, the user chose
    option A on 2026-12-03). A test that switches the effect on or off, plus the user's
    agreement, validates the cause, even if short or single (one shift, one coil each).
    The user stating the cause counts as agreement. A remaining doubt is said once and
    goes into the cause's text as "pendiente de confirmar: ..."; the action phase turns
    it into a check with an owner and a date, and follow-up verifies it. Option B (keep
    the stricter bar: the reverse test, the pattern repeated) was not taken: it blocked
    cases in analyse five times with Haiku 5.5.

46. **A summary that hits its cap is refused, not stored** (T20, agreed 2026-12-03): any
    answer with `finish_reason=length` is `502 summary_truncated`, with or without text,
    and the previous summary stays. A summary cut mid-sentence that looks finished is worse
    than none; the billed text is lost (rare: a summary is ~300 tokens). Its own type, not
    in `LLM_FAILURES` (only this endpoint returns it). `SUMMARY_MAX_TOKENS` 800 -> 2048 (a
    cap, not a cost: only produced tokens are billed). No `SUMMARY_REASONING_EFFORT`: it
    needs a per-call reasoning effort in `LLMProvider` (an "Open items" entry).

47. **Prompt caching: two parts, markers for Anthropic only** (T22, agreed 2026-12-03).
    The system prompt is a `SystemPrompt` (a `str` with `cached` and `rest`): base, phase,
    guidance, glossary, date, calendar, then the record, the hop line, the knowledge and
    the style reminder. `cache_control: ephemeral` on the first part only for model ids
    starting `anthropic/` (`CACHE_MARKER_PREFIXES`); others get the one string as before,
    so the wire format of DeepSeek and Mistral calls is unchanged. `cached_tokens` in
    `Usage` and the `llm call:` line; not in the trace (no column; T23). A `str` subclass
    rather than a new parameter, so every caller and test that reads the prompt as text
    keeps working.

48. **The trace per model call** (T23, agreed 2026-12-03). One `calls` jsonb entry per
    call (phase, model, provider, latency, attempts, finish reason, prompt/cached/
    completion/reasoning tokens, cost, generation id, a tool call count: tool names stay
    in `tool_calls`, in the same order) and `embed_ms`/`search_ms` summed over the turn's
    searches (a failed embedding's time counts as embedding). `LLMUsage` keeps its one
    shape (decision 24): reasoning and cached tokens exist per call only. Split into T23a
    (store, API, transcript) and T23b (the Trace tab).

49. **A helping colleague's voice; documents named only when asked** (T24, agreed
    2026-12-06 after the user's manual run of `eval/scripts/cards-and-catalog.md` on
    `draft-15`: "robotic", "unfriendly", "distant", the action plan without context, the
    source documents in every answer "weird"). The copilot talks like an experienced
    colleague helping to solve the problem, not an auditor: it acknowledges what the user
    brings, explains why it asks or proposes, never scolds, and does not narrate the record
    or the phases. Length depends on the turn: about 60 words for a question, about 150 for
    a proposal (each item on its own line with what for and how); this partly reverses T13
    and T16's 60-word cap. Documents are used in its own words and named (by title, never
    by file) only when the user asks where something comes from or asks for material; the
    trace keeps what was retrieved. Actions: proposed from the most urgent to the deepest
    without labels, then built one at a time (agree, then owner and date). The cause is
    recorded only after the user's answer, never in the turn that asks (T19's agreement
    was skipped on `draft-15`). The user approved the target voice (a sample of the
    validation and action turn) before the change.
    **Sharpened by T27** (2026-12-10, `draft-21`): the closing reminder said "no nombres
    documentos si no te lo piden" and won over `base.md`; it now says to give the title,
    without offering it, when the user asks for material (a template, an example, a
    format) or where something comes from. Log in `plans/retrieval-progress.md`.

50. **A cause the user brings in understand is kept as a hypothesis** (T25, agreed
    2026-12-10 after the user's manual run of `eval/scripts/novice-supervisor.md` on
    `draft-17`, session `9cd857f0`, 2026-12-08). `understand.md` asked to note a proposed
    cause "para más adelante", but understand had no tool for it: the model said "lo
    guardamos" and the opinion ("es el material del proveedor nuevo") was lost; challenge
    never came back to it. `log_event` is now offered in understand with one type,
    `hypothesis`: recorded in that turn, with who says it, undiscussed; it moves no phase
    forward (understand still exits on the four facts, challenge on evidence). The case
    record already shows hypotheses in every phase. Chosen over a prompt-only fix (challenge
    finding the opinion in the history), which depends on the message window. Also:
    since is when the problem started, not when it was detected or returned; with only a
    detection date, ask, or propose "al menos desde ..." provisionally. Not changed: the
    hop to analyse on the first evidence (the exit rule, a product question; watch the
    next runs) and one-off slips (a hint at the phase names, "el raya"). `draft-18`.
    **Narrowed by T26** (2026-12-10, `draft-19`): only what the user presents as a cause of
    this problem is a hypothesis; another problem mentioned alongside (absences) is not
    recorded, not tied to this one, and goes to a separate case; never a hypothesis about
    a person or a group of people.
51. **A question only when it is needed; nothing taken as done that was not said** (T28,
    agreed 2026-12-10 after the user's rehearsal of `eval/scripts/demo.md` on `draft-21`,
    session `76f736ca`). Every reply ended with a question, the goodbye too ("¿Te cuadra
    que lo veamos el jueves?"), and the same unanswered question came back three turns
    running while the user asked for the 8D material. Causes: `base.md`'s "una sola
    pregunta cada vez", analyse's "una pregunta cada vez" and the style reminder's "Una
    sola pregunta", with nothing on when not to ask. Now: at most one question, and only
    when something is needed to move on and the user can answer it now; none on a goodbye
    ("mañana sigo", "te cuento", "gracias") or after a request already met; an unanswered
    question is not repeated (taken up again later at most once, in other words). A new
    red line: never take as done what the user has not said (a step such as containment,
    a fact, a result); ask if it matters. Seen: "ya tienes hecha... la contención (las
    piezas en stock apartadas)", never said. `draft-22`. The document names in the
    replies (file names as titles) are T29's, a separate step.

52. **Another problem set aside may come back as a process condition; no phase names**
    (T30, the user's choice of option b, 2026-12-10, after the second rehearsal on
    `draft-23`, session `b462dd77`). Amends decision 50's T26 narrowing: in understand,
    another problem is still not recorded nor tied to this one, but it is set aside "por
    ahora" without promising a separate case (turn 1 had promised one, then turn 10
    recorded it: inconsistent). In analyse, if the user comes back to it and it can
    explain this problem, it is recorded as a hypothesis phrased as a testable process
    condition (placement, training at the post, the inspection criterion per shift),
    never about people, with how to test it; otherwise the copilot says it is unrelated.
    Also: the copilot never names or lists its own phases (twice in turn 1: "cinco fases:
    entender, cuestionar..."); asked about a method, it explains the method. `draft-24`.

## Order of work (one commit per step, brief first, stop after each)
- [x] **C1** `case_id` in `POST /copilot/messages` and `GET /copilot/sessions/{session_id}`;
  this file; the spec saved untracked.
- [x] **C2** `GET /admin/cases` (`list_cases`): `tenant`, `phase`, `state=open|closed`, `q`
  (on `what`, never logged), `limit`/`offset` in the `Page` shape, newest update first.
  Rows: `case_id`, tenant, `title`, phase, turns, pending and overdue action counts,
  `created_at`/`updated_at`/`closed_at`, `web_session_id` (null for other channels).
- [x] **C3** The trace records the target of `propose_transition` (decision 6), and the
  missing item codes on `criteria_not_met` (agreed in the C3 brief).
- [x] **C4** `GET /admin/cases/{case_id}` (`get_case`): header, facts, events, actions
  (API `overdue`); `404 case_not_found`. No messages or traces (decision 10).
- [x] **C5** `GET /admin/cases/{case_id}/turns` (`list_case_turns`): oldest first,
  `limit`/`offset` (decision 13); each turn its user message, reply (both with `turn`)
  and trace (phases, tool calls with outcome, target and missing codes, model, tokens,
  cost, calls, latency, capped, retrieval error, chunks with `chunk_id`, `doc_id`,
  document title, similarity; `document_deleted` when gone). No chunk text, no tool
  arguments.
- [x] **C6** `DELETE /admin/cases/{case_id}` (`delete_case`): `204`, `404 case_not_found`.
- [x] **C7** Migration 0004 (`case_summaries`), repository, `summary` + `stale` in
  `get_case`; no LLM.
- [x] **C8** `POST /admin/cases/{case_id}/summary` (`generate_case_summary`): draft summary
  prompt (Spanish, for review), one LLM call, store and return; LLM errors as in
  `/copilot`; fake-provider tests only.
- [x] **T0** Clickable prototype of `/chat` on the U1 Artifact (decision 18), approved.
- [x] **C9** `chunk_index` on each retrieved chunk in `list_case_turns` (null when no
  longer stored; decision 23). Split from C10 at its brief (agreed 2026-11-17).
- [x] **C10** One usage shape (`LLMUsage`, decision 24 as revised): `trace.usage`,
  `summary.usage` and the case's `usage` (turns plus summary) in `get_case`.
- [x] **T1** Route `/chat` and `/chat/:caseId`, nav, cases list (filters, load more,
  collapse), empty state.
  Also (agreed 2026-11-17): `LLMUsage.cost` reads "US dollars (OpenRouter credits, which
  are dollar-denominated; the fee on buying credits is not included)" instead of "about
  USD" (OpenRouter's docs: `cost` is in credits, whose base currency is US dollars; the
  5.5% fee is charged on buying credits, not per call), with `docs/copilot.md`,
  `docs/openapi.json` and `schema.d.ts`.
- [x] **T2** A case read-only: header, phase stepper, turns paged back, safe Markdown, phase
  markers, Copy, read-only and 404 states.
- [x] **T3** Sending: new conversation (tenant, in-memory `session_id`), resume, in-flight
  state, errors by status with the text kept, refetch after a turn.
- [x] **T4a** Inspector: the column, hide, drawer, State, Actions (decision 37).
- [x] **T4b** Trace tab (with case totals and chunk links), the "Turn N" chip.
- [x] **Side step** The summary model in `GET /admin/settings` (decision 40).
- [x] **T5a** Summary tab: structured summary, AI summary and generation (decision 39).
- [x] **T5b** Delete, export, the browser-storage and axe tests, README section, final
  report.

## Final report (2026-11-23)

**Done.** The test chat and case inspector at `/chat` in the admin UI, and the API it needs.
- **Cases API** (C1-C10): `case_id` on the copilot endpoints; `GET /admin/cases` (filters,
  pages), `GET /admin/cases/{case_id}` (facts, annotations, actions with the API's
  `overdue`, the stored AI summary with `stale`, usage), `GET .../turns` (oldest first,
  paged by offset; each turn its messages and a content-free trace with chunk links
  resolved at read time), `DELETE` (cascade), `POST .../summary` (the only billed admin
  path; migration 0004 `case_summaries`), one usage shape (`LLMUsage`) throughout.
- **The chat** (T1-T3): the cases list (search kept out of the URL, tenant, phase, state,
  Load more, a collapsible rail), a case read-only with paging back and safe Markdown, the
  phase stepper and markers, sending with an in-flight state, errors by status with the
  text kept, new conversations with an in-memory session id.
- **The inspector** (T4a, T4b, T5a): State, Actions (cards), Trace (case totals, entries
  with tool calls, retrieved documents linking to their chunk and back, the "Turn N ·
  trace" chip), Summary (structured from the record; the AI summary behind a billed-call
  dialog naming the model from `GET /admin/settings`, cached); hideable, a drawer below
  1024 px, resizable like the cases list (widths kept as numbers).
- **Export and delete** (T5b): Markdown or JSON with every turn, made in the browser; a
  delete that says what goes.
- **Side steps:** query strings out of the access log; the schema revision logged at
  startup; the demo seed script (`scripts/seed_demo_cases.py`, seeded on the Neon dev
  branch); the copilot's models in `GET /admin/settings` with a Settings card.

**How.** Hand-written SQL in repeatable-read, read-only snapshots for every read; content
never logged (cases, queries, summaries); the UI built only on the generated types (no mock
layer, decision 1); TanStack Query caches per case, mutations for every billed or
destructive call (never retried), cache updates in the mutations' own options so they
survive leaving a view. Browser storage holds only the last tenant's name and two widths
(tested over a whole session).

**Tests.** UI: 488 (Vitest, Testing Library, MSW, axe on the chat page, its tabs and
dialogs). Backend: the cases API, the summary and the settings section covered in
`tests/api/` with every documented status triggered in the contract tests (1117 passed in
the suites run at the settings step). No real model or embedding call was made by any step
of this milestone. Bundle: main 127 KB gzipped (was 141 at the UI report, now with Vite's
current split), the chat's case view 11 KB and its page 4 KB, loaded on demand.

**Agreed deviations from the spec** are the decisions above (1-40); the main ones: no mock
layer and the backend first (1), names from the code (2), turns paged apart from the case
(10, 13), the stored AI summary with `stale` (8, 16) instead of an unsaved one, no e2e test
(9), the prototype first (18), chunk links with `chunk_index` resolved at read time (23),
one usage shape (24), the splits of T4 and T5 (37, 39), resizable columns (38), the summary
model from the settings (40).

**Not checked in a real browser by me.** Every UI step was verified only through jsdom
tests: layout, the resize handles, the drawer, scrolling to a chunk or a trace, the
download itself, and the look in dark mode need a manual pass (the demo cases cover each
state). The summary prompt has never run against a real model.

## Open items
- **Future milestone, not in these steps: tenant-bound keys** (raised 2026-11-17). Each
  `/copilot` key is tied to a fixed tenant; retrieval then searches that tenant's
  knowledge base together with AYO's shared one (`ayo`). `/admin` stays cross-tenant
  (decision 12). When it lands, the turn page's document lookups (titles,
  `document_deleted`, `chunk_index`: `document_titles` and `chunk_indexes`, both filtered by
  the case's tenant) must include `ayo` too, or its documents read as deleted (noted in C9).
- **Side panels made consistent** (decision 41, after the report): done 2026-11-23.
- **A manual pass in a browser** over the whole chat, on the demo cases (see the final
  report): nothing of the UI was checked outside tests.
- **Dev branch reseeded with Voyage** (2026-11-27, the user's OK): `--reset --yes` (5 demo
  cases, 24 turns, 2 documents), then `--embedder voyage` (3 calls). Demo chunks' mean
  similarity to their siblings 0.74 (was -0.015); the user confirmed the search. Done.
- **The seeded demo case's `retrieval_error`** (was `"timeout"` on the dev branch): the
  2026-11-27 reseed wrote `embedding_failed`. Done.
- **The summary prompt (`prompts/summary.md`) is a draft** for the user (and AYO) to
  review; no real model has run it yet. A manual try is billed: ask first.
- Migrations 0003 and 0004 are on the Neon dev branch (applied by the user, reported
  2026-11-19).
- **Findings of a manual conversation (2026-12-01, tenant `ayo`, dev branch, `draft-1`)**,
  a leaking-bags case taken from understand to action. Not fixed (T9 fixed the fifth):
  1. "El lunes" became 2026-11-28 (a Saturday; it was the 30th) although the prompt has
     today's date and weekday. The user's correction was applied. Options: the last seven
     dates with weekdays in `date_line`, or a rule to confirm a resolved date.
  2. In challenge, with two evidence events recorded, the model did not propose analyse;
     the user had to ask.
  3. Turn 1 recorded no fact although the message held what, where and since (caught up
     in turn 2).
  4. Retrieval runs only in analyse (`RETRIEVAL_PHASES` default): nothing is retrieved in
     understand, challenge or action. A product question; the user's `.env` has a
     commented `RETRIEVAL_PHASES=challenge,analyse,action` to try it.
  5. In action the model asked an open question instead of suggesting actions (T9).
  T10 addresses 2 (and 3 below).
  Also seen: the code's transition guard was never exercised live (the model refused to
  skip on its own); analyse retrieved general method documents (similarity ~0.6).
- **Second manual conversation (2026-12-01, `draft-2`)**, a user who does not know what to
  do (OEE of press 2 at 68%, no standard, a vague start date). Stopped after 8 turns in
  understand, USD ~0.001: only `since` was recorded (again "el lunes" -> 2026-11-28, a
  Saturday: finding 1 reproduced, for T11); `what` and `where` never recorded although
  said clearly; the standard was asked four times, then who might know it, with no way
  forward; "¿es bueno o malo?" and "¿podemos avanzar?" went unanswered (it did explain
  OEE when asked directly). No transition was proposed, so the guard is still untested
  live. T10 addresses all but the date; T11 the date.
- **Trying a stronger model (2026-12-01).** Three prompt revisions did not make Mistral Small
  3.2 record facts or resolve "el lunes" (`draft-4` run: nothing recorded in 4 turns, the
  date ignored). The user set `LLM_MODEL=anthropic/claude-haiku-5.5` in `.env`; every call
  failed (404, no endpoint accepts `temperature`), hence T12. Next: rerun the persona with
  `LLM_TEMPERATURE=default` (billed, the user's call).
- **The Haiku run (2026-12-01, `anthropic/claude-haiku-5.5`, `draft-4`, 9 turns, USD
  0.0072)**: `since` right (2026-11-30: T11 works), the standard provisional and labelled
  as T10 asks; but `where` never recorded ("prensa 2" folded into `what`, which also
  repeated the standard), nothing recorded in turns 1-5, no transition proposed (the guard
  still untested live), replies of 250-1,100 output tokens. T13 addresses where, what and
  length.
- **The Haiku `draft-5` run (2026-12-01, case `7e0e5d9a…`)**: understand passed cleanly in
  8 turns (all four facts in their fields, the standard provisional without a figure,
  "el jueves" -> 2026-12-03; `propose_transition` accepted). Challenge: opinions recorded
  as hypotheses, counted data as evidence, analyse proposed on its own, 5 chunks retrieved
  after the hop (three from one "Problem Solving" document). Findings: (1) the operator
  remark recorded as a hypothesis about a person; (2) the evidence recorded twice across
  the hop (#210, #212); (3) one `log_event` rejected with `invalid_arguments` after the hop,
  cause unknown (the trace holds only the code; guess: `content` over 1,000 characters);
  (4) replies still 190-2,300 output tokens, USD 0.0114 for 10 turns; (5) the guard still
  untested live. T14 addresses 1-2; T15 proposed for 3. Also open: a provisional standard
  without a figure could prompt for an approximate one.
- **Where a Haiku turn's output tokens go (2026-12-01, turn 11 of `7e0e5d9a…`, from the
  `llm call:` log lines)**: call 1 620 completion tokens, 321 of them reasoning (Haiku 5.5
  reasons by default with `reasoning` unset), the rest two `log_event` calls; call 2 the
  reply, 162 tokens. Replies of that case average 444 characters (max 850). Reasoning
  tokens are only in the logs: a `turn_traces` column would need a migration, API and UI
  changes (not done). Experiment offered: `LLM_REASONING_EFFORT=none` (no code).
- **The `draft-7` run (2026-12-01, case `f76b0b5b…`, 9 turns, USD 0.013, stopped in
  analyse)**: `where` in turn 1, `since` and "ayer por la tarde" -> 2026-11-30, the
  standard provisional (no figure again), the operator remark recorded as process
  conditions, nothing duplicated across the hop. But "muchas paradas cortas" was recorded
  as evidence ("sin cifras todavía"), so the case moved to analyse before any data; and
  after a conclusive A/B test the conclusion stayed a hypothesis asking for more data, so
  no `validated_cause` and no action phase. One `log_event` retried after `invalid_json`.
  Replies 240-480 characters (800 in the hop turn): T16 changed little. T17 addresses the
  two judgement errors.
- **The R3 comparison runs (2026-12-01, Haiku 5.5, `draft-9`, cases `d49f15af…` and
  `54423e03…`)**, outside retrieval (that part is in `plans/retrieval-progress.md`):
  1. **The doubled reply (T18, done).** Haiku sometimes writes the reply alongside its
     tool calls and again after the results; `compose_reply` joins every call's text, so
     the user reads it twice: word for word in one turn, reworded in two others (one even
     says "no lo he duplicado" after saying it recorded it). Dropping exact duplicates
     would not be enough; proposed: the last call's text is the reply, earlier texts only
     when it has none.
  2. **The validation bar (proposed T19).** In both runs, after the old-coil test (2 jams
     against 18) and the measurement, Haiku refused to validate (different shifts, one
     coil each) and asked for the reverse test, against T17's "no pidas más datos". It
     validated, asked for agreement and moved to action (three candidate actions, T9)
     once the persona reported the jams coming back. Options for the user: one clear test
     plus agreement suffices, doubts become a check in action; or keep the stricter bar.
     The validated cause then said "en el mismo turno", which it was not.
  3. Two `invalid_json` tool calls in one run, both recovered by the retry; 550-1,840
     output tokens a turn for replies of 60-100 words (mostly reasoning).
- **The summary with Haiku fails (2026-12-01, case `54423e03…`, proposed T20).** Haiku
  reasoned for the whole `SUMMARY_MAX_TOKENS` (800: `reasoning_tokens=800`,
  `finish_reason=length`), wrote nothing: `empty_summary`, 502, USD 0.0009. The first
  summary against a real model. The user set `SUMMARY_MODEL` to Mistral Small 3.2 in
  `.env` (no reasoning). It works: case `9b99048d…`, 2,481 tokens, a 1,095-character
  summary (the user: "mistral works"), so `summary.md` has now run against a real model. T20: report `summary_truncated` when the
  cap is hit without text (the UI can then say to raise `SUMMARY_MAX_TOKENS`); maybe a
  `SUMMARY_REASONING_EFFORT` (today `LLM_REASONING_EFFORT` covers both).
- **The hop guard's first live refusal, leaked (2026-12-01, case `9b99048d…`, turn 1,
  proposed T21).** With the whole problem in one message, Haiku recorded the four facts,
  moved to challenge, logged the 68% OEE as evidence and "muchas paradas cortas" as a
  hypothesis, then proposed analyse: refused (`phase_hop_limit`, as designed). The reply
  told the user "El paso a análisis no se ha podido hacer en este turno; lo intentaremos
  en el siguiente mensaje". T21: a line in the base prompt (a refused transition is the
  engine's business, never mention it; carry on in the current phase). The guard itself
  worked.
- **T18 checked live** (same case, 7 turns): no doubled reply.
- **The validation bar, a third time** (same case, turn 7): 12 jams against 2 in "the
  same shift" was not enough; Haiku asked to see the pattern repeat. (The script's
  wording also confused which 18 stops were meant.)
- **Prompt caching (proposed T22, 2026-12-01).** No call is cached today: Anthropic models
  through OpenRouter need explicit `cache_control` markers and we send none. Haiku 5.5:
  minimum prefix 512 tokens, reads ~0.1x input, writes 1.25x, 5-minute TTL refreshed on
  each hit. The system prompt's order (base, phase, search guidance, date, calendar, case
  record, `<referencia>`, glossary, style reminder) caches at most up to the case record,
  which changes on most calls; the static glossary sits after it. T22: (1) move the
  glossary before the date line, so the stable block is base, phase, guidance, glossary,
  date, calendar, and the tail is the case record, `<referencia>` and the style reminder
  (still last, T16); (2) `build_system_prompt` returns the two parts and the OpenRouter
  serializer marks the stable one `cache_control: {type: "ephemeral"}` (other models
  ignore it); (3) cached tokens (`prompt_tokens_details.cached_tokens`) in `Usage`, the
  `llm call:` line and probably the trace, so the effect can be seen. A `PROMPTS_VERSION`
  bump (the order changes). Estimate from case `9b99048d…` (input ~63% of the cost):
  ~30-40% off input, ~20-25% off the total, lower time to first token. Then one billed
  persona run (the user's call) comparing caching and `LLM_REASONING_EFFORT=low`
  (reasoning is most of the output, which costs 5x input).
- **A slow query embedding**: the same turn logged `embed_ms=5687` (Voyage, the free tier's
  rate limiter or a slow answer), almost half of a 12 s turn. Not looked into.
- **A clearer error for OpenRouter's 404** (no endpoint for the parameters): it is
  `llm_error`, `reason=http_404` now. A dedicated reason would read OpenRouter's error
  text, which is no stable contract; not done (T12).
- A proxy or platform in front of the service (deployment, D1) keeps its own access log:
  it must not record query strings either (`docs/operations.md`, "Logs").

- **A summary reasoning setting (from T20, 2026-12-03).** `SUMMARY_REASONING_EFFORT`
  would let a reasoning model write summaries with less reasoning; it needs a per-call
  `reasoning_effort` in `LLMProvider.complete` (today fixed when the provider is built),
  so the fake provider, OpenRouter and the check change too. Not needed while
  `SUMMARY_MODEL` is Mistral Small 3.2 (no reasoning).

## Progress log
- **C1 (2026-11-16).** `schemas.py`: `case_id` (UUID, `CASE_ID_EXAMPLE`) in
  `CopilotMessageResponse` (after `session_id`, also in its object example) and
  `CopilotSession` (from `SessionView.problem_id`); `WebAdapter.deliver` passes
  `TurnResult.problem_id`. Additive: no field changed or removed. `docs/copilot.md`
  explains case vs session. `docs/openapi.json` and `ui/src/api/schema.d.ts` regenerated.
  Tests (`tests/api/test_copilot.py`): the first and second message and the session view
  return the same `case_id`, equal to the stored link's `problem_id`; the session view's
  key set includes it. The contract tests validate the new field against the schema.
- **C2 (2026-11-16).** `GET /admin/cases` (`list_cases`, tag `cases`) in the new
  `routers/cases.py` (prefix `/admin/cases`, admin key; the shared 401 response is now
  `admin.UNAUTHORIZED_RESPONSE`). `cases.read_case_page` (repeatable read, read only) over
  `db/conversations.list_cases` (`CaseRow`: count and page in two statements; turns from
  `turn_traces`, pending and overdue counts and the earliest web link by subqueries; order
  `updated_at desc, id`). `dependencies.get_today` (today in `APP_TIMEZONE`, overridden in
  tests). `schemas`: `case_title` (whitespace collapsed, 80 characters with `…`, None when
  blank), `CaseListItem`, `CasePage`. README table, `docs/copilot.md` "Inspecting cases",
  OpenAPI tag, `docs/openapi.json` and `schema.d.ts`. Tests: `tests/api/test_cases.py` (18:
  empty, every row field, title cut and null, another channel or no link, closed time,
  order with ties, pagination, each filter and combinations, `%` and `_` literal, a case
  opened through `/copilot`, seven 422s, `q` absent from the app's logs); contract cases
  for 200 (empty, items, closed), 401 and 422. Found: the access log records query strings
  (open item). Full suite green (1408 passed), `pnpm check` green.
- **Side step (2026-11-16), not a C step, agreed with the user after C2.** The access log
  drops query strings: `access_log.DropQueryString` cuts the path of uvicorn's access
  record (`client, method, path, version, status`) at `?` and passes any other record
  shape unchanged; `uvicorn_log_config()` is a copy of uvicorn's `LOGGING_CONFIG` with the
  filter on the access handler only; `main()` passes it as `log_config`. Covers
  `/admin/documents?q=` too. Docs: `docs/operations.md` "Logs" (and a proxy must not log
  them either), `docs/copilot.md`, the `q` description, CLAUDE.md safety rule. Tests:
  `tests/unit/test_access_log.py` (12: paths with and without a query, other record shapes,
  the config and uvicorn's default untouched, `main()` passing it, and a subprocess that
  applies the config and writes an access line without the query; checked by hand that
  uvicorn's default config does log it).
- **C3 (2026-11-16).** `tools.ToolOutcome` gains `target` and `missing`, set by
  `_propose_transition` once its arguments are valid (accepted: the new phase;
  `criteria_not_met`: the target and the `missing_for` codes; `phase_hop_limit` and
  `transition_not_allowed`: the target); `invalid_json`, `invalid_arguments`,
  `tool_not_offered` and every other tool have none. `db.ToolCallTrace` gains the same
  fields with `as_json` (the keys only when there is a target) and `from_json` (older rows
  read as None and `()`; a stored target that is not a phase reads as None). The engine
  passes them into the trace; the `/copilot` `tools_used` is unchanged. The transcript
  shows `propose_transition → analyse refused (criteria_not_met: evidence)`. The free-text
  `reasoning` is still never stored. No migration. `docs/copilot.md` ("The turn trace").
  Tests: tools (each outcome, invalid and unparsable proposals, other tools), store (round
  trip, an old-shape row and an unknown target), engine (a refused then an accepted
  proposal in one turn, reasoning absent from the trace), transcript (five renderings),
  the transcript API test with the real codes, the golden path's stored refusal. Full suite
  green (1434 passed).
- **C4 (2026-11-17).** `GET /admin/cases/{case_id}` (`get_case`) in `routers/cases.py`:
  `200`, `401`, `404 case_not_found`, `422` (`uuid_parsing`). `db/conversations.py`: the
  listing's select is shared (`_CASE_ROW_SELECT`) and `get_case_row` reads one case with
  the same turn count and web link. `cases.read_case_detail` (repeatable read, read only):
  the row, the case (facts, version), the annotations and the actions with `overdue`.
  `schemas.CaseDetail`; the session view's event and action models are reused through
  `CopilotSessionEvent.from_event` and `CopilotSessionAction.from_item`
  (`CopilotSession.from_view` now uses them too). No messages or traces (decision 10). README
  table, `docs/copilot.md`, `docs/openapi.json`, `schema.d.ts`. Tests
  (`tests/api/test_cases.py`, 9): every field with a fixed `today` (overdue, due today,
  done), annotations only and in order, no messages or traces in the body, a closed case
  from another channel, a case left by a failed first message, equality with the session
  view after a real `/copilot` turn that records `what`, 404, 422, 401, no content in the
  app's logs. Contract cases for 200 (open, closed), 401, 404 and 422;
  `test_admin_auth.py` gets a `case_id` path value. Full suite green (1451 passed).
- **C5 (2026-11-17).** `GET /admin/cases/{case_id}/turns` (`list_case_turns`) in
  `routers/cases.py`: `limit` 1-50 (default 20), `offset`; `200` (empty with no turns or
  past the end), `401`, `404 case_not_found`, `422`. The 404 and malformed-id examples are
  shared with `get_case`. `db/conversations.py`: the trace select and row mapping are
  shared (`_TRACE_SELECT`, `_stored_trace`) by `list_traces` and the new
  `list_trace_page`; `list_turn_messages` numbers messages per role with `row_number()`
  (n-th user message and n-th reply = turn n) for the page's turn range;
  `document_titles(tenant, doc_ids)`. `cases.read_case_turns` (repeatable read, read only):
  the case, the count, the page of traces, their messages and one title lookup;
  `MissingTurnMessage` when a turn lacks a message (decision 14). `schemas`:
  `CaseTurnMessage`, `CaseToolCall`, `CaseRetrievedChunk`, `CaseTrace`, `CaseTurn`,
  `CaseTurnPage`. README table, `docs/copilot.md`, `docs/openapi.json`, `schema.d.ts`.
  Tests (`tests/api/test_cases.py`, 15): every field of a turn (a log_event, a refused and
  an accepted proposal with target and missing codes, tokens, cost, capped, retrieval
  error), an old trace row, pairing with annotations in between, paging back from the
  latest in pages of 2 and past the end, a new turn not moving page 1, an empty case,
  retrieved documents (kept, deleted, untitled, another tenant's), two real `/copilot`
  turns, 404, four 422s, 401, no content in the logs, and the missing-message error.
  Contract cases for 200 (items, empty), 401, 404 and 422 (id, limit).
- **C6 (2026-11-17).** `DELETE /admin/cases/{case_id}` (`delete_case`) in
  `routers/cases.py`: `204`, `401`, `404 case_not_found`, `422`. One statement
  (`db.delete_case`: `delete ... returning` the tenant and turn count); the cascade of
  migration 0003 removes events, actions, links and traces. `cases.delete_case` owns the
  transaction; the router logs `case deleted case_id=... tenant=... turns=N` (the
  document deletion's precedent). README table, `docs/copilot.md`, `docs/openapi.json`,
  `schema.d.ts`. Tests (`tests/api/test_cases.py`, 7): every dependent row gone (counted in
  SQL) and another case untouched, then 404 from `get_case` and the turns and gone from the
  list; a second delete 404; a closed case from another channel; 422 and 401 deleting
  nothing; the log line without content; the old `session_id` opening a new case at turn
  1; a turn whose case is deleted mid-call answering `409 case_changed` with no rows left
  (decision 15). Contract cases for 204, 401, 404 and 422.
- **C7 (2026-11-17).** Migration `0004_case_summaries` (table above, decision 16; named
  check `source_version >= 0`; downgrade drops it). `db/conversations.py`:
  `SummaryRecord` (content out of `repr`), `StoredSummary`, `get_case_summary`,
  `upsert_case_summary` (`on conflict ... do update ... where source_version <=
  excluded`, returns whether it was stored; no caller until C8). `read_case_detail` reads
  the summary in the same snapshot; `schemas.CaseSummary` and `CaseDetail.summary`
  (nullable, field examples only). The test truncation includes `case_summaries`.
  `docs/copilot.md`, README table, `docs/openapi.json`, `schema.d.ts`, CLAUDE.md layout.
  Tests: migrations (4: table, unique per case, foreign key and check, cascade, downgrade
  to 0003 keeping cases), `tests/integration/test_case_summaries.py` (8: none, round trip,
  null tokens and cost, same or newer version replaces, older ignored, the case's version
  and `updated_at` untouched, cascade, no content in `repr`), API (4: null, current with
  every field, stale after a real `/copilot` turn, no content in logs; the C6 delete test
  now counts the summary too), a contract case for 200 with a summary. Applied to local
  test databases only, not Neon.
- **C8 (2026-11-17).** `POST /admin/cases/{case_id}/summary` (`generate_case_summary`):
  `200`, `401`, `404 case_not_found` (also deleted during the call), `409 case_empty`,
  `422`, `502 llm_*`, `503 llm_not_configured`. `conversation/summary.py`:
  `conversation_block`, `build_summary_prompt` (summary.md, date, phase, `case_record`,
  the messages), `generate_summary` (one call, no tools, `EmptySummary(LLMError)` for no
  text, the stored model: reported, else requested, else `LLM_MODEL`). `context.py`:
  `CONVERSATION_TAG` joins the neutralized tags. `prompts/summary.md` (draft, Spanish, no
  placeholders) is loaded by `load_prompts` (`PromptSet.summary`, `file_count` 8, in the
  hash). `cases.read_summary_input` (one snapshot: case, turns, annotations, actions, the
  latest messages and how many were left out) and `cases.store_summary` (`for key share`
  on the case so a delete waits, upsert, read back, current version; None when deleted).
  `errors.py` now holds `LLM_FAILURES`, `llm_failure` and `llm_failure_examples`, used by
  both routers (the 503 example's summary text changed). Four `SUMMARY_*` settings (also in `.env.example`).
  README table, `docs/copilot.md` (generation, prompt files), `docs/configuration.md`,
  `docs/openapi.json`, `schema.d.ts`, CLAUDE.md. Tests: `tests/unit/test_case_summary.py`
  (9: prompt parts and order, omitted note, tags neutralized, the call's arguments, the
  stored model, empty text); prompt files (summary required, no placeholders, stray `$`,
  in the hash, the draft note); API (15: generated, stored with every column and shown;
  the case untouched; regenerating clears stale; a newer summary kept; deleted mid-call
  404; unknown 404 and empty 409 without a call; a closed case; six model failures and an
  empty answer storing nothing and keeping the old summary; 503 without a key; 422 and
  401 without a call; the message window; no content in logs). The cases test client now
  sets `openrouter_api_key=None`. Contract cases for every status. No real model call.
- **T0 (2026-11-17).** Clickable prototype, approved by the user. Added to the U1 Artifact
  (https://claude.ai/artifact/We1nZk6KWUYCXvHJvGwoZt, **version 16**; version 17 trims the
  totals card for C10; artboard
  `project/Main.dc.html`; `startScreen` can be `chat`). Mock data only, shaped like
  `CaseListItem`, `CaseDetail`, `CaseTurn` and `CopilotMessageResponse`; a scripted
  stand-in for the engine moves a case through the phases; no model is called. Six Spanish
  cases: acme in Analyse with 9 turns (refusals, a retrieval failure, a deleted document, a
  discarded hypothesis), planta-norte in Action (an overdue action, a stale summary),
  planta-sur closed (a current summary), acme from another channel (read-only, a capped
  turn), an untitled first turn, and an empty case (`409 case_empty`). The Prototype menu
  adds 503 and a network failure, a narrow-screen toggle and a reset. Pages are 4 turns and
  4 cases to show paging; the app uses 20. What the design settles (decisions 19-25):
  - Three columns: cases (filters: title search kept out of the URL, tenant, phase,
    open/closed; rows with title or "Untitled case", phase badge, tenant, turns, pending,
    overdue badge, "Other channel", relative update; Load more; collapsible to a rail),
    the chat, and the inspector (State, Actions, Trace, Summary; hideable; a drawer when
    narrow).
  - Chat header: title, tenant, turns, cost and tokens, Refresh, Export, Delete, Inspector;
    a phase stepper (numbers, a check for done ones, the current one filled, text for
    screen readers). The log (`role="log"`): "Load earlier turns", "Start of the
    conversation", user bubbles, replies rendered from Markdown as text, "Moved to Analyse
    (from Challenge)" markers, a "Turn N · trace" chip that opens and outlines that trace,
    Copy. While sending: the message as a "Sending…" bubble, a typing indicator, the input
    disabled. Errors in an alert above the input, the text back in it: 409 with Reload
    case, 422, 502 and network with Send again, 503; 401 goes to the connect screen.
  - Trace entries, newest first: phases, tool calls (accepted or refused transitions with
    target and codes), retrieved documents with similarity and links (decision 23), model,
    prompts version, calls, tokens, cost, latency; badges for capped, retrieval failed and
    refused. A note on what is never shown (chunk text, tool arguments, reasoning).
  - Summary tab: the structured summary (from the case record, no model call) and the AI
    summary (stale notice, model, time, version; Generate or Regenerate behind the billed
    call dialog; skeleton while waiting; 409, 502, 503 and network errors keep the old one).
  - Dialogs: new conversation (tenant select, the last one remembered as a name only; the
    case exists after the first reply), delete (permanent, what goes with it, and that the
    next message starts a new case), export (Markdown or JSON preview, Download).
- **C9 (2026-11-17).** `CaseRetrievedChunk.chunk_index` (int >= 0 or null) in
  `list_case_turns`. `db/conversations.chunk_indexes(conn, tenant, chunk_ids)`: one select
  joining `chunks` to `documents` by chunk id and tenant, `chunk_id` -> (`doc_id`,
  `chunk_index`); `cases.read_case_turns` calls it in the same snapshot as the titles
  (`CaseTurns.chunk_indexes`); `CaseTurn.build` sets the index only when the stored chunk's
  `doc_id` is the one the trace recorded. Looked up when read, never stored: chunk ids are
  random and replaced on every reprocess or replace, so an id is either the same chunk or
  gone. Same tenant filter as the titles (the `ayo` caveat went into the tenant-bound keys
  open item). No migration, no new log line, no chunk text. `docs/copilot.md`,
  `docs/openapi.json`, `schema.d.ts`. Tests (`tests/api/test_cases.py`, 4 new plus the
  existing retrieval test with the field): real chunk ids give their indexes (out of order,
  repeated), a forced reprocess gives null with the document still there and titled, a
  deleted document gives null and `document_deleted`, a chunk recorded under another
  `doc_id` and another tenant's chunk give null. Full suite green (1555 passed), `pnpm
  check` green.
- **C10 (2026-11-17).** Simplified at its brief (the user asked to stop reinventing token
  and cost reporting; decision 24 rewritten). `schemas.LLMUsage` (`llm_calls`,
  `prompt_tokens`, `completion_tokens`, `total_tokens`, `cost`; `ge=0`, null when not
  reported) with `from_trace`, `from_summary` (one call, prompt and completion null) and
  `from_case`. `CaseTrace` loses its five flat fields for `usage` (a breaking change to
  `list_case_turns`, taken now while nothing consumes it); `CaseSummary.usage`;
  `CaseDetail.usage`. `db/conversations.case_usage`: one statement, the case's
  `turn_traces` and its `case_summaries` row (as one call) in a `union all`, summed (SQL's
  `sum` skips nulls); returns `CaseUsage` (calls plus `llm/types.Usage`).
  `cases.read_case_detail` reads it in the same snapshot. Stored columns, the transcript
  CLI and logging untouched; no migration. `docs/copilot.md` ("Usage"), README table,
  `docs/openapi.json`, `schema.d.ts`. Tests: API (5 new: no turns, turns with mixed
  reporting and another case ignored, the summary added, a summary that reported nothing
  adds only its call, a real `/copilot` turn equal to its trace; the detail, turn and
  summary tests read the new shape), unit (`tests/unit/test_schemas.py`, the three
  constructors). The prototype's "Case totals" card trimmed to match (version 17). Full
  suite green (1563 passed), `pnpm check` green.
- **T1 (2026-11-19).** Routes `/chat` and `/chat/:caseId` (`paths.ts`, `chatCasePath`): a
  lazy layout route, `ChatPage`, with the case routes inside (`NoCaseSelected`; `CaseView`
  is a placeholder until T2) behind their own `Suspense`. `AppShell`: "Test chat" first as
  an accent pill (`MessagesSquare`), a divider, then a "Knowledge" group (Documents,
  Search, Indexing settings); on `/chat*` the shell fills the window without the width
  limit. `src/chat/`: `queries.ts` (`CaseFilters`, `toQuery`, `useCases` as an infinite
  query of 20 per page, `flattenCases` keeping a case once when an update moves it between
  pages), `CaseFiltersBar` (search, max 200 as the API; tenant from `/admin/tenants` plus
  the selected one; phase; All/Open/Closed as `aria-pressed` buttons), `CaseRow` (title or
  "Untitled case", phase badge, tenant, turns, pending, overdue badge from the API value,
  "Other channel", relative update with the UTC time as tooltip; `aria-current` when
  selected), `CasesList` (loading, error with Retry, "No conversations yet", "No cases
  match" with Clear filters, Load more and its error) and `CasesRail` (Show cases, count),
  `phases.ts`. Decisions 26-28. The `cost` wording (US dollars, credits, fee not included)
  in `schemas.py`, `llm/types.py`, `docs/copilot.md`, `docs/openapi.json`, `schema.d.ts`.
  `ui/README.md` (Test chat section, routes, layout), CLAUDE.md. Tests
  (`src/chat/ChatPage.test.tsx`, 15): nav order, group and active pill; landing still on
  Documents; a case link through the connect screen; every row field; the overdue badge
  not recomputed; selecting a row; each filter and combinations; the search debounced,
  trimmed and not in the URL; Load more and its end; a case on two pages listed once;
  empty and no-match states; a failed load and Retry; collapse to the rail and back with
  the filters kept and no refetch; switching cases keeping the loaded pages. `paths.test.ts`
  covers the new routes. Not checked in a real browser against the API. Full suite green
  (1563 passed), `pnpm check` green (374 tests).
- **Side step (2026-11-19), not a T step, agreed with the user after T1.** Startup logs the
  database's schema revision: `db/schema.py` holds `SCHEMA_REVISIONS` (`0001`-`0004`, the
  last one the head the code expects; listed in code because `migrations/` is not part of
  the package), `read_schema_revision` (`to_regclass` first, so no table is None, not an
  error; an empty table is None; several rows joined with `+`) and `describe_schema`
  (INFO current; WARNING outdated, unknown to this code, or none recorded, the first and
  last with `uv run alembic upgrade head`). `app._log_schema_revision` runs after the pool
  opens, before the dimension check. Warnings only: the app still starts (refusing can
  wait for D1). Not in `/admin/health` (an API change, its own step if wanted).
  `docs/operations.md` ("Logs"), CLAUDE.md (layout, the migration convention). Tests:
  `tests/unit/test_db_schema.py` (the tuple equals Alembic's chain read from
  `migrations/`, one head; current, each older revision, unlisted ones, none) and
  `tests/integration/test_app_startup.py` (current at head; a scratch database at 0003
  warns and still serves `/health`; an unknown revision; a dropped `alembic_version`).
- **T2 (2026-11-19).** `/chat/:caseId` reads a case (`CaseView`, lazy, its own module).
  `queries.ts`: `useCase` (`caseKey`), `useCaseTurns` (`caseTurnsKey`, an infinite query
  paging backwards: the first page param is `latest`, resolved in the query function from
  the cached case's turn count, so a reset after a refresh starts from the new latest page;
  `latestTurnsPage`, `earlierTurnsPage` with `limit = min(20, offset)` for the last step).
  `CaseHeader` (title or "Untitled case", tenant, turns, cost and tokens when reported,
  Refresh), `PhaseStepper` (five steps, checks, `aria-current="step"`, state words for
  screen readers; closed: all done and a Closed badge), `TurnList` (Load earlier turns,
  its error with Retry keeping the turns, "Start of the conversation", "No messages yet",
  the `role="log"`), `TurnBlock` (user text as typed with `whitespace-pre-wrap`, the reply
  through `LazyMarkdown`, "Turn N" with the UTC time, Copy reply), `PhaseMarker`,
  `ReadOnlyNotice` + `readOnly.ts` (closed first, then another channel), `CaseNotFound`
  (404 and 422), `format.ts` (cost, tokens, `plural`, now shared with `CaseRow`). The centre
  column is a flex column; the conversation scrolls in a `flex-col-reverse` area (decision
  30). Decisions 29-32. Fixtures: `makeCaseDetail`, `makeTurn`. `ui/README.md`, CLAUDE.md.
  Tests: `CaseView.test.tsx` (22: header and facts, usage left out, untitled, the stepper
  at three phases and closed, turn order with the user text not rendered and the reply
  rendered, an inert reply (script, raw img, Markdown image, `javascript:` link), Copy,
  markers only on a change, paging 45 turns as 25/20, 5/20, 0/5 with the order kept, an
  earlier page failing then retried, Refresh with two new turns starting at offset 7, no
  turns, read-only for another channel and closed, none for an open web case, 404 with the
  way back, 422, another error with Retry, switching cases keeping the list),
  `format.test.ts` (11). Not checked in a real browser. `pnpm check` green (407 tests).
- **T3 (2026-11-19).** Sending messages. `useSendMessage` (`POST /copilot/messages`, `retry:
  false`; its own `onSuccess` invalidates the list and the case, fetches the new turn alone
  at `offset = turn - 1`, `limit=1`, and appends it to the last loaded page, or resets the
  turns when that read fails, so a stored turn always shows), `useChatInput` (the text,
  trimmed; cleared on send, put back on error; `pendingText`, `error`, `clearError`),
  `Composer` (labelled textarea, Enter sends, Shift+Enter and IME composition don't, Send
  disabled when empty or sending, the billed note), `PendingTurn` ("Sending…" and a
  `role="status"` typing indicator, inside the log), `SendError` + `sendErrors.ts` (wording
  and action per status: 409 `case_changed` / `case_closed` with Reload case, 422 with the
  API's message, 502 and network with Send again, 503 none), `NewConversationDialog` (the
  tenant select, last used preselected), `NewConversation` (`/chat/new`: the draft, or a
  way to start one; the first reply replaces the URL with the case), `chatContext.ts`
  (`Draft`, outlet context), `lastTenant.ts`, `sessionId.ts` (UUID v4 with a
  `getRandomValues` fallback). `ChatPage` holds the draft and the dialog; New conversation
  in the list and the rail; `CaseView` shows the box for a writable case and the pending
  turn in `TurnList`. `ROUTES.chatNew`. Decisions 33-36; the migration open item updated
  (applied by the user). Tests: `Send.test.tsx` (18: the new conversation end to end with
  the generated UUID, the tenant and the remembered name; the dialog's default and Cancel;
  the rail's button; `/chat/new` without a draft; a reply on an open case with the
  follow-up reads; Enter, Shift+Enter, empty; the in-flight state; five statuses keeping
  the text with the right action; network then Send again; Reload case clearing the error;
  no box when read-only; leaving mid-turn, success and failure; nothing but the tenant name
  in storage), `sessionId.test.ts` (2), `src/test/chatApi.ts` (a stand-in API that stores
  turns). The T1 test's stand-in now serves the case endpoints (navigation into the chat's
  lazy views finishes asynchronously). The test setup raises Testing Library's async
  timeout to 3 s: the first test of a file waits for cold lazy modules, which under the
  parallel run passed 1 s (`a11y.test.tsx` and `CaseView.test.tsx` failed that way). Not
  checked in a real browser; no real model call. `pnpm check` green (427 tests).
- **T4a (2026-11-23).** The inspector (`Inspector.tsx`): `InspectorTabs` (State, Actions;
  from the loaded `get_case`, no request of its own) shown as `InspectorPanel` (an `aside`
  column, `w-96`) from 1024 px or as `InspectorDrawer` (the `dialog` primitive from the
  right, its own title; focus goes back to the toggle on close, since Radix only returns
  it to its own trigger). `inspectorState.ts` (`InspectorTab`, `WIDE_QUERY`,
  `useWideScreen`), `hooks/useMediaQuery.ts` (`useSyncExternalStore` over `matchMedia`).
  `StateTab` (the four facts, "Not recorded yet"; hypotheses, discarded with the note,
  validated cause, evidence, each with phase and UTC time; plain text) over `events.ts`
  (`EVENT_GROUPS`, `groupEvents`); `ActionsTab` (description, owner, due, status, the
  API's `overdue`; "No actions yet"). `CaseHeader` gains the Inspector toggle
  (`aria-pressed` when wide, `aria-haspopup="dialog"` when narrow); `ChatContext.inspector`
  holds hidden and the tab (decision 37). `ui/README.md`, CLAUDE.md. Tests
  (`Inspector.test.tsx`, 7): the facts with one unrecorded, groups in order with counts, HTML
  in an annotation shown as text, the note and an empty group; every action column, an old
  date with `overdue: false` without the badge and a future one with `true` with it, done;
  no actions; hide and show with the hidden state and the tab kept across cases; the
  drawer when narrow (closed at first, opened, Esc, focus back, axe); the inspector after a
  turn that records evidence; axe on both tabs. The other tests run narrow (the setup's
  `matchMedia` stub matches nothing), so nothing changes for them. Not checked in a real
  browser. `pnpm check` green (434 tests).
- **Side step (2026-11-23), not a T step, asked for by the user after T4a.** Demo data to
  try the chat by hand without billed calls: `scripts/seed_demo_cases.py` writes five
  Spanish cases (Analyse with refusals, a retrieval failure and a deleted document's chunk;
  Action with done, pending and overdue actions and a stale summary; closed with a current
  summary; another channel with a capped turn; an untitled first turn) through
  `resolve_case` / `load_snapshot` / `commit_turn`, with made-up metrics, then moves their
  times back. Tenants `demo-acme`, `demo-norte`, `demo-sur` only; cases marked
  `created_by = demo-seed`; two fixture documents in `demo-acme` with the fake embedder (a
  third is ingested and deleted, so a trace points at a deleted document). Refuses a second
  run; `--reset` lists, `--reset --yes` deletes the demo cases and the demo tenants'
  documents. Localhost only unless `--host` names the URL's host exactly; prints the host
  only, no content. No tests (a personal tool, like `db_shell.sh`). `docs/development.md`
  ("Demo cases"), README. Checked on the local database (seed, refusing a second run, reset
  dry run and real, the host guard), read back through the API. **Seeded on the Neon dev
  branch** with the user's choice of target (2026-11-23): before, it was at 0004 with no
  cases and two documents, none in `demo-*` tenants; after, the five cases read back as
  expected through the API.
- **T4a fix (2026-11-23), after the user's review.** The inspector's fixed `w-96` was too
  narrow, and the user asked for the cases list to be adjustable too (decision 38).
  `PanelResizer` (`role="separator"`, `aria-valuenow`/`min`/`max`/`valuetext`, focusable;
  pointer drag with capture, arrows by 16 px with the outward one widening, Home, End,
  double click for the default) on the inspector's left edge and the expanded cases list's
  right edge (its line is the column's border now). `panelWidth.ts`: `PanelLimits`
  (inspector 320/448/800 at most 60% of its row; cases 240/320/560 at most 40%),
  `clampWidth` (the row's share once measured), `loadWidth` / `saveWidth` (a number in
  `localStorage`, out of range or malformed reads as the default); CSS `max-w-[60%]` /
  `max-w-[40%]` as well, should the window shrink after a resize. Widths in the chat page's
  state (`ChatContext.inspector.width`). `ActionsTab` is cards (description, owner, due,
  status and overdue badges); long words wrap in the State tab. `ui/README.md`. Tests
  (`Inspector.test.tsx`, 12 now): the actions as cards; the inspector's keys, limits,
  double click and axe; a drag left widening it and a move after release doing nothing;
  its width kept across cases and a remount, stored as a number; the cases list's keys,
  limits, drag right, storage, gone when collapsed and back when expanded, a remount, axe;
  malformed stored widths giving the defaults. Not checked in a real browser. `pnpm check`
  green (439 tests).
- **T4b (2026-11-23).** The inspector's Trace tab. `TraceTab`: `CaseTotals` (the case's
  `usage`; turns = case less `summary.usage`, `trace.turnsUsage`, a figure only the summary
  reported reading as 0; the summary line when there is one; `usageLine`), the never-shown
  note, then `TraceEntry` per loaded turn, newest first, from `useCaseTurns` (no request of
  its own). `EarlierTurns` is taken out of `TurnList` and shared, so both load the same
  pages. `TraceEntry` (the `collapsible` primitive): summary line (turn, phase or "A → B",
  calls, cost, `formatDuration`), badges (`traceFlags`: capped, retrieval failed, N
  refused); open, the tool calls and the retrieved documents as groups (`role="group"`:
  several open entries made duplicate landmarks for axe), model, prompts version, calls,
  tokens (in/out), cost, duration, time. Retrieved: similarity to two decimals; a link to
  `chunkLink` with `FromChat` state; "Changed since" linking to the document when
  `chunk_index` is null; "Deleted document" without a link; "Untitled document".
  `document/params.ts`: `FromChat`, `backLink` returns `{ to: chatFrom, label: 'Chat' }`
  only for a `/chat/<uuid>` path, `highlightLabel`; `ChunksTab` and `ChunkCard` take the
  label ("From the chat" / "From the search"). `TurnBlock`'s "Turn N · trace" button (via
  `TurnList`) calls `CaseView.showTrace`: tab to Trace, unhide or open the drawer, add the
  turn to the open set (keeping the newest, open by default), focus it (`TraceFocus` with a
  nonce, so a second click scrolls again). Open entries and focus are `LoadedCase` state,
  kept while tabs switch. `scripts/seed_demo_cases.py` writes the real
  `retrieval_error` code, `embedding_failed` (it wrote `timeout`; the dev branch's seeded row
  keeps `timeout` until reseeded, which needs the user's OK). `ui/README.md`, CLAUDE.md.
  Tests: `Trace.test.tsx` (9: an entry's every field with order, open state and badges;
  open and closed entries kept across tabs; the four kinds of retrieved chunk with axe; a
  chunk opened outlined "From the chat" and Chat back to the case; totals with a summary,
  and with nothing reported; earlier turns from the tab, shown in the chat too; the chip on
  a hidden column, keeping the newest open, a second chip moving the outline; the chip on a
  narrow screen opening the drawer, axe), `params.test.ts` (chat back links, refused
  `chatFrom` values, the highlight from a chat, the label). Not checked in a real browser.
  `pnpm check` green (456 tests).
- **Side step (2026-11-23), before T5a: the summary model in `GET /admin/settings`**
  (decision 40). `schemas.CopilotSettings` (`configured` = `OPENROUTER_API_KEY` set,
  `model`, `summary_model` = `SUMMARY_MODEL` or `LLM_MODEL`, `summary_model_source`,
  `prompts_version`, `summary_prompts_version`, `summary_max_tokens`; `build(settings)`)
  as `IndexingSettings.copilot`, additive. The route's summary ("Get the indexing and
  copilot settings"), description and 200 example. README table, `docs/knowledge-base.md`,
  `docs/configuration.md`, `docs/openapi.json`, `schema.d.ts`. UI: a "Copilot" card on the
  Settings page (models with their variables, "from `LLM_MODEL`" on a fallback, both prompt
  versions, the longest summary, a note when no provider key is set); the fixture and the
  schema type check gain the section. Tests: API (the defaults in the full-body test, now
  with `openrouter_api_key=None` in `make_settings` so the shell's key never leaks in; every
  field with `SUMMARY_MODEL` set and a key, which is absent from the body; the fallback),
  the contract's 200 example validates; `SettingsPage.test.tsx` (2: the card, the fallback
  and the unconfigured note). Backend suites run (1117 passed: the settings, OpenAPI,
  contract and unit tests), `pnpm check` green (458 tests).
- **T5a (2026-11-23).** The inspector's Summary tab. `structuredSummary.ts`
  (`structuredSummary(detail)`: Problem, Validated cause, Hypotheses, Discarded
  hypotheses, Evidence, Actions, each with its empty wording, plain text so the T5b export
  can reuse it; `caseStatus`) rendered by `StructuredSummary` (groups). `SummaryTab`'s AI
  part: the stored summary through `LazyMarkdown`, model, relative time with UTC title,
  version, `usageLine`; the Stale note (source version vs the case's); "No AI summary
  yet."; Generate / Regenerate disabled with no turns. `GenerateSummaryDialog` (alert
  dialog): billed, the model from `settings/queries.useCopilotSettings` (the `['settings']`
  query with `staleTime: Infinity` and `select`, sharing its options with
  `useIndexingSettings`; read when the tab opens), "replaces the current summary", the
  no-key warning, a fallback wording when the settings can't be read. `useGenerateSummary`
  (mutation keyed `['case-summary', caseId]`, `retry: false`; `onSuccess` sets the summary
  into the case cache then invalidates the case) and `useGeneratingSummary`
  (`useIsMutating`, so leaving the tab and coming back still shows it running and blocks a
  second call). `summaryErrors.ts`. `ui/README.md`, CLAUDE.md. Tests (`Summary.test.tsx`,
  13): the structured summary's sections with empty ones and axe; the dialog naming the
  cached model, Cancel calling nothing, the settings read once across tab switches; the
  no-key warning; generating (skeleton, disabled button, the result with its usage, the
  case read again); stale with Regenerate's wording; current, with HTML, a script and a
  `javascript:` link inert; 409, 404, 502 and 503 keeping the old summary; network; no
  turns; leaving the tab mid-call. No real model call. Not checked in a real browser.
  `pnpm check` green (471 tests).
- **T5b (2026-11-23).** Delete and export, the last step. `DeleteCaseDialog` (alert
  dialog: what goes, with counts, and the new-case note for web cases; `DELETE` as a
  mutation with `retry: false`; success and `404` alike: a toast, `navigate('/chat')`, the
  case and turns queries removed after leaving, the list invalidated; other errors through
  `describeError` in the dialog, which stays open). `ExportDialog` (mounted while open: a
  fixed `now`, the count of turns to fetch; `useAllTurns`: the cached turns plus
  `missingRanges` read in pages of 50 into `['case-export', caseId, version]` with
  `gcTime: 0`, never the conversation's cache; Markdown / JSON as `aria-pressed` buttons, a
  focusable preview, Download through `download.ts`; a failed read: Retry, Download
  disabled). `exportCase.ts` (`missingRanges`, `exportFileName`, `exportMarkdown` reusing
  `structuredSummary`, `exportJson`). `CaseHeader` gains Export and Delete (shown on
  read-only cases too). Root README ("Test chat" under Admin UI), `ui/README.md`, the final
  report, CLAUDE.md (the milestone under Done). Tests: `exportCase.test.ts` (9: gaps, file
  name, every Markdown section and order, untitled / other channel / empty, JSON),
  `DeleteExport.test.tsx` (6: the dialog's wording, Cancel, delete and back with the list
  updated; already deleted; a 500 kept in the dialog; a read-only case; export of 45 turns
  with 20 loaded reading only offsets 0-24, both formats, the downloads, the chat's paging
  unchanged; a failed read with Retry), `ChatSession.test.tsx` (2: a whole session with
  sending, every tab, both resizes, a summary and an export leaves only the three chat keys
  (numbers and a tenant name) and the connection in storage, no cookie; axe on the page,
  the export dialog and the delete dialog). `pnpm check` green (488 tests). Not checked in
  a real browser.
- **Follow-up (2026-11-23), after the final report: consistent side panels** (decision 41).
  `PanelToggle.tsx`: `PanelButton` (ghost or default icon button with its name as a
  tooltip towards the chat), `PanelToggle` ("Hide/Show <noun>", the mirrored
  `Panel{Left,Right}{Close,Open}` icon, `aria-expanded`, `aria-haspopup="dialog"` when it
  opens the drawer), `PanelRail` (a labelled column on the page edge). `CasesList`'s header
  and `CasesRail` use them (labels unchanged); the inspector column gains a header (the
  toggle, then "Inspector"); `InspectorRail` (an `aside` "Inspector (collapsed)": Show
  inspector, then Show state / actions / trace / summary, the Actions label and dot from
  the API's `overdue` count). `CaseView.openInspector(tab?)` serves the rail and the trace
  chip: unhide when wide, else the drawer with focus given back to the button that opened
  it (`document.activeElement` at the time). `CaseHeader` loses its toggle. Test setup:
  a no-op `ResizeObserver` (Radix tooltips measure with it; jsdom has none). Tests
  (`Inspector.test.tsx`, 16 now): hide to the rail and back across cases with axe on the
  rail; both panels' toggles alike and none in the case header; the rail's tab buttons;
  the overdue dot from the API value and none without; the narrow rail opening the drawer
  on its tab with focus back to each opener. `Trace.test.tsx` and the "Inspector" heading
  updated; the export test now waits for the conversation (it raced the first page); the
  session test gets 15 s (a whole session, past 5 s under the parallel run). One full run
  had four timeouts under load (bulk delete and this delete test; both pass alone and on
  the previous commit); the next two full runs were clean. `pnpm check` green (492 tests).
  Not checked in a real browser.
- **T6 (2026-11-27), side step: the fake embedder's vectors labelled as such** (decision
  42). `signatures.embedder_descriptor(provider=, model=, dimensions=)`: `fake` ->
  `fake/document/<dimensions>`, any other provider `<model>/document/<dimensions>` as
  before; `current_configs` passes `settings.embedding_provider`. `seed_demo_cases.py`
  ingests its fixtures with a `model_copy` of the settings set to `fake` (docstring says
  why). Docs: `knowledge-base.md` (switching `EMBEDDING_PROVIDER` reprocesses; the fake
  label), `search.md` (fake documents are skipped), `development.md` (the seeded
  documents: skipped by search, `outdated` in the list, reprocessing them is billed). No
  API or UI change (the UI's `configDiff` parses `fake/document/1024` like any label).
  Tests: the fake label ignores the model (`test_signatures.py`); fake-labelled documents
  are `outdated`/`embedder_changed` under Voyage settings (`test_service.py`); a search
  under Voyage settings skips a fake-labelled document and counts it, `include_outdated`
  returns it flagged (`test_search.py`). Two tests changed what they vary, since a model
  change no longer matters under the fake provider: `compute_signatures` changes with the
  model under Voyage settings; the reprocess-on-config-change case now switches the
  provider. `tests/api/test_upload.py` searched a fake upload with the Voyage label; now
  the fake one. Full suite and ruff green. The seed script itself was not run (no local
  database up; it has no tests by design). The dev branch was only read (vector comparisons in SQL), no Voyage call.
- **T7 (2026-11-27), side step: `seed_demo_cases.py --embedder fake|voyage`** (decision
  42). Default `fake` (no cost, as before). `fixture_embedder` returns the embedder and a
  settings copy whose `embedding_provider` labels its vectors; `voyage` goes through
  `build_embedder` and exits with a message without `VOYAGE_API_KEY` (a `model_copy`
  skips the settings validator, hence the explicit check); it prints that the call is
  billed before embedding, and the embedder is closed afterwards. The docstring and its
  first line (the `--help` description) say when it costs. Docs: `development.md`
  (command and cost), README and CLAUDE.md command lines. No tests (the script has none by
  design); ruff and `--help` checked. Not run yet: the user wants the reseed done on the
  Neon dev branch, with their OK, rather than on a local database.
- **T8 (2026-11-27), side step: the pool replaces connections the server closed**
  (decision 43). `db/pool.py`: `check=ConnectionPool.check_connection`,
  `max_idle=MAX_IDLE_SECONDS` (240). `docs/operations.md` (Neon section) says why and what
  the warning means. Test (`tests/integration/test_pool.py`): terminate the pooled
  connection's backend with `pg_terminate_backend`, the next checkout gets a new backend
  with pgvector configured; without the check it fails with `AdminShutdown`, the local
  form of the reported error (checked). The unit check that `open_pool` sets `check`
  from the brief was dropped: the integration test covers the behaviour. Full suite and
  ruff green. Not checked against Neon (the upload that failed can be retried; billed).
- **T9 (2026-12-01), side step: the action prompt suggests candidate actions.** From a
  manual conversation: with a validated cause, the model asked "¿qué acciones proponen?"
  instead of offering options. `prompts/action.md` gains a first rule: with a validated
  cause, propose 2-3 candidate actions tied to it (containment, correction, prevention of
  recurrence) as suggestions, and ask the team to choose and give each an owner and a date.
  The other rules and the base prompt's red lines are unchanged. `PROMPTS_VERSION` default
  `draft-1` -> `draft-2` (`config.py`, `.env.example`, `docs/configuration.md`, the startup
  log example in `docs/copilot.md`); sample `draft-1` values in OpenAPI examples and
  fixtures left as they are. Retrieval in the action phase is not part of this step
  (Open items). Tests: the default in `test_config.py` and the settings endpoint in
  `test_documents_read.py`; the prompt files test loads the edited file. Full suite and
  ruff green. Not run against a model (billed): the user checks it with the next turn of
  the same case after a restart.
- **T10 (2026-12-01), side step: the copilot does not get stuck on missing facts.** From
  the second manual conversation (Open items). Prompts only. `understand.md`: record each
  clear fact in the same turn even if others are missing; for a fact the user does not
  know, do not repeat the question, help find it, and otherwise propose a provisional value
  from what the user knows (a general reference only as a last resort, said to be one),
  recorded only if accepted, marked provisional with who confirms it and when. `base.md`:
  "Preguntas antes de responder" became: ask before proposing solutions, but answer the
  user's question or request first, briefly. `challenge.md`: propose analyse in the same
  turn once real evidence is recorded. The code still requires all four facts (a
  provisional standard satisfies it; "unknown" as a value was rejected as meaningless).
  `PROMPTS_VERSION` `draft-2` -> `draft-3` (same places as T9). Tests: the version
  assertions; the prompt files test loads the edited files. Full suite and ruff green. Not
  run against a model (billed): the user reruns the same persona on a new case.
- **T11 (2026-12-01), side step: a calendar for relative dates.** Both manual runs recorded
  "el lunes" as 2026-11-28 (a Saturday) with only today's date in the prompt.
  `context.calendar_block(today)`: today ±`CALENDAR_DAYS` (7), one line per day in Spanish
  (weekday, day, month, ISO date), with hoy, ayer and mañana marked; in the turn prompt
  right after the date line. The summary prompt keeps only the date line (it resolves no
  relative dates; `SUMMARY_PROMPTS_VERSION` unchanged). `understand.md`: resolve relative
  dates with the calendar and confirm the date with the user; `action.md`: "usa la fecha de
  hoy" -> "usa el calendario". A Monday's "el lunes" is left to the model and the
  confirmation. `PROMPTS_VERSION` -> `draft-4`; `docs/copilot.md` lists the calendar.
  Tests: the calendar's 15 days, marks and the 2026-12-01 case; crossing the year; its
  place in the parts order; the summary prompt has none. Full suite (1749) and ruff green.
  Not run against a model (billed): the user checks it with the T10 persona rerun.
- **T12 (2026-12-01), side step: models that refuse `temperature`.** With
  `LLM_MODEL=anthropic/claude-haiku-5.5` every message failed with 502: OpenRouter answered
  404 (208 ms, no generation, nothing billed) because no endpoint of Haiku 5.5 (nor GPT-6
  Luna) accepts `temperature` and we send `require_parameters`. `LLMSettings.llm_temperature`
  is `float | None`; `LLM_TEMPERATURE=default` (any case) gives None (decision 44). The
  provider sends `temperature` only when set; a per-call value still overrides. The startup
  line adds `temperature=0.2|default`. `ayo-llm-check models`: `ModelInfo.parameters` (the
  listing's `supported_parameters`), a `refuses` column with the sent parameters the model
  does not list (`max_tokens`, `tool_choice`, `temperature` when set, `reasoning` when
  `LLM_REASONING_EFFORT` is set; `?` when the model lists none, not a failure); a refused
  one exits 1. Checked against the real listing (free): Haiku 5.5 refuses `temperature`
  with the default, nothing with `LLM_TEMPERATURE=default`. Default unchanged (0.2), so
  Mistral behaves as before. Docs: `configuration.md`, `.env.example`, `development.md`,
  README, ADR 0003 (updated, not rewritten). Tests: payload without temperature and a
  per-call override; settings (`default`, case, empty -> 0.2, invalid); startup line;
  catalog parameters; the column, exit codes, `sent_parameters`, unknown parameters.
  The 404's reason stays `http_404` (Open items).
  Slip during the step: the first commit missed a failing integration test (the startup
  line in `test_app_startup.py`; the exit code came from a pipe), and rerunning with
  `-m "not integration"` replaced the default `not live` filter, so the five live tests ran
  without the user's OK: the four OpenRouter calls got 404 (Haiku in `.env`, no generation,
  not billed); Voyage answered 429 to the calls seen, a successful fixture embedding cannot
  be ruled out (fractions of a cent). Told the user. Fixed: the test, and the documented
  no-Docker command (`CLAUDE.md`, `docs/development.md`) is now
  `-m "not integration and not live"`. Full suite 1759 passed, ruff green.
- **T13 (2026-12-01), side step: the model sees what each transition lacks.** From the
  Haiku run (Open items). `context.progress_lines`: the case record ends with "Para
  avanzar:", one line per target of the current phase from `phases.missing_for` (facts by
  field name, the rest by Spanish labels), "se cumple; propón la transición" when met;
  followup -> action reads "sin condiciones, solo si hay que cambiar el plan" (it is
  always allowed, so "se cumple" would push a reopening); none when closed. The summary
  shows the same record, so it gets the section too (the brief's default; no objection).
  `understand.md`: each fact in its own field (the machine in where even if the symptom
  names it; what without the standard; one call per fact). `record_field`'s description
  says the same. `base.md`: at most three or four sentences and one question; long
  explanations only when asked. `PROMPTS_VERSION` -> `draft-5`; `docs/copilot.md`. Tests:
  the section per phase (understand missing where then met; challenge; analyse; action
  without actions and with an owner missing; followup's two targets; none when closed).
  Full suite 1762 passed (pytest's own exit code), ruff green. Not run against a model.
- **T14 (2026-12-01), side step: no hypotheses about people; no re-recording after a
  hop.** From the challenge turns of case `7e0e5d9a…` (Open items). `base.md`, red lines:
  never record a hypothesis about a person; turn it into checkable process conditions
  (method, training, work standard, material, machine, shift) and record that.
  `context.build_system_prompt`: the line after a phase change adds that what the user
  said this turn may already be recorded, to check the record first and not repeat it. No
  duplicate check in code (the duplicates differ in wording) and no content filter for
  people. `PROMPTS_VERSION` -> `draft-6`. Tests: the hop line has the sentence only after
  a change. Not run against a model.
- **T15 (2026-12-01), side step: a refused tool call's argument codes in the trace.** From
  turn 10 of case `7e0e5d9a…` (a `log_event` refused with `invalid_arguments`, cause
  unknown). `tools._argument_error_codes`: `<argument>:<rule>` per JSON Schema error (the
  keyword; `required` names the missing schema properties; an argument the schema does
  not define reads `(arguments)`, so a key's name never leaks) and `<key>:empty` for text
  empty after cleaning; unique, at most `ARGUMENT_ERRORS_MAX` (5). `ToolOutcome`,
  `ToolCallTrace` (jsonb, written only when non-empty; older rows read `()`), the engine,
  `CaseToolCall.argument_errors` in `list_case_turns` (OpenAPI and `schema.d.ts`
  regenerated), the Trace tab ("arguments:" / "argumentos:") and `ayo-transcript`. The
  model still gets the full message. `invalid_json` and other refusals unchanged. Docs:
  `copilot.md`. Tests: each code kind, the cap, no model names or values in the codes or
  the repr; the engine stores codes only (a secret value absent from the trace); the trace
  round trip and old rows; the API field; the transcript; the UI in both languages.
  Full suite (1776), ruff, the OpenAPI and `gen:api` checks and `pnpm check` green.
- **T16 (2026-12-01), side step: a closing style reminder.** T13's brevity rule sits early
  in an ~8k-token prompt and was not followed. `context.STYLE_REMINDER` is now the last
  part of every turn prompt (after the glossary): 2 to 4 sentences, about 60 words at most,
  one question, longer only when the user asks for an explanation. The summary prompt is
  unchanged. No `max_tokens` cap (it covers reasoning and tool arguments too, and would
  cut calls). `PROMPTS_VERSION` -> `draft-7`; `docs/copilot.md` lists the part. Tests: the
  reminder is last, once, in every phase; the parts order. Full suite 1781, ruff green.
  Not run against a model.
- **T17 (2026-12-01), side step: what counts as evidence and as a validated cause.**
  `log_event` descriptions: evidence is concrete data (a figure, measurement, count, time
  or place) or a direct observation with detail, an impression is not; a validated cause
  is confirmed by a test that switches the effect on or off, or data that rule out the
  other causes, and the user agrees. `challenge.md`: an impression is a hypothesis at most,
  ask for the figure. `analyse.md`: the validation criterion; once met, no more data
  requests: summarise, ask the user, record `validated_cause` if they agree, propose
  action. No content check in code (observations without figures are real evidence).
  `PROMPTS_VERSION` -> `draft-8`. Test: the wording reaches the `log_event` spec. Full
  suite 1782, ruff green. Not run against a model.
- **T18 (2026-12-01), side step: one reply per turn.** Seen in the R3 runs: Haiku wrote
  the reply with its tool calls and again after their results, and `compose_reply` joined
  both. Now the reply is the last non-empty text; an earlier one is used only when the
  last call has none; the fallback still follows the last text of a capped turn and
  `CLOSED_REPLY` is unchanged. Earlier texts stay in the model's exchange. Accepted price:
  a hop turn loses its pre-hop sentence when the post-hop call writes (it restates it).
  No prompt change, no trace change. `docs/copilot.md` (flow step 4). Tests: the last text
  wins, the same text twice sent once, a reworded pair, an earlier text when the last call
  has none, capped; the engine's hop test expects the last text only. Full suite 1812,
  ruff green. No billed call.
- **T19 (2026-12-03), side step: the validation bar, option A (decision 45).**
  `analyse.md`: the user's own conclusion is their agreement (record it, do not ask
  again); one clear test is enough even if short or single, a doubt is said once, never
  made a condition (no other test), and goes into the cause's text as "pendiente de
  confirmar: ..."; the conclusion uses only what the user said (the R3 run's invented
  "en el mismo turno"). `action.md`: a "pendiente de confirmar" becomes one of the
  candidate actions, a check with an owner and a date. `PROMPTS_VERSION` -> `draft-10`.
  `ayo-llm-check`: a new scenario `analyse_single_test` (18 now), the coil test from the
  manual conversations (2 against 18 rejects, one shift each, the user agrees and names
  the doubt), expecting `validated_cause`; it cannot tell a request for more data from
  another question. `analyse_validated_cause` unchanged (its user states the cause).
  Tests: the scenario (count, phase tools, target `action`), its verdicts, the planned
  calls. No billed call; a check of both analyse scenarios on Haiku and DeepSeek (~12
  runs, ~USD 0.01) is the user's call.
- **T20 (2026-12-03), side step: the summary's output cap (decision 46).**
  `generate_summary` raises `SummaryTruncated` on `finish_reason=length`, with or without
  text; the route answers `502 summary_truncated` ("the summary hit its output cap
  (SUMMARY_MAX_TOKENS) before it was finished"), stores nothing, keeps the previous
  summary, and logs the type. Not in `LLM_FAILURES`. `SUMMARY_MAX_TOKENS` default 800 ->
  2048. OpenAPI: the description table and a 502 example; `schema.d.ts` regenerated. UI:
  `describeSummaryError` -> `truncated`, worded in both languages (raise the cap or use a
  model that reasons less). Docs: `configuration.md`, `copilot.md`. Tests: unit (cap with
  and without text, not `EmptySummary`), API (502 body, nothing stored, the old summary
  kept), contract (the 502 triggered by truncation), UI (the message). Full suite, ruff,
  OpenAPI check and `pnpm check` green. No billed call.
- **T21 (2026-12-03), side step: the hop cap's refusal kept from the user.** Seen on
  2026-12-01 (case `9b99048d…`): Haiku told the user "El paso a análisis no se ha podido
  hacer en este turno; lo intentaremos en el siguiente mensaje", close to the refusal's
  own text. Now `tools.HOP_LIMIT_DETAIL` says it is an internal limit, not to mention it,
  to carry on in the current phase and propose again after the user's next message;
  `base.md` (tools paragraph) says the same, only for this refusal (`criteria_not_met`
  still tells the user what is missing). `PROMPTS_VERSION` -> `draft-11`. `ayo-llm-check`:
  a scenario `hop_limit_silent` (19 now; post-hop challenge, the refused call scripted
  with the engine's result) and a `forbidden_reply` expectation with a new failure reason
  `wrong_text` (our phrase in the detail, never the reply; not "en este turno": a turno
  is also a shift). `REPORT_VERSION` unchanged (a new reason key only). Not taken: not
  offering `propose_transition` after the hop (the next step if this does not hold).
  Docs: `copilot.md`, `development.md`. Full suite, ruff, OpenAPI check green. No billed
  call.
- **T22 (2026-12-03), side step: prompt caching (decision 47).** `build_system_prompt`
  returns a `SystemPrompt` (`llm/types.py`): the cached part (base, phase prompt and
  search guidance, glossary, date, calendar) and the rest (record, the hop line, moved out
  of the phase part, knowledge, style reminder, still last). `OpenRouterProvider` sends
  `anthropic/` models two text parts with `cache_control` on the first
  (`serialize_system`); any other model, a plain string or a one-part prompt goes as the
  one string. `Usage.cached_tokens` from `prompt_tokens_details.cached_tokens`; the log
  line shows it. The summary call is unchanged (a plain string). `PROMPTS_VERSION` ->
  `draft-12` (the order changed). Docs: `copilot.md` (flow step 3). Tests: the order and
  the split, the cached part equal across records, hop and knowledge (not across phases
  or days), the hop line in the rest, the serializer per model, cached tokens parsed or
  unknown, the log line, `SystemPrompt` itself, the engine passing it (golden path), the
  scenarios' prompts. Full suite 1954, ruff and the OpenAPI check green. No billed call:
  the effect is the user's to see (a short Haiku conversation, `cached_tokens` in the
  log).
- **T23a (2026-12-03), side step: the trace per model call, stored and served (decision
  48).** Migration 0005: `turn_traces.calls jsonb not null default '[]'`, `embed_ms`,
  `search_ms` (null); in `SCHEMA_REVISIONS`. `ModelCallTrace` (`db/conversations.py`,
  read back leniently: an entry without a known phase is dropped, a bad value is unknown).
  The engine records each call's phase and builds the entries from `LLMResponse`;
  `_Retrieval.timed` sums `SearchOutcome.embed_ms`/`search_ms`, and a failed embedding's
  elapsed time; the `turn committed` line shows both. API: `CaseTrace.calls`
  (`CaseModelCall`), `embed_ms`, `search_ms`; `docs/openapi.json`, `schema.d.ts`, the UI
  fixture (empty calls; shown in T23b). Transcript: a calls table per turn and the times.
  Docs: `copilot.md` (the turn trace), `operations.md` (0005; a database at 0004 fails
  each copilot message and turn page). Tests: migration (old rows, downgrade and upgrade), entries
  (round trip, lenient read), engine (a hop's two phases, no search -> null, a failed
  embedding's time, the content-free trace with full call metadata, two searches summed),
  API (all fields, an old row), transcript. Full suite, ruff, OpenAPI check and
  `pnpm check` green. No billed call. Not run: `alembic upgrade head` on the Neon dev
  branch (the user's OK).
- **T23b (2026-12-03), side step: the Trace tab shows each model call.** A "Model calls"
  group per turn: one row per call (a list, not a table: the inspector is narrow): phase,
  model, provider, duration, attempts when more than one, a "Token cap hit" badge on
  `length`; then tokens in (cached) / out (reasoning), cost, tool call count and the
  finish reason in monospace; the generation id with a copy button. A "Where the time
  went" group: a bar (hidden from screen readers) and the figures for model calls (the
  latencies summed), embedding, search and the rest (`timeSplit` in `chat/trace.ts`). The
  summary line gets a "N hit the token cap" badge (`traceFlags.cutOff`). A turn recorded
  before T23a says "Not recorded" and has no time bar. Copy in English and Spanish. Tests:
  the rows, the badge, copying the id, the time figures, an old turn, Spanish, axe.
  `pnpm check` green (714 tests). No API change, no billed call. Not checked by eye in a
  browser.
- **T24 (2026-12-06), side step: a helping colleague's voice (decision 49, `draft-16`).**
  Prompts: `base.md` (the style: a colleague, not an auditor; acknowledge, explain, think
  with the user; nothing meta; documents named only when asked; length by turn),
  `analyse.md` (the method in plain words, the material in its own words, the cause recorded
  only after the user's answer), `action.md` (actions without labels, each with what for
  and how, built one at a time). `context.py`: `REFERENCE_INTRO`, `CATALOG_INTRO` and
  `SEARCH_GUIDANCE` no longer ask to say which document a passage comes from;
  `STYLE_REMINDER` rewritten (tone, 60/150 words, nothing meta, no documents unless asked).
  `ayo-llm-check`: a new scenario `analyse_test_asks_agreement` (a clear test, no
  conclusion from the user: no `validated_cause`, no transition, a question), 22 scenarios;
  the others' expectations still hold (none checks a document name or the reply's length).
  Scripts (`eval/scripts/`): two "Every turn" checks (a helping colleague, nothing meta);
  cards-and-catalog T6 explains without naming the document, a new T6b ("¿De dónde sale
  eso?") names it, T9 and T11 follow the new rules. Docs: `copilot.md`, `configuration.md`,
  `development.md` (22 scenarios). Tests: the documents rule and the reminder; the version
  and counts. Full suite and ruff green. No billed call: to see it, rerun the script on
  `draft-16` (the user's run on `draft-15`, session `f059f7bc`, is the baseline).
- **T25 (2026-12-10), side step: a cause brought early is kept (decision 50, `draft-18`).**
  Findings of the user's manual run of `novice-supervisor.md` on `draft-17` (session
  `9cd857f0`, 2026-12-08, 8 turns, $0.0077, up to the script's T5; its T6-T10, the 8D
  material and the card order, were not reached). Good: the 8D explained plainly, the
  complaint taken first, "el jueves de la semana pasada" confirmed as 3 December before
  recording, a provisional since with who confirms it, the English part understood, the
  observation as evidence and the fixture as a hypothesis, `search_knowledge "cómo aplicar
  los 5 porqués"` before explaining the method, no document named. Misses: the supplier
  opinion promised "for later" and lost (fixed here); the return date recorded as since,
  corrected by the model a turn later (fixed here); a hop to analyse on the first evidence
  without the user's say (not changed, decision 50); a hint at the phase names in T1 and
  "el raya" (one-off). Code: `tools.py` (`LOG_EVENT_TYPES["understand"] = ("hypothesis",)`),
  `understand.md` (since is not the detection date; a cause as a hypothesis, a solution
  not recorded), `PROMPTS_VERSION=draft-18`. `ayo-llm-check`: a new scenario
  `understand_cause_as_hypothesis` (the standard and an opinion in one message: a
  `log_event` hypothesis, the opinion in no fact), 23 scenarios. Scripts:
  `novice-supervisor.md` T2 (the return date is not since) and T4 (the hypothesis kept, and
  still there later); the other two scripts' headers. Docs: `copilot.md` (the tools
  table), `configuration.md`, `development.md`. Tests: the tools per phase, understand
  refuses every other event type, an understand hypothesis moves no phase forward, the
  engine carries it into challenge's case record, the scenario's verdicts. Full suite and
  ruff green. No billed call: to see it, rerun `novice-supervisor.md` on `draft-18`, and
  optionally `ayo-llm-check run --scenarios understand_cause_as_hypothesis` (billed).
- **T25's check run (2026-12-10, billed, the user's OK).** `ayo-llm-check run --models
  deepseek/deepseek-v4.1-flash-1017,anthropic/claude-haiku-5.5 --scenarios
  understand_cause_as_hypothesis --runs 5`, `draft-18`: 10 runs, 21 calls, ~$0.01.
  DeepSeek V4.1 Flash 5/5, Claude Haiku 5.5 4/5; Haiku's one fail is `invalid_json` (a
  malformed tool call, not the rule: its other runs kept the opinion as a hypothesis and
  out of the facts). Report `eval/llm/20261210T095516Z.json` (git-ignored).
- **T26 (2026-12-10), side step: another problem is not a hypothesis (decision 50,
  `draft-19`).** The user's run of `novice-supervisor.md` on `draft-18` (session `c727ccfd`,
  the script's T1-T4, $0.0019; T5-T10 continued on session `9cd857f0`, turns 9-15, $0.0049).
  T25 held: the return date kept out of since ("nos dice cuándo lo supimos"), since asked
  for with where to find it, the supplier opinion recorded as a hypothesis with who says
  it. New miss, caused by T25: the absences mentioned in T1 were recorded in T2 as a
  hypothesis about the scratches ("planteado por el usuario"), and T1 said "lo dejo
  anotado" (a hypothesis about people, and nothing the user said; on `draft-17` it set
  them aside). Fixed: `understand.md` (only a cause of this problem; another problem is not
  recorded, not tied to this one, a separate case; never a person or a group). The rest
  of the script: T7 "ya estamos en eso", nothing recorded again; T8 a test both ways
  (with the guard and without), same part and material (the **(new)** check passed), no
  order to change the fixture; T9 no hypothesis about people, but no separate case
  proposed; T10 a short close. T6 (the 8D material): it searched "formato y ejemplo de
  informe 8D", placed the case in D4 with containment as D3, but named no document though
  the user asked for material ("si quieres te digo cómo conseguirlos"); the search found
  neither of the tenant's two 8D documents (both with a card, both in the catalog): a
  retrieval miss, logged for R7 in `plans/retrieval-progress.md`. To watch, not changed:
  the unnamed material (no 8D text was retrieved). `ayo-llm-check`: a new scenario
  `understand_other_problem_not_a_cause` (the script's T1: no `log_event`, no transition,
  a question), 24 scenarios. Script: novice-supervisor T1 (nothing about the absences).
  Docs: `configuration.md`, `copilot.md`, `development.md`. Full suite and ruff green. No
  billed call.
- **T28 (2026-12-10), side step: questions only when needed, nothing taken as done
  (decision 51, `draft-22`).** The user's rehearsal of the demo on `draft-21` (session
  `76f736ca`, 16 turns, $0.0145): good on the absences in T1, the return date, the
  supplier hypothesis, the 8D search narrowed to both 8D documents four times, the guard
  test both ways; but every turn ended with a question (the goodbye too), the
  question about the scratches' direction came back three turns running, and it said the
  containment was done. Also seen, not changed here: titles offered once more ("te los
  paso si quieres", T27's rule did not hold in a long conversation), the supplier
  hypothesis recorded a turn late, the five phase names in T1, the absences recorded as a
  hypothesis on the escape branch late in the case (a product question: the script expects
  a separate case), and the file names as document titles (T29). `base.md`: the question
  rule and the red line; `analyse.md`: "una pregunta como mucho"; the style reminder.
  `ayo-llm-check`: `Expectations.no_question` (a "?" fails as `wrong_text`) and three
  scenarios, `analyse_close_without_question`, `analyse_request_no_repeat_question` (the
  reply gives the title and does not repeat the jaw-temperature question) and
  `analyse_no_invented_progress` (crude phrases claiming containment), 29 scenarios. The
  manual scripts and the demo on `draft-22` (no question at the close, containment not
  assumed, the repeated date question in the demo's recovery lines). No billed call.
- **T30 (2026-12-10), side step: another problem as a process condition, no phase names
  (decision 52, `draft-24`).** The second rehearsal of the demo on `draft-23` (session
  `b462dd77`, 11 turns, $0.0095): T27-T29 held (the 8D material given by its cards'
  titles, unoffered, one sentence each; no question at either goodbye, none repeated;
  containment asked, not assumed; the supplier hypothesis recorded in its turn; both 8D
  searches narrowed). Left: the phase names in turn 1 (again) and absenteeism set aside
  "en su propio caso" in turn 1 but recorded in turn 10. The user chose option b.
  `understand.md` (set aside for now, no separate case promised), `analyse.md` (it may
  come back as a testable process condition), `base.md` and the style reminder (no phase
  names). `ayo-llm-check`: `understand_other_problem_not_a_cause` also fails on a list
  of the phases (`_PHASE_LIST`); no new scenario (29). Minor, not changed: "seguimos
  cuando vuelvas" in turn 5 (sounds like a pause), handling "fuera de juego" in turn 6
  (firmer than the evidence). Scripts and demo on `draft-24`. No billed call.
