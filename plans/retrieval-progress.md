# Retrieval quality milestone: plan and progress

The knowledge the copilot retrieves during a conversation, made useful. There is no spec
file: the request ("how can we improve the quality of the retrieved chunks? They all look
useless to me", 2026-12-01), the diagnosis below and the decisions are the agreement. It
follows the test chat's side steps T9-T17 (`plans/chat-progress.md`).

## Next (resume here)
Plan agreed 2026-12-01, extended with R4b, then reshaped on 2026-12-04: R4b-1a showed
vector search already finds the method documents, so R4b-1b, R4b-2 and R4b-3 are dropped
(decision 8), and the fichas become document cards (decisions 9-13, steps F1-F5). R1-R3,
R4b-1a, R4c (code, `draft-13`), F1 (cards), F2 (the card next to retrieved chunks,
`draft-14`) and F3 (the catalog, behind `RETRIEVAL_CATALOG`, off; `draft-15`) are done.
F3b (the 16 ficha documents deleted from the dev branch, 2026-12-06) is done too.
The catalog pair of `ayo-llm-check` scenarios is done too and was run (2026-12-06): the
catalog took both models from 0/5 to 5/5 (log). `RETRIEVAL_CATALOG` is now on by default
(decision 18). **Next**: a manual conversation on the dev branch (billed) to see cards and
catalog at work; R4c's check run (billed) when the user says; R6's other defaults; Q1 (a corpus quality report, free) when the user says; R6b (local reranking, free) after R6a's relabelling; C1 (chunking strategies, billed) after the relabelling, before R4/F4; R7 (a document filter on `search_knowledge`, free to build) when the user says; C2 (small-to-big retrieval, free to build, billed to judge) when the user says; C3 (a multi-level index, billed) after C1 and C2. Before any `compare_search.py` run: the labels of `eval/retrieval/queries.json`
still name 12 deleted fichas (they now count as misses); update them with R6a's blind
relabelling. R4c's check run (billed, now on `draft-15`) when the user says; a manual
conversation on the dev branch with `RETRIEVAL_CATALOG=true` to see cards and catalog at
work (billed).
**To continue R6a** (reranking; decisions 16-17): the 2026-12-05 run was a no-go by the
rule, but the labels are too narrow (the Bosch deck's Ishikawa section counted as a miss;
log). Next for it: **a fresh, broader labelling of `eval/retrieval/queries.json`, done
blind** (by the user or AYO, from the documents' content, without looking at any report),
then the same run again (`python -u … --rerank-only --wide`; billed, ~1-2 cents, ~1 hour
on the free tier; the user's OK) and decision 17's rule. Keep the old labels' results
for comparison (the reports name the run). The new labels then serve F4a and R4 too.
F4a (contextualized embeddings, an experiment; decision 15) after R6a, before R4/F4's
re-embedding.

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
7. **AYO's knowledge base is the company's reference for methods** (the user, 2026-12-01):
   AYO may shape a method differently from the textbook (their templates, names, steps),
   so the copilot should check it before explaining a method, not only when it does not
   know the answer. Haiku skipped searches for textbook questions (answered right), which
   would hide AYO's own conventions. It becomes a guidance step (R4c) **after R4b**, once
   searches find method documents; pushing searches that find nothing would only add
   cost.
8. **R4b-1b, R4b-2 and R4b-3 are dropped** (the user, 2026-12-04, after R4b-1a): vector
   search already finds the method documents for short method queries (14 of 15), the best
   hybrid gains no query, titles are not what is missing and Spanish queries find the
   English documents. `scripts/compare_search.py` stays to measure later changes.
9. **The fichas become document cards** (the user, 2026-12-04). The 16 "fichas" (of 34
   originals) were written to explain a document to the copilot (topic, tags, phase,
   summary, when to retrieve it, how to apply it, limits, related documents), but were
   imported as documents of their own: unlinked to their original, every chunk headed by
   the template's title, template instructions, the review section and a person's name
   embedded, and the cut-off tables of tags, "when to retrieve" and limits dropped by R1's
   junk rule. Instead: a card per document (table `document_cards`: the ficha's Markdown,
   parsed fields in `jsonb`, a parser version), used next to retrieved chunks, in a
   catalog in the cached prompt, and in each chunk's embedded text. Order: R4c, F1-F3, R4
   with F4 (one re-embedding), F5.

10. **A card links to its document by foreign key** (2026-12-04): `document_cards.document_id`
    -> `documents.id`, one card per document, deleted with it; replacing or reprocessing
    a document keeps it. The API names the document (`/admin/documents/{doc_id}/card`);
    only the import CLI matches file names, to find the `doc_id`. Keyed by
    `(tenant, file name)` was ruled out: dangling cards.
11. **Nothing useful is dropped from a ficha** (the user, 2026-12-04): every field is kept
    (section 7's chatbot test questions are the best future input for ranking and
    evaluation) except two people's names and the template's instructions; the whole
    Markdown is stored, so a later parser can read it again.
12. **The A3 form's ficha is skipped** (the user, 2026-12-04): its Word file
    (`Ficha - OPSFRM-10-ARL ….xlsx`, a Word file despite the name, like the other two
    `.xlsx` fichas) has the same text as the 8D Report's ("Report 8D", "AYO / Wallbox");
    AYO is to write the real one.
13. **Fichas maintained in the UI too, and imported with docling** (the user, 2026-12-04):
    F1c gives the UI upload and a downloadable template; F1b extends
    `docling-import-files` rather than a new CLI. The template is AYO's own file
    (`knowledge-docs/Fichas/Plantilla-Template/Plantilla_Ficha_Documento.tmp`, skipped by
    the first import for its extension). A v2 suggestion for AYO, their call: a "Consultas
    típicas" field (3-5 questions the document answers) and "Archivo" holding the exact
    document file name.
14. **F1c in two commits; the template in Markdown only** (the user, 2026-12-04): F1c-1
    the API, F1c-2 the UI. `GET /admin/cards/template` serves `cards/template.md` only:
    AYO's Word file is not committed (a ficha written in Word goes through
    `docling-import-files --cards`). The card's `GET` returns the stored ficha
    (`markdown`) so the UI can show and download it.
15. **Contextualized embeddings are measured before R4/F4's re-embedding** (the user,
    2026-12-05). Voyage's contextualized chunk models (`voyage-context-4`, GA 2026-07)
    embed each chunk with its whole document as context: an automatic version of F4's
    hand-made prefix (the card's topic and tags), and it would cover the 18 documents
    without a ficha too. Expected gain is small: R4b-1a showed vector search already finds
    the method documents (14 of 15 queries); the room is in the expected chunks kept (39
    of 75) and first-hit ranks, and noisy chunks (R4) stay noisy, maybe ranked higher. So
    an experiment (F4a) first, like R4b-1a: same queries, a go/no-go rule fixed before the
    run; its result decides F4's shape (prefix, context model, or both) so R4 and F4 still
    make one re-embedding.
16. **Reranking is measured now, before F4a** (the user, 2026-12-05). R6 had it "ideally
    after R5"; R4b-1a's labelled queries measure it today. It fits what R4b-1a found:
    expected and other chunks have overlapping similarities (0.41-0.69 vs 0.37-0.72), which
    a reranker (query and chunk read together) can separate, and the right documents are
    already in the pool (ranks 3-4 of 20). It can also push down junk that R1 lets through.
    No re-embedding, migration or ingestion change: one call per search, behind a setting.
    Voyage `rerank-3`: $0.05 per million tokens, 200M free (Voyage's pricing page,
    2026-12-05); billed as query tokens times chunks plus the chunks' tokens. If it fixes
    the order, F4a matters less; a wider pool (the best hybrid's held more expected
    chunks: 46 vs 39) may reopen hybrid search (decision 8).
17. **R6a's variants and verdict rule** (the user, 2026-12-05, R6a's brief). Variants on
    the vector pool of 20: `rerank-2.5` plain, `rerank-2.5` with an instruction (in the
    query: Voyage documents instructions for 2.5 only, and multilingual support too, not
    for `rerank-3`), `rerank-3` plain; `--wide`: the best of them on a vector pool of 50
    and on `hybrid-spanish+title`'s pool. **Go** if the best rerank variant, against
    `vector` in the same run, loses no query, keeps at least 6 more expected chunks (of
    75) and improves the first expected rank in more queries than it worsens; latency is
    reported, not judged. A go: the reranker in `search()` behind a setting (off), its own
    step, and F4a and decision 8 looked at again. A no-go closes R6a.
18. **The catalog is on by default** (the user, 2026-12-06, option A of the brief):
    `RETRIEVAL_CATALOG=true`, in both retrieval modes, after the catalog pair's run (0/5
    without, 5/5 with, on DeepSeek V4.1 Flash and Haiku 5.5). Measured in `model` mode
    only; in `engine` mode it only tells the model what exists (~1.6k cached tokens a call
    in the retrieval phases), accepted for one setting without a rule between two, and
    since R6 plans `model` as the default. No `PROMPTS_VERSION` bump (`draft-15` holds the
    text); the log line's `catalog=N` tells turns apart.

19. **F2b: three more card fields next to retrieved chunks; no file in the catalog**
    (agreed 2026-12-06). `key_ideas`, `guide_questions` and `typical_errors` join the card
    excerpt (all 15 cards fill them; they are long: averages of 1,271, 662 and 407
    characters), each cut to 400 like the others; `key_ideas` keeps whole items and ends
    with " · …" when some are left out. The reference intro says to use guide questions and
    typical errors in its own words, one at a time, when they fit, never as a list (T24's
    voice, decision 49 in `plans/chat-progress.md`). Cost: up to ~1,200 more characters per
    card shown, outside the cached part. The catalog shows the title only (the file stands
    in for a missing title), so the model sees no file names to repeat (T24). `draft-17`.

