# AYO admin UI

Browser UI for the documents API (`/admin`): list, inspect, upload, replace, reprocess and
delete knowledge documents, try questions against them (test search), see the indexing
settings and service status, and browse the copilot's cases (test chat, being built: see
`../plans/chat-progress.md`). React +
Vite + TypeScript, Tailwind CSS v4 and shadcn/ui components. **Internal use only:** it
sends the shared admin key from the browser.

Plan, decisions, progress log and final report in `../plans/ui-progress.md`; the approved
clickable prototype it follows is linked there (U1).

## Navigation

One header row: the brand, the tabs, the status pill and the connection menu. The tabs are Test chat,
then, after a divider, the knowledge base's Documents, Search and Indexing settings (a
group named "Knowledge base" for screen readers). Each has an icon; the current one is
underlined (a document's page marks Documents, a case marks Test chat). Below the `md`
breakpoint the tabs show only their icons, their names kept for screen readers, and the
row scrolls sideways instead of wrapping. The connection menu (`layout/ConnectionMenu.tsx`)
shows the host it is connected to; it holds Theme and Language as radio groups and
Disconnect. Its name is "Connection and preferences: <host>". Plan and decisions:
`../plans/nav-progress.md`.

## Themes and errors

Light, Dark or System (the default) from the header's connection menu; the choice is kept in this browser.
`public/theme-boot.js`, a blocking script in `index.html`, applies it before the first
paint; keep it in step with `src/lib/theme.ts` (its test runs the file). An error boundary
around the pages shows "Something went wrong" instead of a blank page, and asks for a
reload when a lazy chunk is gone after a deploy. Empty and error states use
`components/StateMessage.tsx` and `components/LoadError.tsx`; every page sets its tab title
with `useDocumentTitle`. `src/a11y.test.tsx` runs axe-core on the main screens.

## Languages

English, Español or System (the default) from the header's connection menu, under the
theme; the choice is kept in this browser (`ayo.lang`). System follows the browser's
preferred languages (the first one the UI has: `es-AR` is Spanish, `fr` falls back to
English) and changes with them while the page is open. `<html lang>` follows the language
shown. Plan, decisions and progress: `../plans/i18n-progress.md`. Every screen is
translated: the shell, the connect screen, the documents list and page, upload, the
indexing settings and service status, the test search and the test chat with its
inspector. The test chat's **Markdown export** is written in the UI language at the time
of export; the JSON export (the API's data), the file name and the UTC times are the same
in every language. The connect
screen has its own language button, since the header's menu shows only once connected. Messages
are kept as codes and worded when shown, so a switch rewords one already on screen. The
Spanish terms (chunk kept as is, tenant -> organización, ...) are the glossary in the plan.

**Translated:** the UI's own copy (labels, aria-labels, placeholders, tab titles, toasts,
the UI's own error messages) and the shared formatters (`lib/format.ts`: "hace 5 min",
"5 oct 2026", "4,2 KB"). **Not translated:** the API's `msg` (shown as received), document
content, model output, tenant ids, URL parameters, the brand "AYO Admin", the exact-time
tooltip (`2026-11-05 10:14 UTC`), and the message box's and the search's example
placeholders (Spanish, the conversation's language).

How it works: [i18next](https://www.i18next.com/) + react-i18next, initialised at import in
`src/i18n/index.ts` with the catalogs bundled (no fetch, no flash of untranslated text, no
Suspense). Catalogs are TypeScript, one namespace per area, in
`src/i18n/locales/{en,es}/<area>.ts`; English is the source and the type (`Catalog`), so a
missing or extra Spanish key, or a mistyped key in `t()`, fails `tsc`.

- **A string:** add it to the English catalog under a key named by its place or purpose
  (not the sentence), then to the Spanish one; use `const { t } = useTranslation()` and
  `t('area.key', { n })`. Outside React (formatters) take a `language` argument and use
  `i18n.getFixedT(language, 'common')`. Placeholders are `{{name}}`; plurals use the
  `_one` / `_other` suffixes with `count` (Spanish `_many` falls back to `_other`).
  Markup inside a string goes through `<Trans>` with self-closing components
  (`'Type <phrase/> to confirm'`), so a value is never parsed as markup.
  `src/i18n/catalog.test.ts` checks every language for the same keys, placeholders and
  `<Trans>` tags.
- **A namespace:** a new file per language, added to `locales/{en,es}/index.ts`.
- **A language:** its code in `Language`, `LANGUAGES`, `LANGUAGE_NAMES` and `INTL_LOCALE`
  (`src/lib/language.ts`), a `locales/<code>/` typed as `Catalog`, and `supportedLngs` in
  `src/i18n/index.ts`.
- **Numbers** with decimals go through `formatDecimal(value, language, { min, max })` in
  `lib/format.ts` ("0.8734" / "0,8734"); sizes and relative times have their own helpers.
- **Formatters** take the language as a required argument (`relativeTime`, `formatBytes`,
  `formatCost`, `usageLine`, `describeError`, ...): `tsc` catches a call that forgets it.
  In a component, `const { language } = useLanguage()`.
- **Lint:** `i18next/no-literal-string` (`eslint.config.js`) fails on a literal in JSX
  text or in an attribute people see or hear (`aria-label`, `title`, `placeholder`, ...);
  attributes that are never copy (`value`, `to`, `htmlFor`, ...) are listed there. A
  literal that is meant (a brand, a product name, an example in the content's language)
  gets `// eslint-disable-next-line i18next/no-literal-string -- <why>`. Strings in `.ts`
  helpers are not linted: the catalogs' types and review cover them.
- **Tests** render in English; `renderApp(path, { language: 'es' })` starts in Spanish.
  `a11y.test.tsx` runs axe over every screen in every language, finding each by its own
  catalog's words.

## Setup

Needs Node 24+ and pnpm (the version is pinned in `package.json`, `packageManager`).

```sh
cd ui
pnpm install
pnpm dev            # http://localhost:5173, the API's paths proxied to 127.0.0.1:8000
```

The dev server (and `pnpm preview`, on port 4173) forwards the API's paths (`/admin`,
`/copilot`, `/health`, `/docs`, `/redoc`, `/openapi.json`; the prefixes are read from
`../docs/openapi.json`, `src/apiPaths.ts`) to the API on `http://127.0.0.1:8000`, so the UI
and the API share one origin, as behind Caddy in production: no CORS setting is needed.
For example, with the local database and the fake embedder, from the repo root:

```sh
EMBEDDING_PROVIDER=fake \
  DATABASE_URL=postgresql://ayo:ayo@localhost:5433/ayo ALLOW_REMOTE_DATABASE=false \
  uv run ayo-copilot
```

### From another device

To use the UI from a phone or another computer on the same network, expose the UI's
server, not the API (it stays on `127.0.0.1`):

```sh
pnpm dev --host                     # prints the Network URL, such as http://192.168.1.50:5173
pnpm build && pnpm preview --host   # leaner: serves the built bundle on port 4173
```

Open that URL on the device and enter the admin key; the address is already the page's
origin (shown as text, behind **Change**). If a firewall is on, open the port to your network only, for example
`sudo ufw allow from 192.168.1.0/24 to any port 5173 proto tcp`.

- **Plain HTTP**: the admin key crosses the network unencrypted. Only on a network you
  trust (your own Wi-Fi or a VPN), never a public one.
- `pnpm dev --host` serves the source files too; `pnpm preview --host` only the build.
- Whoever has the key can make billed calls (chat messages, AI summaries, uploads).

## Connecting

The UI opens on a connect screen: the API address and the admin key, checked with
`GET /admin/tenants` before they are kept. They live in `sessionStorage`, so only in this
tab and only until it closes. Any `401` later (a changed key) returns to the connect screen
with a notice (a code in `ConnectionState.notice`, worded on the connect screen);
Disconnect forgets them.

A browser reports a CORS refusal exactly like a network failure. When the check fails that
way, the screen sends one `no-cors` request to the public `/health` (exempt from CORS): if
it succeeds, the API is up and refuses this page's origin, and the message says to add it
to `CORS_ALLOWED_ORIGINS`; otherwise the API is unreachable (`src/connection/reachability.ts`).

The address defaults to `VITE_API_BASE_URL` when it is set at build time, else to the
page's own origin, which is right when a proxy serves the UI and the API together
(production, see `../plans/ui-progress.md` decision 5, and `pnpm dev` through its proxy).
The screen shows it as text with a **Change** button; the field opens on a click, or by
itself when nothing answers at the address. For a build against an API on another host:
`VITE_API_BASE_URL=https://api.example.com pnpm build`.

## Documents list

`/documents?tenant=…&q=…&status=…&card=…&sort=…&page=…`: the URL holds the whole view, so it can be
reloaded, shared and stepped through with Back. Defaults are left out (`sort=-updated_at`,
`page=1`) and invalid values fall back to them, the URL corrected in place, so a
hand-edited URL never reaches the API as a `422` (`src/documents/listParams.ts`; its test
checks the limits and the status values against `docs/openapi.json`). The status filter
(All statuses / Indexed / Outdated) is judged by the API against the current settings;
the tenant counts stay totals, whatever the status. The card filter (With or without a
card / With a card / Without a card, `card=with|without`) is the API's `has_card`; rows
with a card show a card icon next to the title. Tenant, status, card, sort and page changes
add history entries; the search updates the URL 300 ms after typing pauses, without one. Changing a
filter or the sort goes back to page 1; a page past the end moves to the last one. Page
size is fixed at 25.

Data comes through TanStack Query (`src/documents/queries.ts`, client in
`src/api/queryClient.ts`): fresh for 30 s, refetched when the window regains focus, only
network failures retried (once), and the cache cleared whenever the connection changes.
While a page or filter loads, the current rows stay, dimmed.

## Document detail

`/documents/:docId?tab=chunks&cpage=2&cview=rendered`, `?view=raw` or
`?tab=card&cardview=ficha`: header (title, status, tenant, copyable `doc_id`), a facts
panel, and the Content, Chunks and Card tabs, each fetched when first opened. The header shows at once from the list's cache when the document is there.
"← Documents" returns to the list as it was left (the list passes its URL in the location
state). A malformed id, or a `404` from any of the document's calls (a card's
`card_not_found` aside: that is "No card yet"), shows "This document no longer exists". "Show vectors" (debug, heavy) is local state, never in the URL.

The Content tab's **Download** button (outlined and labelled, both views; Copy is raw only) saves the stored
Markdown from the browser (`lib/download.ts`; nothing is fetched again) as the document's
`source_key`, `.md` added if missing: edit it offline, then **Replace** with that file
replaces this document (and re-embeds it, like any upload).

The **Card** tab (`src/document/CardTab.tsx`) shows the document's card, its ficha (AYO's
description of the document for the copilot): the fields under the template's seven
sections (`cardSections.ts` mirrors `cards/template.py`; a test checks it holds every
field of the API's `CardFields` once), with the fields still `[…]` in the ficha listed
and marked "not filled in". **Ficha** (`cardview=ficha`) renders the stored ficha with
the safe renderer below. **Download** saves it under its own name, **Replace ficha** and
**Upload ficha** send a `.md` file (`PUT .../card`; a ficha off the template shows the
API's message, which names the missing section or label), **Remove** asks first and
keeps the document, and **Download template** fetches the blank template. Field labels
are in the `card` catalog: Spanish is AYO's template's wording. Word fichas are not
converted here (the server has no docling): `docling-import-files --cards`.

Chunks show **raw by default**: exactly the text that was embedded, so a table or list the
splitter cut is visible as such. "Rendered" (`cview=rendered`) renders each chunk on its
own with the same safe renderer, so a code block cut mid-way stays inside its card.

**Rendering documents safely** (`src/document/Markdown.tsx`; documents are customer
content): raw HTML is never rendered (no `rehype-raw`), `javascript:` links are dropped,
links open in a new tab with `rel="noopener noreferrer"`, and **images are not loaded**
(their alt text shows): a remote image would tell its host who reads the document. Keep
these rules when touching it; `Markdown.test.tsx` checks each. The renderer is loaded on
demand (`React.lazy`), so the Markdown libraries stay out of the main bundle.

## Upload and replace

One dialog (`src/upload/`), loaded on first open: **Upload** on the list (tenant prefilled
from the list's filter) and **Replace** on a document (tenant and `source_key` locked, the
current title prefilled so a rename survives). It sends `POST /admin/documents` as
multipart. Before sending it refuses a file that is not `.md`, is empty, or exceeds
`max_upload_bytes` from `/admin/settings` (skipped when that call fails; the API's `413`
still applies), and checks the tenant as typed. In Upload mode it **warns when the tenant
and `source_key` match a stored document** (one debounced list query, exact `source_key`
only), because the API replaces it silently. `201` and `200 up_to_date` end in a toast and
a refresh of the list, tenants and document; Upload then opens the new document. Errors
keep the dialog and its input: `422` next to its field, `413` on the file, `502` as "nothing
was stored". While sending, Esc and clicks outside do nothing; Cancel aborts and says the
API may still finish indexing.

## Rename, reprocess, delete

On a document (`src/document/`): **rename** in place (pencil or double-click; Enter saves,
Esc cancels; trimmed, 1–200 characters; not optimistic), **Reprocess** as a split button
(normal, or Force from its menu; a `409` says a newer upload won, with Retry in the toast;
`502` says nothing was written), and **Delete**, confirmed by typing the title (the
`source_key` without one); a `404` counts as already gone. Both return to the list as it
was left.

On the list (`src/documents/`): row checkboxes and select-all (indeterminate when part of
the page is selected). The selection is kept across pages and sorts, cleared when the
tenant or the search changes, and never put in the URL. **Bulk delete** is confirmed by
typing `delete N`, lists up to five titles, and sends batches of 100 (each all or nothing);
ids already gone are reported in the toast; if a later batch fails, the dialog says what
was deleted and keeps the rest selected. All writes go through `src/documents/mutations.ts`,
which updates or invalidates the cached data they change.

**Bulk reprocess** (`BulkReprocessDialog`, run logic in `bulkReprocess.ts`): **Reprocess**
in the selection bar, or **Reprocess all N outdated** in the toolbar when the list is
filtered to `status=outdated` (every match, collected 100 at a time on Start, tenant and
search included). There is no bulk endpoint: the dialog calls the single reprocess, one
document at a time, without Force (up-to-date ones are skipped for free). It shows the
progress and the current title; **Stop** takes effect after the current document; the
dialog can't be closed while running, and closing the tab asks first. A `404` (deleted
meanwhile) or `409` (replaced meanwhile) is counted and the run goes on; any other error
(provider `502`, network, `401`) stops it and names the document. The summary counts each
outcome; settled documents (reprocessed, up to date, gone) leave the selection, the rest
stay. The list, tenants and settings are invalidated once, at the end.

## Test search

`/search?tenant=…&k=…&min=…&outdated=1` (`src/search/`, lazy-loaded): a question, the tenants
to search (a popover with their counts; none ticked = all), Top k (1–50, default 5) and,
under Options, a minimum similarity (0–1, a decimal comma is fine) and "include documents
embedded with another model". It sends `POST /admin/search`, always with `debug: true`.

**The question never goes in the URL** (it would reach the browser's history and, behind
the proxy, its access log; the API treats queries as sensitive as documents). The URL holds
only the options of the last search, written when it runs (`replace`, no history entry);
invalid values fall back to their defaults (`searchParams.ts`; its test checks the limits
against `docs/openapi.json`). A search runs only on Enter (Shift+Enter adds a line) or the
button, never while typing: each one is a paid provider call, so it is a mutation, never
refetched or retried, and the button waits while one runs. The form checks the API's
limits itself (the question's length in code points, as the API counts it).

The last search (question, options, response) is kept in the query cache under
`['search', 'last']`, set by hand, never fetched: memory only, cleared with the connection.
So a result's title, which opens the document on its Chunks tab at the chunk's page with
the chunk outlined ("From the search"), comes back to the same results with **← Search**.
The search's URL and the chunk travel in the link's location state, not in the URL.

Shown: a summary (count, scope, the embed/search/total timings) with **Details** (the
embedded query, configs, skipped count); result cards (rank, similarity bar and value,
title, tenant, "Other model" for `embedder_outdated`, heading or "Before the first heading",
`source_key · chunk N`, raw text clamped to three lines with Show more when it has more than
three lines or 260 characters: a rule, not a measurement, so tests need no layout). An
amber banner when `skipped.embedder_mismatch` > 0, with **Include them** (searches again
with `include_outdated`) and **Review outdated documents** (`/documents?status=outdated`).
Empty results: "Nothing reached the minimum similarity" (with "Clear the minimum and search
again") when a minimum was set; otherwise nothing was searchable, so "No searchable
documents" (everything skipped) or "Nothing to search". `422` goes next to its field, `502`
says nothing was searched (Retry), a network failure says the API is unreachable. The
header's health query adds a "provider is down" warning, as in the upload dialog.

## Indexing settings and service status

`/settings` (lazy-loaded): document counts (indexed, outdated by reason, with a link to
the list filtered to `status=outdated` when there are any), the Chunking,
Embeddings and Uploads settings with the environment variable behind each (the fake
provider is flagged), copyable config strings, and a Services card. Read-only: the
settings come from the API's environment.

The header shows one pill from `GET /admin/health`: "All systems ok" (green), the service
that is down (red: "Embeddings down", "Database and embeddings down"), "Checking…" while
the first answer is on its way, or "Status unknown" when it failed. Below `md` only its dot
shows. Its accessible name keeps each service's state ("Service status: database up,
embeddings down"). The popover has the
details and **Check now** (`refresh=true`) in a popover. One query (`settings/healthQuery.ts`)
feeds the header, the Services card and the upload dialog's "provider is down" warning. It
is asked on load and on Check now, never polled; a window regaining focus asks again once
the answer is over a minute old (the API caches its provider check for 60 s).

A document's facts note when its config differs from the current one ("Now differs:
size 800 → 1000"): `settings/configDiff.ts` splits the backend's config strings into their
parts; its test pins the format against `docs/openapi.json`, and an unreadable string falls
back to "Differs from the current settings".

## Test chat

`/chat` and `/chat/:caseId` (`src/chat/`, lazy-loaded; plan, decisions and steps in
`../plans/chat-progress.md`). "Test chat" is the first tab of the navigation; the knowledge
base's pages follow after a divider (`../plans/nav-progress.md`). Connecting still lands on Documents, and a
link to a case survives the connect screen. The page uses the whole window (the shell drops
its width limit on these paths).

The **cases list** (`GET /admin/cases`, every channel): a search on what happens (debounced
300 ms), tenant (those `/admin/tenants` knows, plus the selected one), phase, and
All/Open/Closed. The filters live in memory only, never in the URL: the search is
conversation content. Pages of 20 with **Load more**; a case seen on two pages (updated
in between) is listed once. A row shows the title or "Untitled case", the phase, tenant,
turns, pending actions, an overdue badge from the API's `overdue_actions` (never recomputed),
"Other channel" when there is no web session, and the last update. The list collapses to a
rail (see "Both side panels" below); filters, loaded pages and the collapse survive switching cases (the
page is a layout route).

**A case** (`/chat/:caseId`, `CaseView`; `GET /admin/cases/{case_id}` and its `/turns`): the
title (or "Untitled case"), tenant, turns, cost and tokens from `usage` (left out when not
reported), **Refresh**, and a phase stepper (numbers, checks, the current step with
`aria-current="step"`, words for screen readers; a closed case has every step done and a
Closed badge). The tab title stays "Test chat": a case title is conversation content, and
tab titles reach the browser's history. The conversation (`role="log"`) loads the latest 20
turns (`offset = max(0, turns - 20)`), then **Load earlier turns** steps back by 20, the
last step asking only for what is left. The scroll area is `flex-col-reverse`, so it opens
at the newest turn and keeps its place when older turns are added above (any browser).
Each turn: the user's text as typed (never Markdown), the reply through the safe renderer
(`document/LazyMarkdown`: no raw HTML, no `javascript:` links, no images), "Turn N" with
its time (a button that opens its trace), **Copy** (the reply's text), and "Moved to X (from Y)" when the turn changed
phase (`phase_before`/`phase_after`). Refresh re-reads the case and starts the turns again
from the latest page (a turn added elsewhere lies past the loaded offsets). A case from
another channel or a closed one says it can be read but not continued. A `404` or `422`
reads "This case no longer exists"; other errors offer Retry, and earlier turns that fail
keep the ones shown.

**Sending** (`POST /copilot/messages`, the same admin key; every message is a real, billed
model call, so it is a mutation, never retried). **New conversation** (top of the list, or
the rail) asks for the tenant (those `/admin/tenants` knows; the last one is preselected:
its name is kept in browser storage, `ayo.chat.last-tenant`, with the two column widths:
nothing of the conversations) and
opens `/chat/new` with a new `session_id` (a UUID v4, `crypto.randomUUID` or
`getRandomValues` outside secure contexts) held in the chat page's memory. The first reply
replaces the URL with `/chat/:caseId`; `/chat/new` without a draft offers to start one. An
open web case has a message box under its turns, sending with its `web_session_id`.
Enter sends, Shift+Enter adds a line, an empty message can't be sent. While a turn runs
the message shows as "Sending…" with a typing indicator and the box is disabled. After the
reply the case is read again, the new turn alone is fetched (`offset = turn - 1`,
`limit=1`) and added after the loaded ones, and the list refreshes; the "Sending…" bubble
stays until then (`useSendMessage.ts`). A failed turn stores nothing: the alert above the
box says why and the text goes back in it (`sendErrors.ts`): `409 case_changed` and
`case_closed` offer **Reload case**, `502` and a network failure **Send again**, `422` gives
the API's message, `503` says no model is configured; a `401` returns to the connect
screen as anywhere. Moving to another case while a turn runs doesn't cancel it: the caches
still catch up, but no alert shows on the other case.

**The inspector** (`Inspector.tsx`): tabs beside the chat, from the case already loaded (no
request of its own; it follows the case refetched after each turn). **State**: the four
facts ("Not recorded yet" when empty), then hypotheses, discarded hypotheses (a discard is
its own annotation, not linked to its hypothesis: a note says so), the validated cause and
the evidence, each with the phase it was recorded in and its UTC time. **Actions**: one card
per action (description, owner, due date, status), with an overdue badge from the API's
`overdue` (never recomputed). All of it is plain text, never Markdown, and long words
wrap.

**Both side panels work alike, mirrored** (`PanelToggle.tsx`: `PanelToggle`, `PanelButton`,
`PanelRail`). Each has its toggle at its inner top corner, by the chat: **Hide cases**
(`PanelLeftClose`) and **Hide inspector** (`PanelRightClose`), with `aria-expanded` and a
tooltip. Hidden, each leaves a rail on its page edge with **Show cases** / **Show
inspector** first: the cases rail adds New conversation and the count; the inspector rail
(`InspectorRail`) adds one button per tab (Show state, actions, trace, summary), opening
the inspector on it, with a dot on Actions when the API says an action is overdue. From
1024 px wide (`inspectorState.ts`) the inspector is a column; narrower, it is always its
rail, whose buttons open it as a drawer on their tab (a dialog: Esc closes it, focus goes
back to the button that opened it). The case header has no inspector button. Hidden or not
and the tab chosen live in the chat page's memory, so they survive switching cases, not a
reload.

**Trace** (`TraceTab`, `TraceEntry`): **Case totals** first (the case's `usage`, then the
turns, the case total less the AI summary, and the summary; `trace.ts`), a note on what is
never shown (chunk text, tool arguments, reasoning: the API doesn't return them), then one
collapsible entry per loaded turn, newest first and the newest open. It uses the
conversation's own pages (no request of its own) and shares "Load earlier turns" with the
chat (`EarlierTurns`). An entry: turn, phase or "From → To", calls, cost, duration, badges
for a capped turn, a failed retrieval and refused calls; open, the tool calls (accepted, or
refused with the API's code; `propose_transition` with its target and missing codes;
`search_knowledge` with its query and, when narrowed (R7), its documents, linked, by the
title the turn's retrieved chunks give or else the id, unlinked when deleted), the
retrieved documents with their similarity, model, prompts version, calls, tokens, cost,
duration, time. A retrieved chunk links to its document's Chunks tab at its page, outlined
"From the chat", with **Chat** as the back link (location state `FromChat`, the case path
checked before use; `document/params.ts`); "Changed since" (`chunk_index` null) opens the
document; "Deleted document" has no link. Each turn's **Turn N · trace** opens the inspector
(the column, or the drawer when narrow) on that entry, opened and outlined. Open entries and
the outline are kept per case while tabs switch.

**Summary** (`SummaryTab`): the **structured summary**, built from the case record alone
(`structuredSummary.ts`, no model call; the problem's facts, the validated cause,
hypotheses, discarded ones, evidence, the actions with owner, due date, status and the
API's overdue), then the stored **AI summary** as safe Markdown with its model, time,
version and usage, and a **Stale** note when the case has moved on. **Generate** (or
**Regenerate**) asks first (`GenerateSummaryDialog`): one billed call, to the model named
from `GET /admin/settings`'s `copilot.summary_model` (read when the tab opens and cached
for the session: `useCopilotSettings`, `staleTime: Infinity`, while the Settings page keeps
refreshing the same query), and a warning when no provider key is set. While it runs, a
skeleton and a disabled button, also after leaving the tab and coming back (the mutation
is keyed per case); on success the summary shows at once and the case is read again (its
usage counts the summary now). It is never retried. A failure says why and keeps an
earlier summary (`summaryErrors.ts`: `409 case_empty`, `404`, `502` with its code, `503`,
network). A case without turns can't be summarised.

**Export and Delete** (the case header; read-only cases too). **Export**
(`ExportDialog`, `exportCase.ts`) first reads the turns not loaded yet (`missingRanges`, in
pages of 50, into its own query, so the conversation's paging is untouched), then previews
**Markdown** (header, structured summary, AI summary, every turn) or **JSON** (`{
exported_at, case, turns }`, as the API gave them) and downloads it from the browser
(`lib/download.ts`: a Blob and an object URL; nothing is uploaded) as
`case-<id prefix>-<UTC date>.md|json`, never named after the title. A failed read offers
Retry. **Delete** (`DeleteCaseDialog`) says what goes (turns with messages and traces,
annotations, actions, the AI summary) and that a later message on the session starts a new
case; it is never retried; a `404` counts as deleted; then a toast, back to `/chat`, the
case's caches dropped and the list read again; another error keeps the dialog open.

**Resizing.** The inspector (from its left edge, 320-800 px, default 448, at most 60% of
the row) and the expanded cases list (from its right edge, 240-560 px, default 320, at most
40% of the page) are resized by a handle (`PanelResizer`, `role="separator"` with its
width announced): drag it, or focus it and use the arrows (the one pointing away from the
column widens it), Home and End; a double click restores the default. Each width is kept in
`localStorage` as a number only (`ayo.chat.inspector-width`, `ayo.chat.cases-width`;
`panelWidth.ts`): a stored value out of range reads as the default.

## Routes

`/connect`, `/documents`, `/documents/:docId`, `/settings`, `/search`, `/chat`,
`/chat/new`, `/chat/:caseId`; everything but `/connect` needs
a connection. They are listed in `src/paths.ts`. **No UI route may start with an API path**
(`/admin`, `/health`, `/docs`, `/redoc`, `/openapi.json`): on a shared origin the proxy
sends those to the API. `src/paths.test.ts` reads the API's paths from `docs/openapi.json`
and fails on a clash. A server serving `dist/` must answer unknown paths with `index.html`.

## Commands

```sh
pnpm dev            # dev server with hot reload
pnpm build          # type-check and build into dist/
pnpm check          # everything CI-like: gen:api:check, lint, format:check, typecheck, test
pnpm test           # Vitest once (test:watch to keep it running)
pnpm lint           # ESLint (type-aware typescript-eslint, react-hooks, i18next literals)
pnpm format         # Prettier (format:check only checks)
pnpm gen:api        # regenerate src/api/schema.d.ts from ../docs/openapi.json
```

## API types

`src/api/schema.d.ts` is generated by [openapi-typescript](https://openapi-ts.dev/) from the
API's committed contract, `../docs/openapi.json`, and committed. Never edit it. After an
API change: `uv run python scripts/export_openapi.py` at the repo root, then `pnpm gen:api`
here, and commit both with the change. `pnpm gen:api:check` (part of `pnpm check`) fails
when the file is stale. Requests use [openapi-fetch](https://openapi-ts.dev/openapi-fetch/)
with these types: `useApiClient()` gives the client of the current connection (it sends
`X-API-Key`), and `unwrap(client.GET(...))` returns the data or throws `ApiError`.

`ApiError` (`src/api/errors.ts`) is the one error type: `status` (null when the API could
not be reached, which includes a CORS refusal), `items` (the API's `{"detail": [...]}`),
`type` (the first item's code) and `fieldErrors()` (messages by field, for forms). A body
that is not the API's error format (a proxy's HTML page) becomes one generic item.

## Styling

Theme tokens are CSS variables in `src/index.css`, copied from the prototype and named as
shadcn/ui expects (`primary` is the brand accent `#2f6fed`; shadcn's `accent` is a hover
background), plus `success`, `warning`, `danger-muted` and `link`. Light and dark themes:
`index.html` sets the `dark` class on `<html>` from the system preference. Fonts are
self-hosted (Inter, JetBrains Mono for ids, hashes and configs) via Fontsource.

shadcn/ui components are added as needed with `pnpm dlx shadcn@latest add <component>`
(config in `components.json`; it resolves `@/` through the root `tsconfig.json`, and wrote
into a literal `@/` folder before that was set); they are copied into `src/components/ui/`
and are ours to edit. When `add` asks to overwrite an existing component (a dependency such
as `button`), answer no (`yes n | pnpm dlx shadcn@latest add …`): ours carry changes. The
registry's components import `cn` from shadcn's `cn` package
whatever the config says, and `add` installs it: after adding, point the import at
`@/lib/utils` and `pnpm remove cn`. shadcn/ui is MIT-licensed (<https://github.com/shadcn-ui/ui>, copyright shadcn);
the copied files keep that licence.

## Tests

Vitest with jsdom and Testing Library. [MSW](https://mswjs.io/) intercepts `fetch`: a request
no handler answers fails the test (`onUnhandledFrame: 'error'`), so tests never reach a real
API. `src/test/handlers.ts` answers what every page asks for (`/admin/health`, `/admin/settings`:
a healthy API, from `test/fixtures/services.ts`); a test adds or overrides with `server.use()`.

**Tests that send a file run under happy-dom** (`// @vitest-environment happy-dom` at the top
of `src/upload/UploadDialog.test.tsx`), the rest under jsdom. In Vitest's jsdom environment
`fetch` cannot send a multipart body with a file: its typed arrays come from another realm,
so Node miscounts the body (`RequestContentLengthMismatchError`). happy-dom runs in Node's
own realm; the page is given the mocked API's origin (as behind the production proxy) so it
sends no CORS preflights. Browsers are not affected. The setup also stubs what jsdom lacks
and the UI calls: `matchMedia` and pointer capture (the toaster), `scrollIntoView` (a chunk
opened from a search). An MSW response is single use: build
one per request (`() => HttpResponse.json(...)`), never share an instance.

## Layout

```
index.html            entry; sets the theme class before the first paint
vite.config.ts        Vite + Vitest config, `@/` alias for src/
eslint.config.js      flat config; .prettierrc.json; components.json (shadcn/ui)
scripts/gen-api.mjs   schema.d.ts generation and its --check
src/
  main.tsx            fonts, CSS, React root
  App.tsx             router + connection provider
  routes.tsx          the route tree; paths.ts lists the paths (and paths.test.ts guards them)
  index.css           Tailwind, theme tokens (light and dark)
  api/                schema.d.ts (generated; schema.test.ts checks it at compile time),
                      client.ts (createApiClient, unwrap), errors.ts (ApiError)
  connection/         storage, base URL rules, provider + useConnection/useApiClient, guard
  layout/             AppShell (header, tabs, internal-use banner), ErrorBoundary,
                      ConnectionMenu (host, theme, language, Disconnect), ThemeProvider +
                      ThemeChoices, LanguageProvider (+ languageContext) + LanguageChoices /
                      LanguageToggle (the connect page's), StatusIndicator (pill, popover)
                      + healthSummary
  i18n/               i18next set-up (index.ts, imported first by main.tsx), resources,
                      Catalog type, typed keys (i18next.d.ts), locales/{en,es}/ (catalogs)
  documents/          the list: DocumentsPage, listParams (URL <-> state), queries,
                      mutations (rename, reprocess, delete, bulk delete), useSelection,
                      SelectionBar, BulkDeleteDialog, BulkReprocessDialog + bulkReprocess
                      (the run), fetchAllMatching (every page of a filter),
                      TenantFilter (sidebar + narrow select), DocumentsTable, StatusBadge,
                      status (reasons in words), Pagination
  document/           the detail (lazy-loaded route): DocumentPage, params (URL <-> state, back
                      link), queries, TitleEditor, ReprocessButton, DeleteDialog,
                      FactsPanel, ContentTab + Markdown (safe rendering) + LazyMarkdown,
                      ChunksTab + ChunkCard (outlines a search's chunk), ViewToggle, NotFound,
                      TabError, errors
  upload/             UploadDialog (+ LazyUploadDialog), FileDrop, Field, useUpload (mutation,
                      error placement), useExistingDocument (overwrite warning), validation
  settings/           SettingsPage, queries (useIndexingSettings), healthQuery (one shared
                      query, Check now), ServiceDetails, configDiff ("now differs")
  search/             the test search (lazy-loaded route): SearchPage (form, banners, empty
                      states), searchParams (URL <-> options, request, limits), useSearch
                      (the mutation, the last search in the cache), TenantPicker,
                      SearchOptionsPopover, SearchSummary, ResultCard, format
  chat/               the test chat (lazy-loaded layout route): ChatPage (list beside the
                      case, NoCaseSelected), CasesList (+ CasesRail), CaseFiltersBar, CaseRow,
                      CaseView (+ CaseHeader, PhaseStepper, TurnList, TurnBlock, PhaseMarker,
                      ReadOnlyNotice + readOnly, CaseNotFound), NewConversation (/chat/new) +
                      NewConversationDialog + chatContext (the draft, the inspector), Composer, PendingTurn,
                      SendError + sendErrors, useChatInput, useSendMessage, lastTenant,
                      sessionId, queries (useCases, useCase, useCaseTurns paging back),
                      format (cost, tokens), phases, Inspector (column or drawer) +
                      inspectorState + StateTab (+ events) + ActionsTab + TraceTab
                      (+ TraceEntry, CaseTotals, trace) + SummaryTab (+ StructuredSummary,
                      structuredSummary, GenerateSummaryDialog, useGenerateSummary,
                      summaryErrors), EarlierTurns, ExportDialog + exportCase,
                      DeleteCaseDialog, PanelToggle (toggle, button, rail) + InspectorRail, PanelResizer +
                      panelWidth (the inspector and cases list widths)
  hooks/              useDebouncedValue, useDocumentTitle, useMediaQuery
  components/         CopyButton (feedback, "Copy unavailable" outside secure contexts),
                      ConfirmByTyping
  pages/              ConnectPage, NotFoundPage
  components/ui/      shadcn/ui: button, input, label, card, alert, table, badge (+ success,
                      warning variants), tooltip, skeleton, tabs, dialog, sonner (toasts;
                      without next-themes), checkbox, collapsible, dropdown-menu,
                      alert-dialog, popover
  lib/                utils.ts (cn), format.ts (relative time, UTC time, sizes; per language),
                      theme.ts, language.ts (choice, System, Intl locales), chunkError.ts,
                      download.ts (save a file from the browser; Markdown name and type)
  public/theme-boot.js  applies the theme before the first paint
  test/               setup.ts (jest-dom, MSW, storage and language reset, 3 s async timeout), server.ts,
                      handlers.ts, chatApi.ts (a stand-in for the chat's endpoints),
                      render.tsx (renderApp(path, {connected, language}): router, query client,
                      location probe and Back), fixtures/ (Spanish documents and cases, a procedure
                      in Markdown with a table, links, an image and raw HTML)
```
