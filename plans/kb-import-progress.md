# Docling import milestone: plan and progress

A CLI that converts documents to Markdown with docling and uploads them to the knowledge
base. No spec file: the request (2026-11-26: "scan a folder or pick a file, transform each
document to Markdown into a target folder or next to it, then upload each with our API")
and the decisions below are the agreement.

## Next (resume here)
**K8-K13 are done** (2026-11-30). **Planned, not started: K14** (an experiment: what
docling's enrichments recover from charts, formulas and diagrams; below). Start with its
brief. Other candidates: the real free-tier import with K10's pacing, `--jobs N`, "Open
items".

### Plan: K9-K11, pacing embeddings for Voyage's free tier (proposed 2026-11-30)
**Why.** The full `--reconvert` run (2026-11-30, after K8) failed `02 SPC _ Stadistical
Process Control.md` with `502 embedding_failed`; the server log showed 7 attempts, all
`429`, no `Retry-After`, starting with the first request after a restart. The account is
on Voyage's free tier (no payment method: about 3 requests and 10K tokens per minute, to
be confirmed in the dashboard). `VoyageEmbedder.embed_documents` batches by chunk count
only (`EMBEDDING_BATCH_SIZE=128`) and sends batches back to back: that file is 74 chunks,
~8-10K tokens (chars/4 to chars/3, measured locally), in one request, which uses up or
exceeds a whole minute's budget, so no retry can succeed. K8's picture text made documents
bigger. The alternative, a payment method, needs no code; the user chose to plan this.

**Design.**
1. Batches also capped by estimated tokens (chars / 3, cautious: Spanish Markdown is
   nearer chars / 4). Chunks are ~800 chars (~270 tokens), so one chunk always fits a batch.
2. A process-wide rate limiter (one per embedder, locked: uploads run in worker threads):
   a one-minute sliding window of requests and tokens; it waits before a document batch
   that would exceed either. After each answer it records Voyage's `usage` token count
   instead of the estimate.
3. Queries (search, copilot turns) and the health probe count in the window but never
   wait; they keep their retries within the 10 s query budget.
4. Off by default: unset limits change nothing. Free-tier values go in `.env`.
5. `docling-import-files` gets `--timeout SECONDS` for uploads: a paced 10K-token document
   takes 1-2 min, a 30K one 3+ min, past today's 120 s read timeout.

**Steps** (one commit each, a brief before each):
- [x] K9 (2026-11-30): `EMBEDDING_BATCH_MAX_TOKENS` (unset = no cap): a batch closes at
  the chunk count or the token estimate (`plan_batches`, `estimate_tokens`: chars / 3).
  10 new tests (embedding, settings), startup log line updated.
- [x] K10 (2026-11-30): `EMBEDDING_REQUESTS_PER_MINUTE`, `EMBEDDING_TOKENS_PER_MINUTE`
  (unset = no pacing): `ingestion/rate_limit.py` (`RateLimiter`: slots booked in order
  under a lock, sleep outside it), wired in `VoyageEmbedder` and `build_embedder`; the
  settings refuse a batch cap above the tokens per minute. 23 new tests (limiter,
  embedder, settings), startup log line updated; "Voyage's free tier" in
  `docs/knowledge-base.md`.
- [x] K11 (2026-11-30): `--timeout SECONDS` (float > 0, finite; default 600, was 120)
  for each upload's answer; a `ReadTimeout` fails that file only (`UploadRejectedError`),
  other transport errors still stop the run. 9 new tests.
- [x] K12 (2026-11-30): a failure report at the end of a run: `FAILED      N files:` and
  one `  convert|upload   <path> (<reason>)` line per file in run order, plus `N files not
  attempted (run stopped)` after an abort; else `no failures`. Not in a dry run. 6 new
  tests; 10 assertions read the summary through `summary_line` instead of the last line.
- [x] K13 (2026-11-30): `--threads N` (default: cores minus `SPARE_CORES` = 4, at least
  1) for docling's `AcceleratorOptions`, and RapidOCR on onnxruntime (`OCR_BACKEND`;
  `onnxruntime>=1.32.0` in the `convert` group) for PDFs and images. 11 new tests. Parked,
  to measure on a real folder first: `--jobs N`. Not planned: `--ocr auto|always|never`
  (13x faster on a digital PDF, loses K8's picture text), a lower OCR scale, FAST tables.
- [ ] K14 (asked 2026-11-30): an experiment, local and free: how much of what conversion
  loses can docling's enrichments recover? The user found that the converted Markdown
  misses a lot carried by charts, formulas and diagrams that need context, so documents
  will need manual review and editing; the aim is less of it, not none. Options in docling
  2.153's `PdfPipelineOptions`, none tried yet: `do_formula_enrichment` (formulas as
  LaTeX), `do_chart_extraction` (chart data as tables), `do_picture_description` (a vision
  model describes each picture: the most useful for context, but slow on this machine
  without a GPU; a hosted model would be billed and send documents out, so only with the
  user's OK). Plan: pick 2-3 documents from `knowledge-docs/` rich in charts and formulas
  (e.g. the SPC ones), convert them with each option on its own (`--no-upload`, into the
  scratchpad), and report per option what it adds, the noise, and the time. Then the user
  decides which, if any, become part of `DoclingConverter` (a later step, with its own
  brief); the manual review stays either way. Not billed.

Free-tier `.env` after K10: `EMBEDDING_BATCH_MAX_TOKENS=8000`,
`EMBEDDING_REQUESTS_PER_MINUTE=3`, `EMBEDDING_TOKENS_PER_MINUTE=9000` (a margin under the
limits; check them in the dashboard). Expect about one minute per 9K tokens. A payment
method later: remove the three lines. Tests are mocked (free); an optional real check
(the SPC file to the local API, ~10K tokens of the free allowance) needs the user's OK.

**Agreed (2026-11-30, the user took the recommendations):**
1. Off by default; the free-tier values go in `.env` (defaults tuned to the free tier
   would silently slow a paid account).
2. Queries and the health probe never wait (a chat query during an import may hit a 429
   and fail after 10 s instead of freezing up to a minute).
3. The upload timeout default goes from 120 to 600 s, as well as the new `--timeout`.

## Decisions (agreed 2026-11-26)
1. **A CLI entry point** `docling-import-files` (the user's name), in
   `src/ayo_copilot/docling_import/`, with tests; not a loose script.
2. **docling as an optional dependency group** `convert` (`uv sync --group convert`), so
   the API's install never carries torch. Imported only when a run converts; missing ->
   exit 2 with the install hint. Tests fake the converter and never import docling.
3. **docling defaults**: `DocumentConverter().convert(...).document.export_to_markdown()`,
   images as placeholders, no picture export, no extra options (the user's manual use).
4. **Input:** a file or a folder; flat unless `--recursive`; hidden entries and `--out`'s
   tree skipped. Formats: PDF, DOCX, PPTX, XLSX, HTML/HTM, CSV, AsciiDoc, PNG/JPEG/TIFF/BMP/
   WebP. `.md` files are taken as they are (unless they are a scanned source's output).
5. **Output:** `<stem>.md` next to the source, or under `--out` keeping subfolders. Up to
   date (Markdown mtime >= source mtime) -> skipped unless `--reconvert`. Two sources with
   the same output -> exit 2 before writing anything. Writes are atomic (temp + replace).
6. **Upload (K2):** httpx2 to `--api-url` (default `http://127.0.0.1:8000`), `ADMIN_API_KEY`
   from `.env` (never printed), `--tenant` required, `source_key` = the `.md` file name; a
   source-key clash within the run stops it before uploading. `--no-upload`, `--force`.
7. **Output lines:** paths, actions, statuses, error type + first line of the message
   (capped at 200 chars); never document content. Exit 0 / 1 (some file failed) / 2 (could
   not start). A file with no text extracted counts as failed.

## Decisions (agreed 2026-11-27)
8. **Progress (K3):** a `converting (n/N) <source> …` line before each conversion (N counts
   only the files to convert), every line flushed (`print(flush=True)`), `--verbose`/`-v`
   sets the root logger to INFO (docling's logs). Scanned files of other types are listed
   `skipped (unsupported: .ext)` first (also in a dry run) and counted in the summary;
   `plan_import` returns a `Plan` (items + skipped). No per-page progress bar (no clean
   hook in docling).
9. **Old Office formats (K4):** `--office-converter PATH`, else OnlyOffice's
   `x2t` (`/opt/onlyoffice/desktopeditors/converter/x2t`), else `soffice`/`libreoffice` on
   PATH; convert to the new format in a temporary folder (timeout 300 s, exit 0 + non-empty
   output, the converter's messages never printed), Markdown named after the original;
   `X.ppt` beside `X.pptx` -> the old one is skipped. Without a converter: skipped + hint.
   `--office-converter` names x2t by its file name (`x2t`), anything else is LibreOffice.
   A single old file given by name without a converter is a `PlanError` (exit 2). The
   office line (`old Office files through x2t (PATH)`) prints only when an old file is to
   be converted. `knowledge-docs/` (the user's local customer documents) is git-ignored.
10. **File mode (K5):** `write_markdown` chmods its temporary file before the rename: the
    replaced file's mode if there is one, else `0o666 & ~umask` (read with `os.umask`,
    set and restored: fine in a single-threaded CLI). Files written before K5 keep 0600
    until reconverted; the tool does not touch files it does not write.
11. **Voyage 429s (K6, server side):** the user's import hit `429 Too Many Requests`; the
    embedder's retries (3, waits up to 1, 2, 4 s: about 7 s) ended inside Voyage's
    per-minute window. `VoyageEmbedder` now waits for `Retry-After` when sent (seconds or
    an HTTP date; `parse_retry_after` moved from `llm/openrouter.py` to `retry_after.py`),
    else full-jitter backoff capped at 30 s per wait; `EMBEDDING_MAX_RETRIES` default
    3 -> 6, new `EMBEDDING_RETRY_BUDGET_SECONDS` (60, per request/batch: no wait that
    would end past it). `embed_query` uses at most `QUERY_RETRY_BUDGET_SECONDS` (10 s, a
    constant): search and copilot turns fail fast. One WARNING per retry (status or
    exception type, attempt, delay); after a retry the error says `, after N attempts`.
    Client-side pacing in `docling-import-files`: K7.
12. **`--delay SECONDS` (K7):** float >= 0 (finite), default 0. Before an upload, wait
    what is left of the delay since the last upload that ended `indexed` or rejected
    (413/422/502...); conversion time counts. `unchanged` (no embedding) starts no gap; the
    first upload never waits. A wait prints `waiting     N.N s`. Accepted, and without
    effect, with `--dry-run` and `--no-upload`. No adaptive slow-down after a 429 (the
    server retries: K6). `main()` takes `sleep` and `clock` for tests.

## Decisions (agreed 2026-11-30)
13. **Text inside pictures (K8):** `DoclingConverter.to_markdown` exports with
    `traverse_pictures=True`. docling labels a scanned slide, a diagram or a screenshot as
    a picture; its OCR reads the text in it, but the default export drops picture text, so
    a scanned slide deck (`Calidad Autónoma ESP2012.pdf`) came out as `<!-- image -->`
    placeholders only. The text now follows each placeholder; noise from logos and
    diagrams is accepted. No flag to turn it off. The OCR engine is unchanged: the first
    K8 brief (RapidOCR with `lang=["es"]`) was dropped, because docling's default `ch`
    already loads the same multilingual PP-OCRv6 recognizer as `es` (identical output on 6
    scanned pages; accents read correctly).

## Steps
- [x] K1 (2026-11-26): convert: plan, converter, CLI (`--out`, `--recursive`, `--reconvert`,
  `--dry-run`), docs. 25 unit tests.
- [x] K2 (2026-11-26): upload: `Uploader` (httpx2), rejected vs aborted, source-key clash
  check, summary and exit code, `--tenant`, `--api-url`, `--no-upload`, `--force`;
  21 `MockTransport` tests (46 for the tool).
- [x] K3 (2026-11-27): progress: `converting (n/N)` lines, flushed output, `-v`, skipped
  files listed and counted (`Plan`). 10 new tests (56 for the tool).
- [x] K4 (2026-11-27): old Office formats: `office.py` (`X2tConverter`, `SofficeConverter`,
  `find_office_converter`, `UpgradingConverter`), skip reasons in the plan,
  `--office-converter`. 28 new tests (84 for the tool).
- [x] K5 (2026-11-27): Markdown files get the umask mode (or keep the replaced file's)
  instead of `mkstemp`'s 0600. 3 new tests (87 for the tool).
- [x] K6 (2026-11-27): Voyage retries outlast a rate-limit window: `Retry-After`, 30 s cap,
  60 s budget, 10 s for queries, a warning per retry. 9 new embedder tests.
- [x] K7 (2026-11-27): `--delay SECONDS` between embedded uploads. 12 new test cases
  (99 for the tool).
- [x] K8 (2026-11-30): text inside pictures kept in the Markdown (`traverse_pictures`).
  1 new test (100 for the tool).

## Log
- 2026-11-26, K1: `docling>=2.153.0` in the `convert` group (locked, not installed here:
  it was not needed for the tests). `DoclingConverter` is untested against real docling;
  the first manual run checks it.
- 2026-11-26, K2: decisions refined in the brief: no `--api-key` flag (shell history);
  `ImportSettings` (just `ADMIN_API_KEY`, optional) in `config.py`, like `LLMSettings`.
  401, 404/405 and transport errors abort (exit 2, the rest counted "not attempted");
  413/422/502/other statuses are per file. No client retries: a rerun is cheap
  (`up_to_date`). Read timeout 120 s (the server embeds in the request). Files that were
  already up to date are uploaded too; their line says `unchanged` when the API answers
  `up_to_date`. Only the API's origin is printed (no credentials or path).

- 2026-11-27, K3: the first real run (50 documents under `knowledge-docs/`, by the user)
  showed nothing after docling's "Loading weights" for minutes: a line was printed only
  when a file was done, and docling's own logs are INFO (hidden). That run also showed
  the 2 `.ppt` files being left out silently. OnlyOffice's `x2t <in.ppt> <out.pptx>`
  (OnlyOffice Desktop Editors 10.0) converted one of them in 0.7 s, text intact: the basis
  of decision 9.
- 2026-11-27, K4: real check (no upload): `PDCA ESP 2012.ppt` -> x2t -> docling ->
  Markdown in 10 s (971 words), temporary folder removed. Tests inject the converter
  lookup: this machine has x2t, and the CLI tests must not depend on it.
- 2026-11-27, K5: the 0600 mode came from `mkstemp` (since K1), seen in the K4 real check.
- 2026-11-27, K6: whether Voyage sends `Retry-After` on 429 is not checked (no billed call
  made); both paths are tested. `.env` sets no `EMBEDDING_*` retry value, so the new
  defaults apply after a restart. Not tried against Voyage.
- 2026-11-27, K7: the wait is measured from the end of the previous embedded upload, not
  its start: the server's own retries (K6) already stretch a rate-limited upload.
- 2026-11-30, K8: the question was OCR for Spanish. This install's automatic OCR choice is
  RapidOCR on torch (no onnxruntime, no EasyOCR); with docling 2.153 and rapidocr 3.10 its
  default `ch` resolves to the PP-OCRv6 multilingual recognizer, like `es`, so a Spanish
  setting changed nothing (checked with docling's resolver and on pages 3-8 of the scan:
  same 262 words, same 29 accented letters). The real loss was picture text.
  Real check (`--no-upload`, 6.3 min for both files either way): `Calidad Autónoma
  ESP2012.pdf` (29-page scanned slide handout) went from 0 words (46 placeholders only) to
  1528 words with 134 accented letters; `Poka_Yoke_1711775635.pdf` (10 pages, digital)
  from 318 to 363 words, nothing removed or duplicated, the additions being diagram
  fragments (`0`, `in`, `m`). Noise seen in the scan: logo text (`Actio`, `DDN`) and
  misread drawings (`wll`).
- 2026-11-30, K9: the SPC file (74 chunks) was one request of 10349 estimated tokens; with
  `EMBEDDING_BATCH_MAX_TOKENS=8000` it is two (7886 and 2463; 50 and 24 chunks), checked
  locally with `plan_batches` (no call). Alone, K9 does not stop the 429s: the two requests
  still go back to back (K10). Batches do not enter the embed signature (provider, model,
  dimensions): no document needs re-embedding. Not exposed in `/admin/settings` (an API
  change): see "Open items".
- 2026-11-30, K10: the slot wait happens before the first attempt and the retry budget
  starts after it; retries and queries `record` (count, no wait); a successful answer's
  `usage.total_tokens` replaces the estimate (`_settle`; a missing or odd value keeps the
  estimate). The limiter uses the real clock in the server; tests inject both. Not tried
  against Voyage: the optional real check (the SPC file to the local API with the
  free-tier values, ~10K tokens of the free allowance) waits for the user's OK. Until
  K11, a paced upload can outlast the tool's 120 s read timeout.
- 2026-11-30, K11: writing the brief showed that a read timeout was a `TransportError`,
  so the uploader turned it into `UploadAbortedError`: a paced upload past 120 s would
  have stopped the whole run, not failed one file as K10's docs said. K11 makes it
  per-file and corrects that paragraph. Write and pool timeouts still stop the run.
- 2026-11-30, K13: quality check before switching (16 threads, `--with onnxruntime`):
  pages 3-8 of the Calidad scan 30 s -> 21 s, `Poka_Yoke_1711775635.pdf` 55 s -> 39 s,
  Markdown byte-identical to torch's. End to end through the tool after the change
  (`--no-upload --reconvert`, model loading included): Poka-Yoke in 53 s (145 s with
  docling's defaults, measured 2026-11-30), the same Markdown as K8's run. `DoclingConverter`
  imports onnxruntime first, so a missing package gives the install hint, not a docling
  error mid-run. `main()` builds `DoclingConverter(threads=...)` when no converter factory
  is passed, so the tests' fakes are unchanged.

## Open items
- docling's own Python warnings (`holder.bbox = ...`, RapidOCR) go to stderr; not ours to
  silence.
- `DoclingConverter` ran for real for the first time on 2026-11-27 (the user's run); its
  outcome is not recorded here yet.
- No real upload has been made with the tool (billed embeddings). First one: a local API,
  one small file, with the user's OK.
- Title: the server's default (first `# ` heading, else the file name); no `--title`.
- Uploads are sequential; parallel uploads were not needed.
- K6: the budget is per embedding request (one batch of 128 chunks). A document with
  several batches that are all rate limited can make the server take longer than the
  uploader's 120 s read timeout; the file then fails and a rerun picks it up. If 429s
  persist (e.g. Voyage's low limits without a payment method), use `--delay` (K7).
- K9-K10: `EMBEDDING_BATCH_MAX_TOKENS` and the per-minute limits are not in
  `GET /admin/settings` (which shows `batch_size`): an API change, if the UI should show
  them.
- K10: the limits are per server process (one today); several processes would each
  allow the full rate.