20. **R7: a search narrowed to catalog documents by id, up to three** (agreed 2026-12-10,
    after the 8D search on `draft-18` missed both 8D documents). Each catalog line ends
    with ` · id: <doc_id>`; `search_knowledge` takes an optional `documents`, 1 to 3 of
    those ids, as an `enum` (the provider and our own validation both check it). Ids,
    not titles: exact, checked by the schema, no title matching; one line in the tool
    and the catalog intro keeps them from the user (T24). A list, not one id: "an 8D
    format" fits both a template and a training deck, in one search and one embedding.
    Inside a narrowed search the documents share `RETRIEVAL_TOP_K`
    (`ceil(top_k / n)` each: 5, 3, 2), instead of R1's 2 per document; an open search
    is unchanged. An id outside the catalog is `invalid_arguments` (`documents:enum`): no
    separate `unknown_document` code (the brief's), since the enum makes it a schema
    error like any other; it runs no search and does not count toward the cap. Without a
    catalog (`RETRIEVAL_CATALOG` off, or no cards) the tool is unchanged. The trace keeps
    the `doc_id`s (`documents`, also in `get_case_turns` and the transcript). Only the
    documents with a card can be targeted (18 of 34 on the dev branch).
21. **T29: a document is named by its card's title** (agreed 2026-12-10, after the demo's
    rehearsal on `draft-21`, session `76f736ca`: asked for the 8D material, the copilot
    gave two file names, a code with a version suffix and a name with a long timestamp,
    useless to someone on the floor). 30 of the 34 documents of tenant `ayo` on the dev
    branch have a file name as their stored title (the import keeps it). The card's title
    is AYO's own name for the document. `document_name` (`context.py`): the card's title,
    else the stored title, the file only when neither is there; used by the catalog lines,
    the reference block's chunk headers and the "Ficha de" lines. The file no longer
    appears beside a name in the reference block (T24: no file names). `read_catalog`
    sorts by that name. `base.md`: when the user asks for material, give its title,
    without offering it, and one sentence on what it is and what it is for in this case.
    Not changed: the stored titles themselves (data: rename in the UI, or for Q1), the UI
    (the admin's view keeps the stored title), documents without a card (their stored
    title). `draft-23`.

22. **The queries are relabelled by two models, per section** (the user, 2026-12-10). The
    blind relabelling R6a needs, by a model instead of a person (none of the user, AYO or
    Claude is blind to the reports, Claude least). Each document of the tenant (34, ~460k
    tokens) is cut into sections (consecutive stored chunks under one heading) and graded per
    query in one call per document: 2 answers it, 1 partial, nothing otherwise, with a
    reason; the model sees no search result, report or old label. Two cheap models label
    independently (DeepSeek V4.1 Flash, Haiku 5.5; ~$0.10 together); a section both grade is
    kept at the lower grade, one graded by a single model goes to the user's review
    (decisions 0/1/2) and is left out until decided. Labels per section, not only per
    document: in `compare_search.py` an expected chunk is one from a grade-2 section (a
    file without `sections` works as before), which C1 and F4a need. `expected` lists the
    documents with a grade-2 section. The 15 queries stay; new ones are the golden
    dataset's work. The whole corpus goes to OpenRouter's providers (`LLM_ZDR` off, the
    user's choice), as chunks already do in turns.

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
  together with K14 (docling enrichments, `plans/kb-import-progress.md`) and F4 (one
  re-embedding). Also: R1's rule drops cut-off Markdown tables (pipes and dashes count as
  symbols), seen on the fichas' tables of tags and limits; likely on the originals
  converted from spreadsheets too.
- [x] **R4b** (closed 2026-12-04: R4b-1a done, the rest dropped) Make method queries find method documents (agreed 2026-12-01 after the
  `model`-mode run; see the log). Already in place, so not options: Voyage's
  `input_type: "query"` and the heading breadcrumb in the embedded text. Steps, in order:
  - [x] **R4b-1a** The experiment first (the user, 2026-12-04): `scripts/compare_search.py`
    ranks labelled queries by vector, full-text (`spanish`/`simple`, with or without the
    title) and their fusion (RRF), each through R1's selection. Go for R4b-1b only if the
    best hybrid reaches an expected document for 3+ more queries than vector and loses
    none. Result: **no-go** (log).
  - [-] **R4b-1b** (dropped, decision 8) Hybrid search in the copilot: a `tsvector` column and GIN index (one
    migration, no re-embedding), RRF in `search()`, `/admin/search` unchanged (decision
    2). Only on the user's go; proposed to drop (R4b-1a).
  - [-] **R4b-2** (dropped, decision 8) The document title in the embedded text, in front of the breadcrumb.
    `CHUNKER_VERSION` bump and a re-embedding: **done together with R4**, one bump, one
    billed reprocessing (~3,500 chunks, cents, about an hour on the free tier).
  - [-] **R4b-3** (dropped, decision 8) Queries in both languages (a third of the knowledge base is English):
    the tool's description asks for Spanish and English, or the engine searches once
    per language (one more query embedding per search). Brief to pick one.
  - Reranking (Voyage, billed per search): measured in R6a (decision 16), decided in R6.
- [x] **R4c** The search guidance after R4b (decision 7): the knowledge base is AYO's
  reference for methods and templates; search it before explaining a method and follow
  its way when it differs from general practice, citing the document. `PROMPTS_VERSION`
  bump; checked with the method-question script (billed, the user's call).
- [ ] **F1** Cards (decisions 10-13), in three steps:
  - [x] **F1a** Storage, parser, template, API. `cards/parse.py`: `parse_ficha(markdown)
    -> CardFields` (pydantic; `CARD_PARSER_VERSION`), on docling's Markdown of the Word
    fichas. Every field kept but two names ("Responsable de la ficha", "Revisado por")
    and the template's instruction text; section 3 split into `structure`, `key_ideas`,
    `vocabulary` (term, definition); section 7 kept (review date, chatbot test,
    observations); "No aplica" and `[…]` stored empty and counted. Strict: a missing
    section or required field, or an unknown section or label, is `422 invalid_card`
    naming it. `cards/template.md`: AYO's blank template
    (`Plantilla_Ficha_Documento.tmp`, a Word file) through docling; a filled copy must
    parse with every field set (the parser and the template share one definition).
    Migration 0006 `document_cards` (`document_id` primary key, foreign key `on delete
    cascade`; `source_key`, `markdown`, `fields` jsonb, `parser_version`,
    `content_sha256`, `updated_at`), `SCHEMA_REVISIONS`. `PUT` (201 created / 200
    replaced; 404 `document_not_found`, 413, 422 `invalid_card`), `GET` (404
    `card_not_found`), `DELETE` (204) on `/admin/documents/{doc_id}/card`. Card text never
    logged. The ficha documents stay in search until F2 and F3. No billed call.
  - [x] **F1b** `docling-import-files --cards DIR [--card-map FILE]`: fichas converted
    like documents (Word, the misnamed `.xlsx`, `.md`), sent to the card endpoint after the
    documents; the document by `--card-map`, else the file name (prefix "Ficha de
    documento_" / "Ficha – " / "Ficha - " dropped, `.pdf` -> `.md`, case ignored; 14 of
    16), else unmatched and skipped; `doc_id` = `make_doc_id(tenant, name)`; 404 / 422 in
    the failure report; `--dry-run` lists the pairs; a ficha with the same text as
    another is skipped (the A3 form, decision 12); a warning when a "Ficha…" file is
    uploaded as a document. Then the dev-branch import (free: cards are not embedded).
  - [x] **F1c-1** The API for the UI (decision 14): `has_card` on `Document` (list, detail,
    rename) and as a list filter; `markdown` in the card's `GET`; `GET
    /admin/cards/template` (the Markdown template, as a download).
  - [x] **F1c-2** The admin UI: a Card tab on the document page (the fields by the
    template's sections, the unfilled ones, the ficha rendered or raw, download, upload
    `.md`, replace, remove, the template), a card icon and a with/without filter in the
    list. The server has no docling: Word fichas go through the CLI.
  - The ficha documents leave search in F3b, after F2 and F3.
- [x] **F2** The card next to retrieved chunks: once per document in the reference block
  (what it is, how to apply it, its limits). A few hundred tokens a turn.
- [x] **F3** A catalog of the knowledge base in the cached prompt: one line per document
  with a card (title, topic, when to retrieve it), ~1.5-2.5k tokens. `PROMPTS_VERSION`
  bump.
- [x] **F3b** Remove the ficha documents from the knowledge base (after F2 and F3, once
  their content reaches the copilot through the cards). List the `Ficha…` source keys of
  tenant `ayo` on the dev branch and check each has its card (the A3 form's ficha has
  none: wrong anyway, decision 12); then a bulk delete (UI or `POST
  /admin/documents/delete`) with the user's OK (a deletion on a remote database). No
  code. Then `compare_search.py` again, its labels updated (some expected documents were
  fichas), to check search did not get worse.
- [ ] **F4a** Contextualized embeddings, an experiment (decision 15), brief first. A
  script beside `compare_search.py` (reads only, changes nothing stored): each document's
  stored chunks, in order and with today's embedded text, sent per document to Voyage's
  contextualized embeddings endpoint (`voyage-context-4`, 1024 dimensions,
  `input_type`), kept in memory; the 15 labelled queries embedded with the same model;
  exact cosine in Python over the ~3,500 vectors; the same `select_chunks` (pool, top 5,
  at most 2 per document). Compared with `vector` (`voyage-4`, the stored vectors):
  queries hit, expected chunks kept, first expected rank per query; report in
  `eval/retrieval/` (git-ignored, no chunk text). To check in the brief: the request
  limits (~120k tokens a request, 32k a chunk; documents over them split or listed),
  today's price (a third-party table says $0.12 per million tokens: confirm on Voyage's
  page; Voyage's pricing page lists the model in the 200M-token free tier), the token
  total of the tenant's chunks. Billed (the whole knowledge base once plus 15 queries:
  expected free or cents; the user's OK). The
  go/no-go rule agreed in the brief, before the run (a proposal: no query lost, and at
  least +6 expected chunks kept or more first ranks better than worse). Optionally a
  third variant: the card's prefix (F4) with `voyage-4`, to compare the two ways. No
  change to the service.
- [ ] **C1** Chunking strategies, an experiment (the user, 2026-12-06), brief first,
  **after R6a's blind relabelling** and before R4/F4's one re-embedding (the winner ships
  in it). A script beside `compare_search.py` (reads only, changes nothing stored): each
  document's stored Markdown re-chunked by each variant, embedded in memory with
  `voyage-4`, the same queries, exact cosine, `select_chunks`. Variants: today's chunker
  (800/80, the baseline, from the stored vectors); bigger chunks (e.g. 1,500 and 2,500
  characters); small neighbouring sections merged under their parent heading (slide decks:
  a heading per slide); semantic chunking (a split where consecutive sentences'
  similarity drops; sentence vectors from `voyage-4` or a local model, settled in the
  brief). A size-neutral metric agreed in the brief, before the run ("expected chunks
  kept" favours small chunks): e.g. expected characters among those kept, or queries hit
  within a fixed character budget; queries hit and first expected rank as today. The
  go/no-go rule in the brief. Billed: one embedding pass of the knowledge base per variant
  (cents or the free allowance; slow on the free tier's 429s; the user's OK). Can share
  F4a's in-memory scoring code. A go: the chunker change in R4 (`CHUNKER_VERSION` bump).
  **Per shape** (the user, 2026-12-06): the documents grouped by Q1's shapes and the
  variants scored per group, so the outcome can be a strategy per shape (e.g. slides as
  units, merged up to a size, for decks; bigger chunks for prose; tables split by rows
  with the header row repeated in each chunk). The shape is detected from the Markdown,
  not the original extension (the server only gets Markdown, and many PDFs are exported
  decks); a `source_format` upload field only if detection proves unreliable (an API
  change). Shipped in R4: the shape's profile counts in the chunker descriptor, so a
  changed profile reprocesses the document. Q1 first (shapes counted).
- [ ] **C2** Small-to-big retrieval (hierarchical, at retrieval; the user, 2026-12-06),
  brief first. Search stays on today's chunks; each kept chunk is expanded, in the
  reference block, to its neighbours or to its section's chunks (`chunk_index` and
  `heading` are stored: one SQL read, no re-chunking, no re-embedding, no migration).
  Behind a setting, off by default. To settle in the brief: neighbours (±N) or the whole
  section (the same heading path); a character budget per expansion and per reference
  block, with R1's cap per document; overlapping expansions of two hits merged once; the
  card (F2) still once before a document's first chunk; how R7's filtered search uses it.
  Measured on the copilot's answers, not on rankings (`compare_search.py` cannot see it):
  `ayo-llm-check` scenarios (a method question whose answer spans two chunks) and the
  manual scripts, with the setting off and on (billed, the user's OK). Prompt cost per
  turn reported (the reference block is in the uncached part). Weighed with C1: bigger
  chunks ship in R4's re-embedding, this without one. Not planned: summary trees
  (RAPTOR-style), the cards cover the document level.
- [ ] **C3** A multi-level index, an experiment (the user, 2026-12-06), brief first,
  **after C1 and C2** (run only if they leave in-document retrieval short). Searchable
  section summaries beside today's chunks (the levels' mapping: the document level is the
  card, F2/F3; bigger content chunks are C1; the links between levels are C2; figure
  descriptions are K14). A script beside `compare_search.py` (reads only, changes nothing
  stored): one summary per section (the same heading path), written by a cheap model,
  embedded in memory with `voyage-4`; the same queries, a summary hit counting for its
  section's document; scored against today's chunks alone and against chunks plus
  summaries (the metric of C1, size-neutral). A variant: table summaries (a model-written
  line before each Markdown table). Summaries kept in the git-ignored report folder for a
  look at their quality (they carry document content). Billed: the generation (sections
  counted in the brief; a cheap model, cents) and their embeddings (the free allowance);
  the user's OK. The go/no-go rule in the brief. A go: its own steps, a migration
  (summaries as a level of `chunks` or their own table), the summaries' model and prompt
  in the signature (a change regenerates them), what a summary hit hands the model (the
  summary or its section's chunks, C2), the cap per document across levels, AYO's review
  of the summaries (as F5's drafts), and the embeddings in R4's one re-embedding.
- [ ] **F4** The card's topic and tags in each chunk's embedded text (contextual
  embeddings): with R4, one `CHUNKER_VERSION` bump, one billed re-embedding; the card
  then counts in the embedding signature. Measured with `compare_search.py` before and
  after, with queries the fichas say each document answers.
- [ ] **F5** Fichas for the 18 originals without one: drafted by a model from the
  Markdown on the same template, reviewed by AYO (billed, cents).
- [ ] **R5** Measure (option D): a small Spanish evaluation set (10-15 questions with the
  documents expected) run through `/admin/search`. **Blocked**: S3's case format is to be
  agreed with ayo (decision 10 in `plans/search-progress.md`); unpark only when the user
  says so. Needed before a similarity threshold or reranking.
- [ ] **RL** The relabelling by a model (the user, 2026-12-10; decision 22). Before R6a's
  rerun, R6b, C1 and F4a. **RL1** done 2026-12-10 (`scripts/label_queries.py`, section
  labels in `compare_search.py`). **RL2** (billed, ~$0.10, the user's OK): `label` with
  `deepseek/deepseek-v4.1-flash-1017` and `anthropic/claude-haiku-5.5`, then `merge`, an
  agreement summary in the log. **RL3**: the user reviews the disputes (`review-*.json`),
  `merge --review`, the new file becomes `queries.json` (the old one kept as
  `queries-2026-12-04.json`).
- [ ] **R6a** Reranking, an experiment (decision 16), before F4a. Run 2026-12-05: **no-go by
  decision 17's rule** (log). Open: a blind, broader relabelling, then a rerun (the user,
  2026-12-05; "Next" above). Rerank
  variants in `scripts/compare_search.py` (still reads only): each query's `vector` pool
  (and the best hybrid's, `hybrid-spanish+title`) reranked by Voyage's rerank endpoint
  (`rerank-3`; `rerank-3-lite` as a cheaper variant if worth it), with and without an
  instruction (Spanish or English, e.g. prefer how a method is applied over tables of
  contents, lists or labels), then the same `select_chunks` and metrics: queries hit,
  expected chunks kept, first expected rank. Optionally a wider pool (40) to see whether
  reranking gains from it. The report keeps titles, headings and scores only (no chunk
  text); the reranker's latency per call recorded. To check in the brief: the request
  limits, the chunks' token sizes (the cost estimate assumes ~500 tokens a chunk, so ~10k
  tokens a rerank), the free tier on our key. Billed (15 queries times the variants, a
  few hundred thousand tokens at most: inside the free allowance; the user's OK). The
  go/no-go rule agreed in the brief, before the run. If go: the reranker in `search()`
  behind a setting (off by default), as its own step.
- [ ] **R6b** Local reranking, an experiment (the user, 2026-12-06), brief first, **after
  R6a's blind relabelling** (judged on the new labels, beside `rerank-2.5`). Local
  cross-encoder variants in `scripts/compare_search.py` (still reads only) behind the same
  reranker interface (pool split, scores per chunk), on onnxruntime (no torch), in an
  optional dependency group. Candidates, licences and sizes confirmed in the brief:
  `BAAI/bge-reranker-v2-m3` (~568M), `Alibaba-NLP/gte-multilingual-reranker-base` (~300M),
  `Qwen/Qwen3-Reranker-0.6B` if it runs without torch; not `jina-reranker-v2-base-multilingual`
  (non-commercial licence). Same metrics and decision 17's rule against `vector`; latency
  per query on this machine's CPU reported. Free (no Voyage call for the reranks; the
  query embeddings as before). Expectation: likely weaker than `rerank-2.5` in Spanish;
  the gains are no cost, no free-tier 429s, wider pools. A go: the reranker in `search()`
  behind a setting (off) as its own step; the server's CPU is unknown while D1 is parked.
- [ ] **Q1** A corpus quality report, a measurement (the user, 2026-12-06), brief first.
  `scripts/corpus_report.py` (reads only, no billed call: the stored Markdown, chunks and
  vectors), per tenant: exact duplicates (documents sharing `content_hash`, identical
  normalized chunk text across documents); near-duplicates (chunk pairs of different
  documents above a cosine threshold, exact over the stored vectors; optionally shingle
  Jaccard on the text), per document the share of chunks with a near-twin; noise (R1's
  `is_low_content` reused, lines repeated across many chunks such as page headers,
  table-of-contents and table-only chunks, OCR-garbage ratios); PII counts by type
  (regexes for emails, phones, DNI/NIE, IBAN; Presidio with a Spanish model only if the
  brief agrees on the dependency, in an optional group); phrases addressed to a model
  (prompt-injection heuristics); each document's shape (deck-like, prose, table-heavy;
  from the Markdown: average section length, the share of table lines, `<!-- image -->`
  placeholders; the rule in the brief), to see whether per-shape chunking (C1) is worth
  it. Console: `doc_id`, chunk index and counts only; the
  report in `eval/corpus/` (git-ignored: it names documents). No toxicity classifier (a
  methods corpus). Filters (at upload or in search) only after the numbers, each a step of
  its own.
- [x] **R7a** done 2026-12-10 (decision 20, `draft-20`); **R7b** done 2026-12-10 (the
  Trace tab shows a search's documents). The original entry:
- [ ] **R7** A document filter on `search_knowledge` (the user, 2026-12-06), brief first:
  narrowing a search to a document of interest the model picked from the catalog. An
  optional `document` argument next to `query`; the engine resolves it to a `doc_id` and
  passes `doc_ids` to `search()` (already supported; exact filtered search, ADR 0002). No
  migration, no re-embedding. To settle in the brief: how the model names the document
  (the catalog shows titles only, decision 19 and T24: an exact catalog title resolved by
  the engine, or a short id per catalog line, which changes the cached prompt); a name
  that matches no catalog document (a refusal code in `argument_errors`, or a search of
  the whole base with a note); R1's `RETRIEVAL_MAX_PER_DOCUMENT` (2) lifted inside a
  filtered search, or the filter returns two chunks at most; only documents with a card
  are in the catalog (15 of 34), so only they can be targeted. The filter in the turn's
  trace and the inspector (a title, not customer text). `PROMPTS_VERSION` bump (the tool
  description and the catalog hint); an `ayo-llm-check` scenario (a method question
  searched within its document; new id). Checked with the scenarios' billed run when the
  user says.
- [ ] **R6** Decide: the default `RETRIEVAL_MODE`, `RETRIEVAL_PHASES` (today only
  `analyse`), a threshold, reranking. Done: `RETRIEVAL_CATALOG` on (decision 18). Each a small step of its own, after R3-R5.
  Proposed default after the runs: `model` (`engine` adds ~35% prompt cost and noise).

## Open items
- **No golden dataset yet** (the user asked, 2026-12-06). What exists: `eval/retrieval/
  queries.json` (15 queries, 51 expected documents; document-level, narrow, 12 labels
  name deleted fichas; ours, not AYO's), the 22 `ayo-llm-check` scenarios (behaviour, not
  answers), `eval/scripts/` (3 manual scripts, judged by reading). No expected answers
  anywhere. The real set is S3-S5 in `plans/search-progress.md`, parked until the format
  is agreed with AYO (decision 10 there); R5 waits on the same. Most new steps need it:
  R6b, C1, C3 (rankings: better labels), C2, R7 (answers: expected answers). Proposal:
  R6a's blind relabelling as its seed (done by AYO if possible: every document, ideally
  every section, that answers each query); grown with AYO to 50-100 questions, each with
  the question in an operator's words, the relevant documents and sections (`must_contain`
  strings), 2-4 key points a right answer holds (for an LLM judge), the method or phase;
  sources: the cards' guide questions (F2b) and the manual scripts. Next: a one-page
  format proposal with examples for the user to take to AYO, when the user says.
- **No search or catalog in understand** (2026-12-10, R7's live check): asked "¿cómo
  sigo con el 8D? ¿Tenéis algún ejemplo o formato?" while the case was still in understand,
  the copilot outlined D1-D8 and said "Plantilla concreta no tengo aquí a mano", though the
  knowledge base has two 8D documents (`RETRIEVAL_PHASES=challenge,analyse,action`). A
  product question: the search (or only the catalog) in understand, for material asked
  for, without method talk before the problem is defined. Not planned; the user's call.
- **Where to find a named document** (T29, 2026-12-10): asked "pásame el primero", the
  copilot said it cannot attach the file and gave the template's structure instead. We do
  not store where an original lives (a shared drive, an intranet link), so it cannot say
  where to get it. A product question: a link field on the card (the ficha has none
  today), shown with the name. Not planned; the user's call.
- **Stored titles are file names** (T29): 30 of 34 on the dev branch. The copilot now
  uses the card's title; the 16 documents without a card still show their stored one.
  Renaming is data work (the UI's rename, or the import taking the first heading): fits
  Q1's corpus quality report.
- A query embedding took 5.7 s in one turn (`embed_ms=5687`, Voyage free tier: the rate
  limiter or a slow answer); not looked into (also in `plans/chat-progress.md`).
- **R1's junk rule misses a number grid with a few words at the end** (`DMAIC - Measure`,
  "Value Stream Mapping": "1 seg 0,05d 1 seg 0,05d … Tasa de servicio baja …") and a list
  of process-step labels ("El Flujo convertido a VSM"): two of the five chunks of every
  `engine` turn in the R3 comparison. For R4.
- **Haiku rarely searches**: it answers well-known methods (OEE losses, an F test) from
  its own knowledge, which was right both times. Searching pays only for AYO's own way
  of working; the guidance changes in R4c (decision 7), after R4b.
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
- **A `model`-mode run with method questions (2026-12-01, billed, the user's OK; case
  `9b99048d…`, Haiku 5.5, `draft-9` with T18, `RETRIEVAL_PHASES=challenge,analyse,action`,
  7 turns, USD 0.011).** A script with a method question per phase. Turn 2 (OEE:
  availability or performance?): no search, answered right from general knowledge,
  though the knowledge base's "micro paradas" chunk had it. Turn 4 (which method?): one
  search, a good query ("análisis de paradas repetitivas por atasco tras un cambio en el
  proceso": short, no case data); 5 chunks at similarity 0.41-0.44 (OEE micro stops, the
  34% availability example, two SPC run rules, an A3 fragment), none useful; the reply
  said the knowledge base had nothing specific. Turn 6 (statistics to compare the
  variation?): no search, F test / Levene from general knowledge. Diagnosis: method names
  sit in document titles (not embedded) and some documents are English; short queries
  against long slide chunks score near noise. Hence R4b (plan above). Other findings
  (`plans/chat-progress.md`): the hop guard's first live refusal, leaked in the reply; T18
  checked live (no doubled reply); a third run where Haiku would not validate the cause.
  The action steps (8D, Poka-Yoke questions) were not run.
- **R4b-1a (2026-12-04, billed: 15 Voyage query embeddings, a few hundred tokens): hybrid
  search measured before building it.** `scripts/compare_search.py` (reads only; the
  `tsvector` built inside the query, no migration): for each query, `vector` (today's
  search), four full-text variants (`spanish`/`simple`, the heading and text, with or
  without the title at weight A; the query's lexemes ORed, `ts_rank_cd`) and each fused
  with `vector` by RRF (k=60); every ranking a pool of 20 through `select_chunks` (top 5,
  at most 2 per document). 15 Spanish method queries (the stored `search_knowledge` query
  of `9b99048d…`, the run's other method questions, method names in short sentences),
  expected documents labelled from the 50 titles **before** the run. Queries and report
  git-ignored in `eval/retrieval/` (they name the documents). Voyage's free tier refused
  the first request of each minute: the script pauses 65 s and retries (about 6 minutes).

  | Variant | Queries hit (of 15) | Expected chunks kept (of 75) |
  |---|---|---|
  | vector | 14 | 39 |
  | fts-spanish | 11 | 31 |
  | fts-spanish+title | 13 | 40 |
  | fts-simple / +title | 9 / 10 | 18 / 30 |
  | hybrid-spanish | 13 | 39 |
  | **hybrid-spanish+title** (best) | 14 | 46 |
  | hybrid-simple / +title | 10 / 14 | 30 / 40 |

  Against the best hybrid, vector's first expected chunk is lower for 4 queries (5 whys
  4->1, action plan 5->1, the stored query 3->2, validating a cause 4->3) and higher for 2
  (Ishikawa 1->3, DMAIC measure 1->2). Both miss PDCA, where the labels were narrow: vector
  found "Problem Solving VS PDCA" in `Dinámicas A3` and two problem-solving courses. Labels
  are conservative elsewhere too (the Bosch deck's "Cause-Effect Diagram (Ishikawa)" was not
  labelled), so vector does at least this well.
  **Verdict by the agreed rule: no-go** (0 more queries hit, against 3 needed; it never
  could reach 3 with vector at 14). What else it shows:
  - **The R4b diagnosis was wrong.** Similarities of 0.41-0.44 are not noise with
    `voyage-4` queries: expected chunks score 0.41-0.69, the others 0.37-0.72, fully
    overlapping (so no similarity threshold either, R6). The stored query's pool already
    held `03 OEE` ("Estructura Rendimiento") and `03 Problem Solving` ("Pérdida
    Esporádica") at ranks 3-4: the run's "none useful" was about the chunks' content, not
    about finding the wrong documents.
  - **Titles are not the bottleneck** (R4b-2's premise): vector finds the right documents
    from the chunk text alone; titles help full-text only.
  - **English documents are found by Spanish queries** (R4b-3's premise): poka-yoke kept
    4 English chunks (similarity 0.64-0.69), Ishikawa the Bosch deck, validating a cause
    and the action plan the `8D_Training`. Voyage is cross-lingual.
  - So the gap is what R4 (cleaner chunks) and R4c (the model actually searching) are
    about, not R4b. Proposal for the user: drop R4b-1b, R4b-2 and R4b-3; the script
    stays to recheck any later change (after R4's re-embedding, for one).
- **R4c (2026-12-04): the search guidance after R4b-1a (decision 7).** `SEARCH_GUIDANCE`
  rewritten (still only when `search_knowledge` is offered): the knowledge base is AYO's
  reference for methods, tools and templates, and AYO may apply a method its own way;
  search before explaining, proposing or applying one (5 porqués, Ishikawa, 8D, A3, OEE,
  SPC, the action plan), even a well-known one; follow AYO's way when it differs and name
  the document; the query is the method's name in a few words, no case data (example
  «cómo aplicar los 5 porqués», the shape that hit in R4b-1a, instead of an incident-like
  one); no search to record facts, greet or confirm, nor the same method twice in a turn;
  nothing useful: say so briefly and go on. Gone: "No busques en cada turno, solo cuando te
  haga falta", which the R3 runs suggest Haiku read as "rarely". The `search_knowledge`
  description says the same. `PROMPTS_VERSION` -> `draft-13` (`.env.example` was still at
  `draft-9`). Phase prompt files and the defaults (`RETRIEVAL_MODE=engine`,
  `RETRIEVAL_PHASES=analyse`) unchanged; `engine` mode's prompt unchanged. Docs:
  `copilot.md`, `configuration.md`. Tests: the guidance's rules and the tool description.
  `ayo-llm-check`: its scenarios never offer `search_knowledge` and the runner cannot
  answer one (the engine runs searches, not `execute_tool`), so nothing they see changes
  but the version. Follow-up **R4c-2**: the runner answers `search_knowledge` with a
  canned result; scenarios `analyse_method_search` (a method question: a search expected)
  and `analyse_no_search_for_facts` (a fact: none). Decisions 8 and 9 and steps F1-F5
  recorded here. The check run (billed, the user's call) is next: the 2026-12-01
  method-question script on `draft-13`, with the action questions (8D, poka-yoke), Haiku
  5.5 and optionally DeepSeek v4.1 Flash, about USD 0.01-0.02 each.
- **F1a (2026-12-04): document cards, storage to API (decisions 10-13).** `cards/`:
  `template.py` (the template as data: seven sections, 31 table rows and the field each
  fills, `None` for the two names; section 3's three parts; required `title`, `topic`,
  `summary`), `template.md` (AYO's `Plantilla_Ficha_Documento.tmp`, a Word file, through
  `DoclingConverter`, unchanged), `model.py` (`CardFields`, 32 fields + `unfilled`, `Term`;
  also the API schema), `parse.py` (`parse_ficha`: docling's escapes undone, the text before
  section 1 and the instruction paragraphs of sections 3 and 4 dropped, tables by label,
  section 3 split into summary and parts, list items with continuation lines, vocabulary
  as `**Term:**`, `**Term**:` or `Term:`, tags split on commas; "No aplica" empty, `[…]`
  empty and in `unfilled`; strict errors name the section, label or part, never the
  content; `CARD_PARSER_VERSION` 1), `store.py` (`put_card`: parsed before the
  transaction, the document locked `for key share`; `read_card` / `remove_card` tell a
  missing document from a missing card). Migration 0006 `document_cards` (plus
  `created_at`, a check that `fields` is an object), `db/cards.py` (upsert with
  `xmax = 0` for created, `updated_at` moves only on a change). `routers/cards.py`, tag
  `cards`: `PUT` (201 / 200; 404 `document_not_found`; 413; 422 `invalid_card`,
  `file_extension`, `file_encoding`, `file_empty`, `source_key_invalid`), `GET` and
  `DELETE` (404 `document_not_found` / `card_not_found`). The card's `source_key` is the
  ficha's file name. Checked locally on the 16 real fichas (not committed: AYO's content):
  all 16 parse, 154 vocabulary terms (all with a definition), gaps as seen by eye (the
  review fields in all, "Archivo" in 10, the version in 5). Docs: README (endpoints,
  layout), `knowledge-base.md` ("Document cards"), `CLAUDE.md` (layout, the
  `CARD_PARSER_VERSION` convention). OpenAPI and `schema.d.ts` regenerated. Tests: the
  parser on an invented ficha (`tests/fixtures/ficha_sellado.md`: both heading styles,
  both bold styles, escapes, placeholders, "No aplica", names dropped) and nine ways off
  the template; the template against `SECTIONS` (sections, labels, parts; blank is not a
  card; filled sets every field; the model's fields equal the template's); migration
  0006 (one per document, cascade, the checks, downgrade); the store (create, replace,
  same again, unknown document, a bad ficha keeps the old card, missing document vs card,
  remove, kept on re-upload, gone with the document, no content in the logs); the API
  contract (every status) and error types. No billed call.
- **F1b (2026-12-04): `docling-import-files --cards DIR [--card-map FILE]`.** New
  `docling_import/cards.py` (pure): `card_name` (prefix "Ficha de documento_" / "Ficha - "
  / "Ficha – " / "Ficha_" dropped, case ignored; then a document extension left in the
  name; `.md`), `load_card_map` (an object from a ficha's stem to a `source_key` or null),
  `unused_map_keys`, `same_text_groups`, `match_cards` (map, then name; names compared
  casefolded after NFC; outcomes matched, skipped by the map, skipped as identical,
  unmatched, shared). `upload.py`: `Uploader.list_documents` (paged by 100) and `put_card`
  (201 created / 200 stored; `document_not_found`, 422 and 413 rejected per ficha;
  401 and a 404 that is not `document_not_found` abort). `plan.py`: `plan_import(...,
  exclude=)` (the cards folder left out of PATH's scan). `cli.py`: PATH optional with
  `--cards`; `--card-map` needs `--cards`; fichas planned like documents (under `--out`,
  in `<out>/<cards folder>/`); a `Ficha…` document gets a warning, an unused map key too;
  after the documents, `_run_cards` converts the fichas, lists the tenant's documents
  once, matches and stores each (`card created` / `card stored` / `card skipped` /
  `card failed` lines, a `N fichas: ...; cards: ...` summary, failures in the report, exit
  1 on a failed card, 2 when stopped); `--dry-run` previews the matches against the list
  and this run's documents (names only without a key). Deviations from the brief, both
  small: two fichas for one document fail at matching (after the documents are uploaded,
  since a ficha's document may come from this run) instead of stopping the run before
  anything is sent; and a ficha the map skips no longer counts as a twin, so skipping the
  wrong one of an identical pair stores the other (found by checking the real fichas: the
  first version skipped the 8D Report's ficha too). Checked locally (read-only, free)
  against the dev branch's document names: without a map 12 match, 2 unmatched (8D
  Training, Toyota), 2 skipped as identical; with `knowledge-docs/card-map.json` (git-
  ignored: the two names and the A3 form's ficha as null) 15 match and the A3 form's is
  skipped. Docs: `knowledge-base.md` ("Fichas: `--cards`", linked from the cards
  section), README, `development.md`, `CLAUDE.md`. Tests: the name rules (both dashes,
  `_`, an extension left, no prefix), NFC and case, the map (match, null, case-insensitive
  keys, unused keys, bad files), unmatched with the name looked for, shared, identical
  and resolved by the map; the uploader's paging, card statuses and an unreachable API;
  the CLI against a fake API (cards only, a second run, documents then cards, the folder
  kept out of `-r`, the `Ficha…` warning, the map, identical fichas, unmatched and 422
  failing alone, a wrong key stopping, the dry run with and without a key, `--out`, the
  argument checks, no ficha content or key printed). F3b added to the plan (deleting the
  ficha documents after F2 and F3). No billed call.
- **F1b, the dev-branch import (2026-12-04).** With the user's OK: `alembic upgrade head`
  on the dev branch through the direct endpoint (0005 -> 0006; nothing dropped), the API
  run locally against it, a `--dry-run` (15 would store, 13 by name and 2 by the map; the
  A3 form's ficha skipped by the map), then the run: `cards: 15 created, 1 skipped`, no
  failures, free (no embedding). Checked read-only: 15 cards on 15 documents, parser
  version 1, 148 vocabulary terms, 44 fields left `[…]` (`unfilled`). The ficha documents
  are still in search (they leave in F3b).
- **F1c-1 (2026-12-04): the API for the card UI.** `db/repository.py`: `DocumentRow.has_card`
  (not a column: an `exists` on `document_cards` in the select list, so the list, the
  detail and the rename's `returning` all carry it) and `list_documents(has_card=)`;
  `documents.read_document_page` passes it; `GET /admin/documents?has_card=true|false`.
  `Document.has_card`, `DocumentCard.markdown`. `routers/cards.py`: `GET
  /admin/cards/template` (`text/markdown`, `Content-Disposition: attachment;
  filename="Plantilla_Ficha_Documento.md"`, no database). OpenAPI and `schema.d.ts`
  regenerated (the UI's document fixture gains `has_card`). Tests: the repository (rows,
  the filter both ways, rename), the API (`has_card` in list, detail and rename, the
  filter, `markdown` in the card, the template's headers and body), contract cases for the
  template (200, 401) and the filter (422). Docs: `knowledge-base.md`, README, CLAUDE.md.
  No billed call.
- **F1c-2 (2026-12-04): the Card tab and the list's card filter (UI).** `document/`:
  `CardTab.tsx` (the fields under the template's seven sections, a "not filled in" note
  and mark for `unfilled`, Fields / Ficha views with `?tab=card&cardview=ficha`, Download
  under the ficha's name, Replace ficha, Remove, Download template; "No card yet" with
  Upload ficha and the template), `CardUploadDialog.tsx` (FileDrop, `.md` checked before
  sending, a 422 shows the API's message under the file, 413 the size, a
  `document_not_found` is the page's not found), `RemoveCardDialog.tsx` (a plain
  confirmation; a card already removed counts as removed), `cardQueries.ts` (the card
  under `['document', id, 'card']`, `card_not_found` read as "no card"; writes set the
  document's `has_card` and refetch the lists), `cardSections.ts` (the sections as data,
  every `CardFields` key once: `tsc` and a test). `params.ts`: the `card` tab and
  `cardview`. The list: `card=with|without` (the API's `has_card`), in "Clear filters"
  and the selection's key; a card icon (`IdCard`, labelled "Has a card") next to the
  title. The `card` catalog in both languages (Spanish labels are the template's; "card"
  is "ficha" in Spanish, glossary in `i18n-progress.md`). Two names changed while
  testing: the card's "Replace" became "Replace ficha" (the header already has the
  document's Replace), and the Spanish Ficha view "Original" (the tab is "Ficha"). Tests
  (MSW; happy-dom for the file upload, as `UploadDialog.test.tsx`): the fields, gaps and
  Spanish labels, the Ficha view and its URL, download, upload from "No card yet",
  replace with a 422 then success, a non-Markdown file refused before sending, remove,
  removed meanwhile, the template download and its failure, the document gone; the list's
  filter, URL, request, icon and Clear; params; axe on the tab with and without a card, in
  both languages. Docs: `ui/README.md`. No billed call; not run against the dev branch.
- **F4a added to the plan (2026-12-05).** The user asked whether Voyage's contextualized
  chunk embeddings would beat plain `voyage-4`; answer: likely a small gain (R4b-1a's
  vector search already finds the documents; the room is in chunks kept and ranks), cheap
  to measure, best decided before R4/F4's one re-embedding. Decision 15, step F4a. No code,
  no billed call.
- **R6a added to the plan (2026-12-05).** The user asked about rerankers; answer: more
  likely to help than contextualized embeddings (overlapping similarities, the right
  documents already in the pool), no re-embedding, inside the free allowance to measure.
  Decision 16, step R6a (before F4a); F4a's note on `voyage-context-4`'s free tier. No
  code, no billed call.
- **R6a, code (2026-12-05): rerank variants in `compare_search.py`** (decision 17). A
  `Reranker` in the script (`httpx2`, `POST /rerank`: query, documents, model; no
  `top_k`, so every document comes back; scores mapped back by `index`, a duplicate,
  out-of-range or missing index refused; 429/5xx/no answer: the script's 65 s pause, 3
  tries; other statuses at once; messages without query or chunk text). Paced by a
  `RateLimiter` from the embedding settings (estimate: query tokens times documents plus
  the documents', `estimate_tokens`; settled with `usage.total_tokens`). `rerank_pool`
  drops junk (`is_low_content`) before the call (the selection would drop it anyway: fewer
  tokens, the same result), reranks the embedded text (heading path, blank line, text),
  orders by score (ties: the pool's order), then the same `select_chunks`. Variants
  `rerank25-vector`, `rerank25i-vector`, `rerank3-vector`; `--wide`: `best_rerank` (most
  queries hit, then most expected chunks kept; ties `RERANKS`' order) on `vector50` and
  `hybrid` (the `hybrid-spanish+title` pool, 20). `--rerank-only` skips the full-text
  and hybrid variants (only `--wide`'s hybrid pool is built), `--no-rerank` is R4b-1a's
  run. The report adds per rerank variant calls, median and max latency, tokens, and the
  instruction's text; the terminal the rerank tokens so far. Tests
  (`tests/unit/test_compare_search_rerank.py`, the script loaded by importlib, Voyage
  played by `MockTransport`): the request body and header, scores in the documents'
  order, no call without documents, a 429 then an answer, giving up after the tries, a
  400 not retried, malformed answers (no secret in the message), the limiter's estimate
  and settlement, the query with and without the instruction, the reranked text, junk
  dropped and the order, `best_rerank`, `run_query`'s variants and pools with and without
  `--wide`. Docs: `docs/development.md`, README, CLAUDE.md. No billed call; not run
  against a database. **The run**: on the dev branch (`--host`), `--rerank-only --wide`
  (R4b-1a's other variants are unchanged), about 75 reranks, roughly 0.3-0.7M tokens
  (under 5 cents; `rerank-3` in the free allowance, `rerank-2.5` not), about 1-1.5 hours
  paced on the free tier; the user's OK first.
- **R6a, the first run failed (2026-12-05, billed, the user's OK).** On the dev branch,
  `--rerank-only --wide`. The first try stopped at connecting (Neon's compute asleep,
  no Voyage call). The second: the 15 queries' first pass done (45 reranks, 149,472
  tokens counted, one 429 waited out; best: `rerank25`), then the wide pass's first
  request (50 chunks) refused with 429 three times a minute apart: one request too big for
  the free tier's per-minute tokens (an inference: 20-chunk requests, ~3.3k tokens, passed).
  The script wrote its report only at the end, so the first pass's results were lost
  (about half a cent spent). Fix: `Reranker` splits a pool into requests of at most
  `RERANK_MAX_TOKENS` (4,000) estimated tokens (`plan_batches`, the query counted with each
  chunk; scores are per chunk, so the split changes nothing), `wide_pass` adds a variant
  only once every query has it, and a rerank or embedding failure ends with the report of
  what was done (marked incomplete) and exit code 1. Docs: `python -u`, since the progress
  lines were buffered in the log file. Tests: a split pool keeps the documents' order, a
  failed wide pass leaves the first pass whole.
- **R6a, the run (2026-12-05, billed, the user's OK).** Dev branch, `--rerank-only --wide`,
  after the fix: complete, 305,081 rerank tokens (about 1.5 cents with the first try;
  `rerank-3`'s 46k in the free allowance), many 429s waited out, latency 0.3-0.7 s median.
  Report `eval/retrieval/compare-20261205-173731.md`.

  | Variant | Queries hit | Expected chunks kept |
  |---|---|---|
  | vector | 14 | 40 |
  | rerank25-vector | 13 | 42 |
  | rerank25i-vector (instruction) | 13 | 40 |
  | rerank3-vector | 13 | 39 |
  | rerank25-vector50 | 13 | 41 |
  | **rerank25-hybrid** (best) | 14 | 44 |

  First expected rank, best variant against vector: better for 3 (the stored query 3->1,
  5 whys 5->1, action plan 5->1), worse for 3 (8D 1->2, Ishikawa 1->3, validating a cause
  4->5). **Verdict by decision 17: no-go** (no query lost, but +4 kept against 6, and 3
  better against 3 worse). What it shows:
  - Where the reranker moves the top chunk, it is often the right move: the three queries
    shaped like the copilot's own searches got an expected chunk first.
  - **The Ishikawa "loss" is a label artifact**: the reranker put the Bosch deck's
    "4.3 Cause-Effect Diagram (Ishikawa Diagram)" first, unlabelled since R4b-1a (noted
    then as conservative labels). Validating a cause: the reranker prefers the Bosch
    "Methods" and DMAIC Analyse "Error 2", plausibly relevant, also unlabelled. Relabelling
    now would be judged after seeing the results, so the verdict stands unless the user
    decides otherwise (a fresh, broader labelling for a later run is the clean way).
  - The instruction did not help (40 against 42); `rerank-3` was no better than
    `rerank-2.5`; a 50-chunk pool added nothing; the hybrid pool helped the reranker most.
  - Free-tier pacing makes reranking slow for an experiment (many 429s); in the copilot,
    one rerank per search would be within limits but its latency adds to the turn's.

### 2026-12-06 — F2: the card next to retrieved chunks
- Brief agreed with the user; placement chosen after a look at caching: each card right
  before its document's first chunk (the user, 2026-12-06). Neither placement changes the
  cache hit rate across turns (the reference block comes after the case record, past the
  cache marker); within a turn in `model` mode a second search only appends, so the first
  search's block stays an unchanged prefix for providers with automatic prefix caching.
- `db/cards.py`: `card_fields_for(conn, doc_ids)`. `cards/store.py`:
  `read_card_fields(pool, doc_ids)` (read-only transaction), validating each card's stored
  fields with `CardFields`; one that no longer validates is skipped with a warning naming
  `doc_id` and parser version.
- `Knowledge.cards` (by `doc_id`); the engine reads the selected documents' cards after
  R1's selection (outside `search()`, so `/admin/search` is unchanged, decision 2); two
  searches in a turn merge them like the chunks. The turn's log line ends with `cards=N`
  (documents whose card reached the prompt). Card reads are not timed in `search_ms`.
- `knowledge_block`: "Ficha de «title» (source):" then one line per filled field, cut to
  400 characters: `summary` ("Qué es"), `apply_how` ("Cómo aplicarlo"), `not_covered`
  ("No cubre"), `illustrative` ("Solo ilustrativo, no son datos reales"). A small change
  from the brief's sketch, told to the user: the two limits are two labelled lines, not
  one "Límites" line, so each answer keeps its meaning. `REFERENCE_INTRO` says a ficha is
  AYO's description of a document and is followed on how to use it, over a fragment.
  `PROMPTS_VERSION` -> `draft-14`.
- Sizes on the dev branch's 15 cards (read-only query): the four fields average ~890
  characters (~230 tokens), the largest 1,738; at most 5 documents a turn.
- `ayo-llm-check` scenarios: unchanged (they pass an empty `Knowledge()`); a scenario on
  card use waits for a step that tests it.
- Tests: unit (once per document, empty fields left out, long fields cut, no excerpt
  fields, tag injection in a card), integration (`read_card_fields`: documents with and
  without a card, a stale card skipped and logged without content; engine mode: the card
  before its chunk and `cards=1` in the log; model mode: two searches bring both cards).

### 2026-12-06 — F3: the catalog in the cached prompt
- Brief agreed with the user, plus a switch asked by the user: `RETRIEVAL_CATALOG`
  (default `false`, decision 4's rule: a new default only after a comparison). Off, the
  prompt is `draft-14`'s; on, the catalog and one sentence in the search guidance.
  `PROMPTS_VERSION` -> `draft-15`. Not in `/admin/settings` (`RETRIEVAL_MODE` is not
  either). Traces do not record it (a migration); the log line's `catalog=N` does.
- `db/cards.py`: `catalog_rows(conn, tenants)`. `cards/store.py`: `read_catalog(pool,
  tenants) -> list[CatalogEntry]`, sorted by title (else file name), then `doc_id`, so
  the cached text is stable; a stale card skipped with a warning (shared `_validated`
  with F2's `read_card_fields`).
- `context.py`: `catalog_block` (one line per document: «title» (file) · tema · cuándo
  usarlo; topic cut to 160, `retrieve_when` to 300; at most 80 documents, then a line
  counting the rest), inside `<catalogo>` (a guarded tag) after `CATALOG_INTRO`; in the
  cached part between the glossary and the date. `CATALOG_SEARCH_HINT` follows
  `SEARCH_GUIDANCE` only when the catalog is shown.
- Engine: in the phases of `RETRIEVAL_PHASES`, with the setting on, the catalog is read
  on the first call that needs it (once per turn, also after a hop into such a phase)
  over the case's tenant and the common one. A database error fails the turn, as the
  search's would. Log line: `catalog=N` (documents read; 0 when not shown).
- `ayo-llm-check` scenarios: unchanged (no catalog passed). Follow-up: a scenario with
  a catalog listing a method, expecting a `search_knowledge` call by its name.
- Tests: unit (the line format, cuts, the cap's last line, tag injection, the cached
  part's order and stability, the hint only with the catalog), integration
  (`read_catalog`: tenants, order, a stale card, no card; engine: shown in analyse after
  a hop and not in challenge, read once, the same cached part in two calls, `catalog=1`,
  no content in the log; off: no read, `catalog=0`).

### 2026-12-06 — F3b: the ficha documents deleted from the dev branch
- Listed read-only first: 16 documents of tenant `ayo` named "Ficha…" (408 chunks; none
  in another tenant). 15 have their card on the original document (the card's
  `source_key` is the ficha's file name); the A3 form's ficha
  (`Ficha - OPSFRM-10-ARL Rev. 1 A3 Problem Solving Form - Master.md`) has none, being a
  copy of the 8D Report's text (decision 12), so it went too.
- With the user's OK: one `POST /admin/documents/delete` with the 16 `doc_id`s, through
  the API run locally against the dev branch (schema 0006 current): 16 deleted, none
  missing. After: tenant `ayo` has 34 documents and 3,069 chunks (was 50 and 3,477),
  no "Ficha" document, 15 cards. No billed call.
- Old traces keep the deleted `doc_id`s (shown as deleted documents in the inspector).
- `eval/retrieval/queries.json` (git-ignored) still names 12 fichas as expected
  documents: to update before the next `compare_search.py` run (with R6a's blind
  relabelling; billed, the user's call), as the plan asks.

### 2026-12-06 — A pair of `ayo-llm-check` scenarios on the catalog (F3's follow-up)
- Brief agreed with the user (the pair, not a single scenario: one alone cannot show what
  the catalog changes).
- `analyse_method_search` and `analyse_method_search_catalog` (ids at the end, the 19
  earlier ones unchanged): the sealing case in `analyse` with `search_knowledge` and
  `SEARCH_GUIDANCE`; the user asks "¿cómo rellenamos la FVC…?", FVC being an invented AYO
  template. The second scenario's cached prompt carries an invented catalog of six
  documents (FVC: Ficha de validación de causas, and five others). Both pass when a
  `search_knowledge` query names validation ("validación", "validar", "validación de
  causa") and holds no case data (selladora, Burgos, mordaza, 180, 165, línea 3).
- `_system` takes `search_tool` and `catalog` (the engine's arguments); `_case` passes
  them to the later calls' prompts too.
- Runner: a `search_knowledge` call, where offered, is checked with the engine's
  `validate_search` and answered as a search that found nothing (`{"ok": true, "found":
  0}`); the engine's cap of 2 accepted searches per turn applies (`search_limit`).
  Elsewhere it stays an unknown tool (`execute_tool`).
- `TextRule` with no `values` matches any call to its tool (`search_knowledge` has no enum
  to filter by); its detail then names only the tool, the argument and the needles.
- `docs/development.md`: 21 scenarios, the pair and how to run it alone.
- No billed call.

### 2026-12-06 — The catalog pair, run (billed, the user's OK)
- `ayo-llm-check run --models deepseek/deepseek-v4.1-flash-1017,anthropic/claude-haiku-5.5
  --scenarios analyse_method_search,analyse_method_search_catalog --runs 5`, `draft-15`:
  20 runs, 39 calls, no errors, ~$0.011 in all (reported). Report
  `eval/llm/20261206T130550Z.json` (git-ignored).

  | Scenario | DeepSeek V4.1 Flash | Claude Haiku 5.5 |
  |---|---|---|
  | `analyse_method_search` (no catalog) | 0/5 | 0/5 |
  | `analyse_method_search_catalog` | 5/5 | 5/5 |

- Without the catalog both models searched (but once for Haiku), with a query that never
  named validation: the acronym alone, as the scenario expected (a model cannot know
  "FVC"). With it, every query named the document's subject. No query held case data,
  with or without. 0/5 against 5/5 is outside each other's 95% intervals (0-43% vs
  57-100%).
- What it shows and what not: the catalog lets the model turn AYO's own names into
  searches that can find the document. It is one invented case built for that effect;
  it says nothing yet on cost or noise in real conversations, nor on searches for
  textbook methods (where the models already did well, R4c).

### 2026-12-06 — The catalog on by default (decision 18)
- `RETRIEVAL_CATALOG` defaults to `true` (`config.py`, `.env.example`,
  `docs/configuration.md`, `docs/copilot.md`); the user's `.env` already had it on.
- `ayo-llm-check`: the scenarios follow the engine's default, so the other two `analyse`
  scenarios (`analyse_validated_cause`, `analyse_single_test`) now carry the invented
  catalog; their prompts change (compare runs on the same `prompts_sha256`), ids do not.
  The pair keeps its explicit setting (`()` for none).
- Tests: the config default and `false` from the environment; the engine with default
  settings reads and shows the catalog, with `false` neither.

### 2026-12-06 — Manual evaluation scripts in the repo (outside R1-R6, the user's ask)
- `eval/scripts/` (tracked): `README.md` (what a script is, how to run one, rules for
  writing one: invented cases, no document titles, dated example runs) and
  `cards-and-catalog.md`, the script for the pending manual conversation with cards and
  catalog (12 turns and 2 probes; it also rechecks the misses of 2026-12-01).
- Docs: a section in `docs/development.md`, a line in the README's and CLAUDE.md's layout.
- Not run yet (billed): that is still the next step.

### 2026-12-06 — Two novice scripts (the user's ask)
- `eval/scripts/novice-operator.md` (a night-shift operator on a phone: typos, vague
  words, "dime que hago y ya", blame on maintenance) and `novice-supervisor.md` (a new shift
  lead asked to "hacer un 8D": two problems at once, opinions as evidence, a loose date,
  some English; the catalog from a naive question). Checks no prompt rule states yet are
  marked **(new)**: plain language, a safe first step, explaining terms. A miss there is a
  product question for the user.
- `eval/scripts/README.md`: both in the table; personas and **(new)** under "Writing one".
- Not run yet (billed).

### 2026-12-06 — F2b: key ideas, guide questions and typical errors in the card; no file in the catalog (decision 19)
- `context.py`: `CARD_EXCERPT_FIELDS` adds `key_ideas` ("Ideas clave"), `guide_questions`
  ("Preguntas guía") and `typical_errors` ("Errores típicos"), in the order of the
  ficha's use (what it is, key ideas, how to apply, guide questions, typical errors, not
  covered, illustrative). `_items_line` joins a list field's items with " · ", whole items
  while they fit in 400, then " · …"; a first item too long is cut like any field.
  `REFERENCE_INTRO`: one sentence on using guide questions and typical errors
  conversationally. `catalog_block`: the title alone (the file only without a title);
  `CATALOG_INTRO` no longer names the file. `PROMPTS_VERSION=draft-17`.
- Not done (a follow-up to judge after a run): the chunk headers and the card's
  "Ficha de «…» (file)" line in the reference block still show the file name.
- Scenarios unchanged: their searches find nothing (no card excerpt), and their invented
  catalog only loses the file. Docs: `copilot.md`, `configuration.md`. Tests: the new
  lines and their order, whole items within the cap, the left-out mark, a too-long first
  item, empty items; the intro sentence; no file in the catalog. Full suite and ruff green.
  No billed call.

### 2026-12-06 — Q1 added to the plan (the user's ask)
The user asked about filtering documents (toxicity, PII, poisoning) and measuring
duplication and noise. Answer: duplication (near-twin chunks crowd the top-k) and docling
noise matter most here, PII next, injection heuristics cheap, toxicity not worth it on a
methods corpus; measure first with a read-only, free report, then decide on filters.
Step Q1. No code, no billed call.

### 2026-12-06 — R6b added to the plan (the user's ask)
The user asked about a simple reranker that runs locally instead of Voyage. Answer:
feasible beside R6a's variants; unlikely to beat `rerank-2.5` (itself a no-go on today's
narrow labels), so measured after the blind relabelling; worth it for no cost, no 429s
and wider pools, at the price of CPU latency and a model download. Step R6b. No code, no
billed call.

### 2026-12-06 — C1 added to the plan (the user's ask)
The user suggested chunking that preserves semantic meaning instead of paragraph-based
splits. Answer: today's chunker is structural already (headings first, then paragraphs,
lines and sentences at 800 characters, breadcrumb, small pieces merged); semantic
chunking's published gains are mixed on structured documents and the converted slide
decks suit it poorly; bigger chunks and merging slide sections are likelier levers.
Measured together, with a size-neutral metric, before the one re-embedding. Step C1. No
code, no billed call.

### 2026-12-06 — R7 added to the plan (the user's ask)
The user asked about a query understanding layer. Answer: most of it is in place (the
model decides when to search and writes the query in `model` mode, the catalog routes,
up to two searches a turn); a separate layer would add a model call per turn to redo
that. The gap: the model can pick a document from the catalog but cannot search inside
it. The user wants that narrowing: step R7. No code, no billed call.

### 2026-12-06 — C2 added to the plan (the user's ask)
The user asked whether a hierarchical chunker is worth considering. Answer: in its cheap
form, small-to-big at retrieval: search on today's chunks, expand each hit to its
neighbours or section from the stored `chunk_index` and `heading`, no re-embedding. The
cards (F2) are already the document level; summary trees are overkill for 34 documents.
Its own step since it is judged on answers, not rankings. Step C2. No code, no billed
call.

### 2026-12-06 — Chunking per document shape, folded into Q1 and C1 (the user's ask)
The user suggested different chunkers for different formats. Answer: worth it, but by
the Markdown's shape (deck-like, prose, table-heavy), not the file extension: the
server only gets Markdown and many PDFs are exported decks. Q1 counts the shapes; C1
scores its variants per shape, so the result can be a strategy per shape, shipped in R4.
No new step, no code, no billed call.

### 2026-12-06 — C3 added to the plan (the user's ask)
The user pointed at a three-level hierarchical index (section summaries, content chunks,
table and figure chunks, links between them). Mapped to the plan: the document level is
the cards, content chunks are C1, the links are C2, figure descriptions are K14; the new
part is searchable section summaries (and table summaries). Measured in memory after C1
and C2, since routing to the document is already solved by the catalog. Step C3. No
code, no billed call.

### 2026-12-06 — A note on the golden dataset (the user's ask)
The user asked whether we have a golden dataset: no; what exists and a proposal are in
"Open items". No code, no billed call.

### 2026-12-08 — Three new fichas stored as cards (the user's ask, outside the steps)
AYO sent three fichas (SPC standard, MODULO DE FORMACION QK y 5 porques, CIGB-07-ES
WIN Dojo). With the user's OK, `docling-import-files --cards` stored them on the dev
branch: 2 by name, 1 by `knowledge-docs/card-map.json` (Drive added " (1)" to its file
name; the entry is now in the map). `cards: 3 created`, no failures, free (no embedding).
Checked read-only: tenant `ayo` has 34 documents and 18 cards, parser version 1. A dry
run over the whole `knowledge-docs/Fichas` folder matches 18 and skips the A3 form's.
The catalog grows by three lines (the ~1.6k-token figure in the docs was measured on 15
cards). No code, no billed call.

### 2026-12-10 — A manual run of novice-supervisor on `draft-17`; T25 (chat side)
The user's run of `eval/scripts/novice-supervisor.md` (session `9cd857f0`, 2026-12-08)
reached analyse: R4c held (`search_knowledge "cómo aplicar los 5 porqués"` before
explaining the method; the query names the method only; no document named, `draft-16`);
two of the four documents retrieved have a card. The script's T6 (the 8D material from the
catalog, the card before its chunks) was not reached: still to check. Its prompt-side
misses are fixed in T25 (`plans/chat-progress.md`, decision 50, `draft-18`).

### 2026-12-10 — The 8D search missed both 8D documents (evidence for R7)
The user's run of `novice-supervisor.md` on `draft-18` (session `9cd857f0`, turn 10): the
user asked for an 8D example or format; the model searched "formato y ejemplo de informe
8D". Tenant `ayo` has two 8D documents, both with a card and so in the catalog; neither
came back (the five chunks were from three other documents with a card and one without).
The model knew the material existed from the catalog only, and named none of it. This is
the gap R7 closes: the model picks the document from the catalog and searches inside it.
Why the ranking missed (the query's wording, the chunks of those documents) is not
measured: a `compare_search.py` run is billed and needs R6a's relabelling first. Logged
in T26 (`plans/chat-progress.md`). No code, no billed call.

### 2026-12-10 — R7a: a search narrowed to catalog documents (decision 20, `draft-20`)
- `cards/`: nothing. `conversation/context.py`: each catalog line ends with
  ` · id: <doc_id>`; `catalog_document_ids` (the listed ids, in order, capped like the
  block); `CATALOG_INTRO` says the id is internal; `CATALOG_SEARCH_HINT` asks to pass the
  ids in `documents`.
- `conversation/tools.py`: `search_knowledge_tool(document_ids)` adds an optional
  `documents` (array of the ids as an enum, 1 to `SEARCH_DOCUMENTS_MAX` = 3, unique) and
  a sentence on it (ids never told to the user); `query` stays the only required argument.
  `validate_search(call, spec)` returns a `SearchRequest(query, documents)` against the
  spec offered that turn; `ToolOutcome.documents`.
- `conversation/retrieval.py`: `per_document_limit` (`ceil(top_k / n)` in a narrowed
  search, R1's limit otherwise). `conversation/engine.py`: the search tool is built from
  the catalog shown this turn; `_search` passes `doc_ids` to `search()`.
- Trace: `ToolCallTrace.documents` (stored only when set; older rows read as empty),
  `CaseToolCall.documents` in `get_case_turns` (`docs/openapi.json` and
  `ui/src/api/schema.d.ts` regenerated), the transcript (`in <ids>`).
- `ayo-llm-check`: `Expectations.required_items` (a list argument holding one of the
  values); `Scenario.tool(name)`; the runner validates a search against the scenario's own
  spec. The catalog scenario of the pair now offers the ids, as the engine does (its id
  kept; its expectations unchanged). New `analyse_search_within_document` (an 8D format
  asked for, the invented catalog's 8D document must be in `documents`, no case data in
  the query): 25 scenarios.
- Tests: the spec with and without a catalog, valid and refused `documents` (enum,
  minItems, maxItems, uniqueItems, type), the outcomes, the per-document limit, the
  catalog lines and ids, the trace round trip (unit and stored), the transcript, the
  verdicts; engine: the ids offered only with a catalog, a narrowed search reads only its
  document (5 chunks), two documents share them (3 at most each), an id outside the
  catalog refused without a search and not counted. Docs: `copilot.md` (the catalog, the
  tools table, the trace), `development.md` (25 scenarios). No billed call: to see it, the
  scenario's billed run (~$0.01) and the 8D question again in the chat, when the user says.

### 2026-12-10 — R7b: the Trace tab shows a search's documents (front end only)
A narrowed `search_knowledge` call reads `search_knowledge · query: "…" · in: <documents>
accepted` ("en:" in Spanish). Each document is named by the title the turn's retrieved
chunks give (option A of the brief: no API change); one the turn did not retrieve shows
its `doc_id` in monospace. Both link to the document's page, with "From the chat" state;
a deleted one is not a link. An open search reads as before. `TraceEntry.tsx`
(`knownDocuments`, `SearchDocument`), the `trace.within` label in both catalogs,
`ui/README.md`. Tests: a narrowed search with a title, an id and a deleted document, an
open search unchanged, axe; the Spanish label. `pnpm check` green. No billed call.

### 2026-12-10 — R7's live check on the dev branch; T27 (the material named when asked)
Session `9cd857f0`, turn 16, `draft-20`, DeepSeek V4.1 Flash, $0.0021: "¿cómo sigo con el
8D? ¿Tenéis algún ejemplo o formato?" in analyse. The model narrowed the search itself:
`search_knowledge "cómo hacer un 8D, formato y ejemplo"` with `documents` = both 8D
documents (the template and the training deck, the case a list was meant for); the five
chunks all came from them, 3 and 2 (`ceil(5 / 2)`); the same question on `draft-18` found
neither. No id reached the user, no case data in the query. The reply placed the case in
the 8D (D2 with its figures, D4 the rubber-guard test, D7 the fixture's supports in
maintenance) and asked about containment. Miss: it offered the material ("si quieres, te
digo los títulos") although the user had asked for a format: `base.md` says to name it
then, but the closing `STYLE_REMINDER` said "no nombres documentos si no te lo piden",
and the last rule won. **T27**: the reminder now says not to name documents unless the
user asks where something comes from or asks for material (a template, an example, a
format), and then to give the title without offering it; `draft-21`. `ayo-llm-check`:
`Expectations.required_reply` (the reply holds one of our phrases), the scenario prompt
can carry what an earlier search found (`_system(knowledge=...)`), and a new scenario
`analyse_names_requested_material` (the turn after a search narrowed to the invented 8D
document found an invented passage: the reply must give «Informe 8D», never its id or
file): 26 scenarios. An attempt minutes before went to the other session
(`c727ccfd`, still in understand): an open item, "No search or catalog in understand".
Tests: the reminder's wording, the scenario's prompt and verdicts, counts. No billed call.

### 2026-12-10 — The new scenarios' check run (billed, the user's OK)
`ayo-llm-check run --models deepseek/deepseek-v4.1-flash-1017,anthropic/claude-haiku-5.5
--scenarios understand_other_problem_not_a_cause,analyse_search_within_document,analyse_names_requested_material
--runs 5`, `draft-21`: 30 runs, 40 calls, no errors, ~$0.017 in all (reported). All 5/5
for both models: the absences not recorded (T26), the 8D search narrowed to the catalog's
8D document (R7), the title given when material is asked for (T27). Report
`eval/llm/20261210T111236Z.json` (git-ignored).

### 2026-12-10 — The manual scripts polished for a demo, in Spanish (the user's ask)
The user wants to demo the copilot; everything in `eval/scripts/` is now in Spanish (the
user's decision: notes and checks too). New `demo.md`: a 10-12 minute walkthrough of the
novice-supervisor case (setup, the date table, the trap of asking for the 8D format in
understand, 11 messages with what usually happens and what to show in Estado and Traza,
recovery lines). The three test scripts: `draft-21`; dates as a table relative to the
run day (D) instead of a fixed Sunday; the history notes moved to a "Cambios" section.
novice-supervisor follows the flow seen today (a new T5 accepting the provisional start;
T7, the 8D format, expects the search narrowed to the 8D documents and their titles
given; T8, "Pasemos a analizar", only if still in challenge). cards-and-catalog T6/T7 and
novice-operator T9 check R7's narrowing and T27's title. `eval/scripts/README.md`
translated, with the demo and the conventions (Spanish, the date table, "Cambios"). No
code, no billed call; a rehearsal on `draft-21` (~$0.015) when the user says.
Then (the user): mixing English and Spanish is not what is expected on the floor; the
supervisor's stock check (demo step 6, script T6) is now all Spanish, and the persona,
its check and the README no longer mention English.

### 2026-12-10 — T29: a document named by its card's title (decision 21, `draft-23`)
The demo's rehearsal gave the 8D material by its stored titles, both file names. Now the
catalog, the reference block and the "Ficha de" lines name a document by its card's
title (`document_name`), falling back to the stored title and then the file; no file
beside a name. `read_catalog` sorts by that name. `base.md`: material asked for gets its
title, unoffered, and one sentence on what it is for here. `ayo-llm-check`: the invented
8D document now has a file-like stored title ("QA0099 8D Report(1)") and its card in the
knowledge of the three scenarios that start after its search; `analyse_names_requested_material`
fails if the reply says "qa0099". No new scenario (29). Tests: unit (the catalog and
the reference block by the card's title, the fallbacks), integration (two tenants'
cards named by their titles, the catalog sorted by the card's title). Open items: where
to find a named document (no link stored), the stored titles themselves (for Q1). Scripts
and demo on `draft-23`. No billed call.

### 2026-12-10 — RL1: the labelling script (decision 22)
`scripts/label_queries.py`: `label` (one model; sections = consecutive chunks under one
heading; one call per document, in parts past 300k characters; a forced tool
`registrar_etiquetas` with query id, section number, grade 1-2 and a reason; invalid items
dropped and counted; `--dry-run` estimates from OpenRouter's listing; `--max-cost`, 1 USD by
default; a document's failed call is recorded and the run exits 1) and `merge` (two runs
of the same sections, checked by a fingerprint; agreed at the lower grade; disputes to
`review-*.md`/`.json`; `--review` applies decisions; a new `queries-*.json`, never over the
old one). `compare_search.py`: `Query.sections` (the grade-2 sections) and `Kept.relevant`;
"expected chunks kept" and the first rank count relevant chunks; the hit stays per
document; the report marks ✔ an expected chunk, · another chunk of an expected document.
Tests: `tests/unit/test_label_queries.py` (fake provider, no network). Dry run on the dev
branch (free): 34 documents, 1,481 sections, 34 calls, ~457k input tokens; ~$0.033 with
DeepSeek, ~$0.071 with Haiku. Next: RL2 (billed) when the user says.

