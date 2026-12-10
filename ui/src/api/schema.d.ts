// Generated from docs/openapi.json by `pnpm gen:api` (openapi-typescript). Do not edit.

export interface paths {
    "/admin/cards/template": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get the blank ficha template
         * @description The blank ficha template, as Markdown: AYO's Word template
         *     (`Plantilla_Ficha_Documento`) converted by docling, the shape `PUT
         *     /admin/documents/{doc_id}/card` reads. Fill in the `[…]` placeholders (a placeholder left
         *     in place is listed in the card's `unfilled`), save it as `.md` and store it as a card.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The template. |
         *     | `401` | `X-API-Key` missing or wrong. |
         */
        get: operations["get_card_template"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/cases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List cases
         * @description List the copilot's cases, from every channel, one page at a time,
         *     newest update first.
         *
         *     Filter by `tenant`, `phase`, `closed` (`true` only closed cases, `false` only open ones)
         *     and `q`, a case-insensitive substring of what happens (`what`; `%` and `_` match
         *     themselves). `total` counts every match and the order is stable across pages, even on
         *     ties. A case opened by a first message that failed is listed too, with no turns.
         *
         *     `web_session_id` is the web session to keep talking in; a case from another channel has
         *     none.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | A page, possibly empty. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `422` | A query parameter is out of range or not allowed (FastAPI validation). |
         */
        get: operations["list_cases"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/cases/{case_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get a case
         * @description One case, from any channel: its header (tenant, title, phase,
         *     version, turn count, times, `web_session_id`), the four facts, the annotations (evidence,
         *     hypotheses, discarded hypotheses, the validated cause), the actions, with `overdue`
         *     computed in `APP_TIMEZONE`, and the AI summary: null until one is generated, `stale` once
         *     a turn has been committed after it.
         *
         *     The conversation and the turn traces are not part of it: page through them with
         *     `GET /admin/cases/{case_id}/turns`.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The case. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No case with that id (`case_not_found`). |
         *     | `422` | `case_id` is not a UUID (FastAPI validation). |
         */
        get: operations["get_case"];
        put?: never;
        post?: never;
        /**
         * Delete a case
         * @description Delete a case for good, whatever channel opened it, with its
         *     messages, annotations, actions, channel links and turn traces. There is no undo.
         *
         *     A turn still running on the case stores nothing and answers `409 case_changed`. The
         *     deleted case's web session is unlinked: a later message with the same `session_id` opens
         *     a new, empty case.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `204` | Deleted. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No case with that id (or it was already deleted). |
         *     | `422` | `case_id` is not a UUID (FastAPI validation). |
         */
        delete: operations["delete_case"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/cases/{case_id}/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Generate a case's AI summary
         * @description Write the case's AI summary now, store it and return it. **Each
         *     call is one billed language model call**; nothing generates a summary by itself.
         *
         *     The model gets `prompts/summary.md`, today's date, the case's phase, the case record (the
         *     facts, annotations and actions) and the latest `SUMMARY_MAX_MESSAGES` messages, and no
         *     tools. The summary replaces the stored one, unless a summary made from a newer case
         *     version was stored meanwhile: that one is kept and returned. Storing it never changes the
         *     case (`version`, `updated_at`). A closed case can be summarised too.
         *
         *     A failure stores nothing and leaves the previous summary in place.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The summary now stored, as in `get_case`. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No case with that id, or it was deleted during the call (`case_not_found`). |
         *     | `409` | `case_empty`: the case has no turns yet; no call was made. |
         *     | `422` | `case_id` is not a UUID (FastAPI validation). |
         *     | `502` | The model failed, gave no text (`llm_*`) or hit its cap (`summary_truncated`). |
         *     | `503` | `llm_not_configured`: no language model key. |
         */
        post: operations["generate_case_summary"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/cases/{case_id}/turns": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List a case's turns
         * @description A case's turns, oldest first, one page at a time: for each, the
         *     user's message, the copilot's reply and the turn's trace (phases, tool calls with their
         *     outcome, the knowledge retrieved, model, tokens, cost, latency).
         *
         *     `total` is the case's turn count (`turns` in `get_case`) and turn n is item `n - 1`
         *     counting from `offset` 0, so the latest page starts at `offset = max(0, total - limit)`.
         *     Turns are only ever added at the end: a new one never moves the earlier pages.
         *
         *     The trace has no prompts, tool arguments or retrieved text. A retrieved chunk carries its
         *     document's current title, and `document_deleted` once the document is gone.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | A page, possibly empty (no turns yet, or `offset` past the last turn). |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No case with that id (`case_not_found`). |
         *     | `422` | `case_id` is not a UUID, or `limit` (1 to 50) or `offset` is out of range. |
         */
        get: operations["list_case_turns"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List documents
         * @description List the stored documents, one page at a time, newest change first.
         *
         *     Filter by `tenant`, by `q`, a case-insensitive substring of the title or the source key
         *     (`%` and `_` match themselves), by `status`, and by `has_card` (documents with or without
         *     a card, their ficha). `total` counts every match, so a client
         *     can page with `offset` until it has `total` items; the order is stable across pages, even
         *     on ties.
         *
         *     Each item carries a `status` computed now against the current settings: `outdated` means
         *     the chunking or embedding settings changed since the document was indexed (or were never
         *     recorded). `status=outdated` lists exactly the documents that `GET /admin/settings` counts
         *     as outdated, whatever their `outdated_reason`.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | A page, possibly empty. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `422` | A query parameter is out of range or not allowed (FastAPI validation). |
         */
        get: operations["list_documents"];
        put?: never;
        /**
         * Upload a Markdown document
         * @description Index one Markdown file for a tenant, so the copilot can retrieve it.
         *
         *     The file is split into chunks along its headings (each chunk keeps its heading path),
         *     each chunk is embedded, and the document, its Markdown and its chunks are stored in one
         *     transaction. A document is identified by `tenant` + `source_key` (by default the file
         *     name): uploading it again replaces its previous version.
         *
         *     **Idempotent.** If the content and the chunking and embedding settings are the same as
         *     the stored version, nothing is done and the answer is `200 up_to_date`, without calling
         *     the embedding provider. Send `force=true` to reindex anyway.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `201` | Indexed (new document, or a changed one). |
         *     | `200` | Already up to date: nothing was done. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `413` | The file is larger than `MAX_UPLOAD_BYTES` (default 5 MiB). |
         *     | `422` | Not a `.md` file, not UTF-8, empty, nothing to index, or an invalid field. |
         *     | `502` | The embedding provider failed after retries. Nothing was stored. |
         *
         *     Errors use the API's error format (see the API description) and are told apart by
         *     `detail[].type`.
         */
        post: operations["upload_document"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/documents/delete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Delete several documents
         * @description Delete up to 100 documents and their chunks at
         *     once, permanently, in one transaction: all of them or, on a failure, none. A `POST`, since
         *     a body on `DELETE` may be dropped by proxies.
         *
         *     An id with no document (never stored, or already deleted) is listed in `not_found`; that
         *     is not an error, so repeating a request is safe. Uploads and reprocesses in progress behave
         *     as with the single delete.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | Done: what was deleted and what was not found, in the request's order. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `422` | Not 1 to 100 distinct, well-formed ids (FastAPI validation). |
         */
        post: operations["delete_documents"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/documents/{doc_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get a document
         * @description One document, with the same fields as an item of the listing.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The document. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`. |
         *     | `422` | `doc_id` is malformed (FastAPI validation). |
         */
        get: operations["get_document"];
        put?: never;
        post?: never;
        /**
         * Delete a document
         * @description Delete a document and its chunks, permanently: there is no undo and
         *     no trash. The answer has no body.
         *
         *     Uploading a file with the same `tenant` and file name afterwards creates a new document,
         *     with the same `doc_id` but new timestamps. An upload of it still in progress when the delete
         *     commits creates it again; a reprocess in progress answers `404`.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `204` | Deleted. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id` (or it was already deleted). |
         *     | `422` | `doc_id` is malformed (FastAPI validation). |
         */
        delete: operations["delete_document"];
        options?: never;
        head?: never;
        /**
         * Rename a document
         * @description Rename a document. Only `title` and `updated_at` change: the content,
         *     chunks, signatures and embeddings stay as they are, and the embedding provider is not
         *     called. Renaming to the current title changes nothing, not even `updated_at`.
         *
         *     A later upload of the same `tenant` and `source_key` sets the title again (the `title`
         *     field, else the first `# ` heading, else the file name), so send `title` with it to keep a
         *     rename.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The document, renamed. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`. |
         *     | `422` | `doc_id` is malformed, or the body is not a valid update (FastAPI validation). |
         */
        patch: operations["update_document"];
        trace?: never;
    };
    "/admin/documents/{doc_id}/card": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get a document's card
         * @description A document's card: its ficha read into fields, and the stored ficha
         *     itself (`markdown`), to download, edit and store again.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The card. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`, or it has no card. |
         *     | `422` | `doc_id` is malformed (FastAPI validation). |
         */
        get: operations["get_document_card"];
        /**
         * Store a document's card
         * @description Store a document's card: its ficha, a Markdown file on AYO's template
         *     (`Ficha de documento para la base de conocimiento del copiloto`, converted from Word by
         *     docling). Replaces the card the document had.
         *
         *     The ficha is read into fields (see `CardFields`): every row and part of the template,
         *     except two people's names ("Responsable de la ficha", "Revisado por") and the template's
         *     instructions. "No aplica" leaves a field empty; a `[…]` placeholder leaves it empty and
         *     lists it in `unfilled`. The reading is strict about the template's shape, so a changed
         *     template shows here: a missing or unknown section, an unknown label, or an empty title,
         *     topic or summary is `422 invalid_card`, and nothing is stored.
         *
         *     The card is not used by the copilot yet, and the document is not reprocessed. Storing the
         *     same ficha again changes nothing (`updated_at` stays).
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `201` | Stored: the document had no card. |
         *     | `200` | Stored: it replaced the document's card (or was the same). |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`. |
         *     | `413` | The file is larger than `MAX_UPLOAD_BYTES`. |
         *     | `422` | Not a `.md` file, not UTF-8, empty, not a ficha on the template, or a bad `doc_id`. |
         */
        put: operations["put_document_card"];
        post?: never;
        /**
         * Remove a document's card
         * @description Remove a document's card. The document stays.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `204` | Removed. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`, or it has no card. |
         *     | `422` | `doc_id` is malformed (FastAPI validation). |
         */
        delete: operations["delete_document_card"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/documents/{doc_id}/chunks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List a document's chunks
         * @description The document's chunks in order, one page at a time: how the chunker
         *     split it, and what the embeddings were computed from.
         *
         *     `total` is the document's `chunk_count`. Vectors are left out (`embedding` is null) unless
         *     `include_embedding=true`: each one is a float per dimension (1024 with the default model),
         *     so a full page with vectors is several megabytes of JSON.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | A page of chunks, possibly empty. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`. |
         *     | `422` | `doc_id` is malformed or a query parameter is out of range (FastAPI validation). |
         */
        get: operations["list_document_chunks"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/documents/{doc_id}/content": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get a document's Markdown
         * @description The stored Markdown, as `text/markdown; charset=utf-8`.
         *
         *     It is the uploaded file after normalization (no byte order mark, LF line endings), so its
         *     SHA-256 is the document's `content_hash`. Errors are JSON, like everywhere else.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The Markdown. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`. |
         *     | `422` | `doc_id` is malformed (FastAPI validation). |
         */
        get: operations["get_document_content"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/documents/{doc_id}/reprocess": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reprocess a document
         * @description Re-chunk and re-embed a document from its stored Markdown, with the
         *     current chunking and embedding settings: the way to bring an `outdated` document back to
         *     `indexed` without uploading it again. The title, the Markdown and `updated_at` are kept;
         *     `chunked_at` and `embedded_at` record the reprocess.
         *
         *     A document that is already up to date is not reprocessed (`up_to_date`, no call to the
         *     embedding provider) unless `force=true`. One indexed before its settings were recorded
         *     (`outdated_reason: unknown`) but processed exactly as the current settings would, gets
         *     them recorded and becomes `indexed`, also without a provider call.
         *
         *     The provider is called before anything is written. If a newer upload replaces the
         *     document meanwhile, the reprocess writes nothing and answers `409`; if the document is
         *     deleted meanwhile, `404`.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | Reprocessed (`indexed`) or nothing to do (`up_to_date`). |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No document has this `doc_id`. |
         *     | `409` | A newer upload replaced the document meanwhile; nothing was written. |
         *     | `422` | `doc_id` is malformed or `force` is not a boolean (FastAPI validation). |
         *     | `502` | The embedding provider failed; nothing was written. |
         */
        post: operations["reprocess_document"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Check the database and the embedding provider
         * @description Whether the database and the embedding provider work, for a
         *     status display. Always `200` when the report could be made: a service that is down is
         *     reported in the body (`status: degraded`), not as an error. The public `/health` only
         *     says the process is up and never fails because of these services.
         *
         *     - **Database:** one query through the connection pool, on every request, within 2 s. It
         *       reports the PostgreSQL and pgvector versions, and where the database runs as a category
         *       (`local`, `neon` or `remote`).
         *     - **Embeddings:** one request embedding a single short word, within 5 s and without
         *       retries. The result, a failure included, is kept for 60 s, so loading a page doesn't
         *       call the provider each time; `refresh=true` checks again. Nothing is checked in the
         *       background. Also reported: when the last real embedding call (by an upload or a
         *       reprocess) succeeded and failed since the service started.
         *
         *     No keys, URLs or hosts are included.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The report, with each service `up` or `down`. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `422` | `refresh` is not a boolean (FastAPI validation). |
         */
        get: operations["get_service_health"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Search the knowledge base
         * @description Find the chunks nearest to a question: what the copilot would
         *     retrieve for it. For trying questions against the knowledge base and evaluating
         *     retrieval; the answer has everything a result list needs, without further calls.
         *
         *     The query is embedded as a search query, then compared by cosine similarity with every
         *     chunk that passes the filters (exact search, no approximate index; see ADR 0002).
         *     Results are ordered by similarity, highest first, ties by chunk id, so the same request
         *     on the same data gives the same answer.
         *
         *     **Embedding models.** Vectors from different embedding models are not comparable.
         *     Documents embedded with another model than the current one (or an unknown one) are
         *     skipped and counted in `skipped.embedder_mismatch`; reprocess them to search them again.
         *     With `include_outdated=true` they are searched and flagged with `embedder_outdated`. A
         *     change of the chunking settings alone never skips a document.
         *
         *     **Tenants.** The production agent will always search one customer's tenant plus the
         *     shared `ayo` tenant, never across customers. `tenants=null` searches every tenant, for
         *     administrators only.
         *
         *     The results hold customer content, and queries can be sensitive too: neither is logged.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The results, possibly none (empty knowledge base, filters matching nothing). |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `422` | An invalid field: see the codes below. |
         *     | `502` | The embedding provider failed after retries. Nothing was searched. |
         */
        post: operations["search_documents"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get the indexing and copilot settings
         * @description The chunking, embedding and upload settings that new uploads and
         *     reprocesses use, how many stored documents, across all tenants, are `indexed` with them or
         *     `outdated` (by reason, as each document's `outdated_reason`), and the copilot's models and
         *     prompt versions (`copilot`: the model a new case summary uses, and whether a provider key is
         *     set). Read-only: the settings come from the environment and change with a restart. No keys,
         *     URLs or database settings are included.
         *
         *     The `chunker_config` and `embedder_config` strings are the ones each document is compared
         *     with, so a client can show which part of a document's configs differs.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The settings and the counts. |
         *     | `401` | `X-API-Key` missing or wrong. |
         */
        get: operations["get_settings"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/admin/tenants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List tenants
         * @description Every tenant that has stored documents, in alphabetical order, with
         *     how many documents and chunks it has: the values for a tenant filter. A tenant whose last
         *     document is deleted is no longer listed. Not paginated.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The tenants, possibly none. |
         *     | `401` | `X-API-Key` missing or wrong. |
         */
        get: operations["list_tenants"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/copilot/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send a message to the copilot
         * @description Send one message of a session and get the copilot's reply.
         *
         *     The copilot guides a plant team through five phases: **understand** the problem (what,
         *     where, since when, the standard), **challenge** it with evidence, **analyse** the cause,
         *     agree **actions**, then **follow up** until the case is closed. Code checks each phase's
         *     exit criteria; the reply opens the next phase as soon as they are met.
         *
         *     The first message of a `session_id` opens a case for its `tenant`; the following ones
         *     continue it. A turn is atomic: if it fails (`409`, `502`, `503`), nothing of it is stored
         *     and the message can simply be sent again. A knowledge-base failure does not fail the
         *     turn: the copilot says it could not consult it.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The reply, the phase after the turn and the tools used. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `409` | `case_closed`, or `case_changed` (another turn won; send it again). |
         *     | `422` | Body not acceptable, text too long, or `tenant_mismatch`. |
         *     | `502` | The language model failed (`llm_*`, see below). |
         *     | `503` | `llm_not_configured`: no language model key. |
         */
        post: operations["send_copilot_message"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/copilot/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get a copilot session
         * @description A session's case as it is stored: phase, the four facts, the
         *     annotations, the actions and the conversation. For inspection while testing; it never
         *     returns system prompts, traces or retrieved text.
         *
         *     | Status | Meaning |
         *     |---|---|
         *     | `200` | The session. |
         *     | `401` | `X-API-Key` missing or wrong. |
         *     | `404` | No message was ever sent with this `session_id`. |
         *     | `422` | `session_id` is not a UUID (FastAPI validation). |
         */
        get: operations["get_copilot_session"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Check that the service is up
         * @description Answers as soon as the process serves requests. It does not check the database or the embedding provider.
         */
        get: operations["health"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** Body_put_document_card */
        Body_put_document_card: {
            /**
             * File
             * @description The ficha as Markdown (`.md`, UTF-8).
             */
            file: string;
        };
        /** Body_upload_document */
        Body_upload_document: {
            /**
             * File
             * @description The Markdown file (`.md`, UTF-8).
             */
            file: string;
            /**
             * Force
             * @description Reindex even when the stored version is up to date.
             * @default false
             */
            force: boolean;
            /**
             * Source Key
             * @description Name that identifies the document within the tenant; an upload with the same one replaces it. Paths are reduced to their last component. Default: the file name.
             * @example pro-014-control-sellado.md
             */
            source_key?: string | null;
            /**
             * Tenant
             * @description Tenant (plant or customer) the document belongs to: lowercase letters, digits and hyphens, 2 to 63 characters.
             * @example acme
             */
            tenant: string;
            /**
             * Title
             * @description Title to store. Default: the first `# ` heading, else the file name.
             * @example PRO-014 Control de sellado
             */
            title?: string | null;
        };
        /**
         * CardFields
         * @description A ficha's content, by field. Two people's names ("Responsable de la ficha",
         *     "Revisado por") and the template's instructions are not kept.
         */
        CardFields: {
            /**
             * Apply How
             * @description From the ficha's row «¿Cómo debe aplicarlo en la conversación?».
             * @example Como marco para guiar el cálculo del indicador.
             */
            apply_how?: string | null;
            /**
             * Author
             * @description From the ficha's row «Autor / organización».
             * @example AYO Consulting
             */
            author?: string | null;
            /**
             * Card Date
             * @description From the ficha's row «Fecha de la ficha».
             * @example 02/11/2026
             */
            card_date?: string | null;
            /**
             * Card Version
             * @description From the ficha's row «Versión».
             * @example 1.0
             */
            card_version?: string | null;
            /**
             * Chatbot Test
             * @description From the ficha's row «Prueba con el chatbot realizada».
             * @example Sí: «¿cómo calculo el OEE?», respuesta correcta.
             */
            chatbot_test?: string | null;
            /**
             * Confidential
             * @description From the ficha's row «¿Contiene datos confidenciales?».
             * @example No
             */
            confidential?: string | null;
            /**
             * Context
             * @description From the ficha's row «Sector o contexto de planta».
             * @example General
             */
            context?: string | null;
            /**
             * Conversion Issues
             * @description From the ficha's row «¿Hay problemas en la conversión a markdown?».
             * @example Las imágenes con texto pueden salir incompletas.
             */
            conversion_issues?: string | null;
            /**
             * Doc Type
             * @description From the ficha's row «Tipo de documento».
             * @example Manual
             */
            doc_type?: string | null;
            /**
             * Guide Questions
             * @description From the ficha's row «Preguntas guía que puede hacer al usuario».
             * @example ¿Cuál es el OEE de la línea y cómo se calcula?
             */
            guide_questions?: string | null;
            /**
             * Illustrative
             * @description From the ficha's row «¿Qué partes son ilustrativas y no deben usarse como datos reales?».
             * @example Las cifras del ejemplo de cálculo son ilustrativas.
             */
            illustrative?: string | null;
            /**
             * Importance
             * @description Section «Por qué es importante (visión de consultor experto)»: one item per reason.
             * @example [
             *       "Visibiliza las pérdidas ocultas."
             *     ]
             */
            importance?: string[];
            /**
             * Key Ideas
             * @description Section «Qué contiene», part «Ideas clave».
             * @example [
             *       "OEE = Disponibilidad x Rendimiento x Calidad."
             *     ]
             */
            key_ideas?: string[];
            /**
             * Language
             * @description From the ficha's row «Idioma original».
             * @example Español
             */
            language?: string | null;
            /**
             * Level
             * @description From the ficha's row «Nivel de profundidad».
             * @example Introductorio
             */
            level?: string | null;
            /**
             * Not Covered
             * @description From the ficha's row «¿Qué no cubre el documento?».
             * @example No detalla técnicas de análisis de causas.
             */
            not_covered?: string | null;
            /**
             * Observations
             * @description From the ficha's row «Observaciones».
             * @example Ninguna.
             */
            observations?: string | null;
            /**
             * Outdated
             * @description From the ficha's row «¿Está desactualizado o es específico de un contexto?».
             * @example Atemporal.
             */
            outdated?: string | null;
            /**
             * Phase
             * @description From the ficha's row «Fase de resolución de problemas a la que ayuda».
             * @example Definir el problema, planificar y seguir.
             */
            phase?: string | null;
            /**
             * Related
             * @description From the ficha's row «¿Con qué otros documentos de la base se complementa?».
             * @example Resolución de problemas, A3, DMAIC.
             */
            related?: string | null;
            /**
             * Restrictions
             * @description From the ficha's row «¿Hay restricciones de uso o derechos de autor?».
             * @example Uso interno.
             */
            restrictions?: string | null;
            /**
             * Retrieve When
             * @description From the ficha's row «¿En qué situaciones debe recuperar este documento?».
             * @example El usuario plantea averías, paradas o microparadas.
             */
            retrieve_when?: string | null;
            /**
             * Review Date
             * @description From the ficha's row «Fecha de revisión».
             * @example 20/11/2026
             */
            review_date?: string | null;
            /**
             * Source File
             * @description From the ficha's row «Archivo en la base de conocimiento». The file the author had in mind; the card is linked to its document by the API.
             * @example 03 OEE.ppt
             */
            source_file?: string | null;
            /**
             * Source Year
             * @description From the ficha's row «Fuente y año».
             * @example Documento interno. 2026.
             */
            source_year?: string | null;
            /**
             * Structure
             * @description Section «Qué contiene», part «Estructura o apartados principales»: one item per section or step.
             * @example [
             *       "Definición: qué es el OEE y sus tres pérdidas."
             *     ]
             */
            structure?: string[];
            /**
             * Summary
             * @description Section «Qué contiene»: the summary before its parts.
             * @example Manual de AYO que explica qué es el OEE y cómo se calcula.
             */
            summary: string;
            /**
             * Tags
             * @description From the ficha's row «Etiquetas (5 a 8)». Split on commas.
             * @example [
             *       "OEE",
             *       "disponibilidad",
             *       "rendimiento",
             *       "calidad"
             *     ]
             */
            tags?: string[];
            /**
             * Title
             * @description From the ficha's row «Título del documento».
             * @example Overall Equipment Effectiveness (OEE)
             */
            title: string;
            /**
             * Topic
             * @description From the ficha's row «Tema principal».
             * @example Overall Equipment Effectiveness (OEE)
             */
            topic: string;
            /**
             * Typical Errors
             * @description From the ficha's row «Errores típicos que debe detectar y señalar».
             * @example Confundir baja velocidad con paros menores.
             */
            typical_errors?: string | null;
            /**
             * Unfilled
             * @description Fields the ficha left as the template's `[…]` placeholder, in template order: the gaps still to fill.
             * @example [
             *       "review_date",
             *       "chatbot_test"
             *     ]
             */
            unfilled?: string[];
            /**
             * Vocabulary
             * @description Section «Qué contiene», part «Vocabulario propio que el chatbot debe usar».
             */
            vocabulary?: components["schemas"]["Term"][];
        };
        /**
         * CaseDetail
         * @description One case, from any channel: its header, the four facts, the annotations, the
         *     actions and the AI summary. The conversation and the turn traces are not here.
         */
        CaseDetail: {
            /**
             * Actions
             * @description The actions, oldest first; `overdue` is computed by the API.
             */
            actions: components["schemas"]["CopilotSessionAction"][];
            /**
             * Case Id
             * Format: uuid
             * @description The case.
             * @example 8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52
             */
            case_id: string;
            /**
             * Closed At
             * @description When it was closed (UTC); null while open.
             * @example null
             */
            closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             * @description When the case was opened (UTC).
             * @example 2026-11-12T09:30:58Z
             */
            created_at: string;
            /**
             * Events
             * @description The annotations, oldest first.
             */
            events: components["schemas"]["CopilotSessionEvent"][];
            /** @description The four facts. */
            fields: components["schemas"]["CopilotSessionFields"];
            /**
             * Phase
             * @description The current phase: `understand` (the four facts), `challenge` (evidence), `analyse` (the cause), `action` (actions with owner and date), `followup` (tracking them) or `closed`.
             * @example analyse
             * @enum {string}
             */
            phase: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * @description The AI summary, null until one is generated.
             * @example null
             */
            summary: components["schemas"]["CaseSummary"] | null;
            /**
             * Tenant
             * @description The case's tenant.
             * @example cliente-acme
             */
            tenant: string;
            /**
             * Title
             * @description What happens (`what`), on one line and cut to 80 characters; null until the copilot records it (as in the listing).
             * @example Merma del 4 % en el envasado de la línea 2
             */
            title: string | null;
            /**
             * Turns
             * @description Committed turns.
             * @example 4
             */
            turns: number;
            /**
             * Updated At
             * Format: date-time
             * @description When the last turn was committed, else when it was opened (UTC).
             * @example 2026-11-13T16:02:11Z
             */
            updated_at: string;
            /** @description What the case's model calls used: every turn plus the stored AI summary. Each figure adds what was reported; null when nothing reported it. */
            usage: components["schemas"]["LLMUsage"];
            /**
             * Version
             * @description Bumped by every committed turn.
             * @example 7
             */
            version: number;
            /**
             * Web Session Id
             * @description The web session linked to the case, to keep talking through `POST /copilot/messages`; null for a case opened from another channel.
             * @example 3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14
             */
            web_session_id: string | null;
        };
        /**
         * CaseListItem
         * @description One case of the listing, from any channel. Content is limited to the title.
         */
        CaseListItem: {
            /**
             * Case Id
             * Format: uuid
             * @description The case.
             * @example 8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52
             */
            case_id: string;
            /**
             * Closed At
             * @description When it was closed (UTC); null while open.
             * @example null
             */
            closed_at: string | null;
            /**
             * Created At
             * Format: date-time
             * @description When the case was opened (UTC).
             * @example 2026-11-12T09:30:58Z
             */
            created_at: string;
            /**
             * Overdue Actions
             * @description Pending actions past their due date, in `APP_TIMEZONE` (the same rule as `overdue` in the session view).
             * @example 1
             */
            overdue_actions: number;
            /**
             * Pending Actions
             * @description Actions not done yet.
             * @example 2
             */
            pending_actions: number;
            /**
             * Phase
             * @description The current phase: `understand` (the four facts), `challenge` (evidence), `analyse` (the cause), `action` (actions with owner and date), `followup` (tracking them) or `closed`.
             * @example analyse
             * @enum {string}
             */
            phase: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * Tenant
             * @description The case's tenant.
             * @example cliente-acme
             */
            tenant: string;
            /**
             * Title
             * @description What happens (`what`), on one line and cut to 80 characters; null until the copilot records it.
             * @example Merma del 4 % en el envasado de la línea 2
             */
            title: string | null;
            /**
             * Turns
             * @description Committed turns.
             * @example 4
             */
            turns: number;
            /**
             * Updated At
             * Format: date-time
             * @description When the last turn was committed, else when it was opened (UTC).
             * @example 2026-11-13T16:02:11Z
             */
            updated_at: string;
            /**
             * Web Session Id
             * @description The web session linked to the case, to keep talking through `POST /copilot/messages`; null for a case opened from another channel.
             * @example 3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14
             */
            web_session_id: string | null;
        };
        /**
         * CaseModelCall
         * @description One model call of the turn: content-free metadata as the provider reported it, never
         *     the prompt, text, tool arguments or reasoning.
         */
        CaseModelCall: {
            /**
             * Attempts
             * @description Requests made, retries included.
             * @example 1
             */
            attempts: number;
            /**
             * Cached Tokens
             * @description Of the input tokens, those read from the provider's prompt cache; null if not reported.
             * @example 6400
             */
            cached_tokens: number | null;
            /**
             * Completion Tokens
             * @description Output tokens, reasoning included; null if not reported.
             * @example 312
             */
            completion_tokens: number | null;
            /**
             * Cost
             * @description Cost in US dollars; null if not reported.
             * @example 0.00041
             */
            cost: number | null;
            /**
             * Finish Reason
             * @description Why the model stopped: `stop`, `tool_calls`, `length` (it hit `LLM_MAX_TOKENS`, reasoning included), ...; null if not reported.
             * @example tool_calls
             */
            finish_reason: string | null;
            /**
             * Generation Id
             * @description OpenRouter's id for the call, to look it up in its activity log; null if not reported.
             * @example gen-1764761234-AbCdEf
             */
            generation_id: string | null;
            /**
             * Latency Ms
             * @description How long the call took, retries and waits included.
             * @example 1830
             */
            latency_ms: number;
            /**
             * Model
             * @description The model that answered; null if not reported.
             * @example deepseek/deepseek-v4.1-flash-1017
             */
            model: string | null;
            /**
             * Phase
             * @description The phase the call ran in (a turn that changes phase has calls in two).
             * @example challenge
             * @enum {string}
             */
            phase: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * Prompt Tokens
             * @description Input tokens; null if not reported.
             * @example 7840
             */
            prompt_tokens: number | null;
            /**
             * Provider
             * @description The upstream provider OpenRouter routed the call to; null if not reported.
             * @example DeepInfra
             */
            provider: string | null;
            /**
             * Reasoning Tokens
             * @description Of the output tokens, those spent reasoning; null if not reported.
             * @example 190
             */
            reasoning_tokens: number | null;
            /**
             * Tool Calls
             * @description Tool calls the response made: the next ones in the trace's `tool_calls`, in order.
             * @example 2
             */
            tool_calls: number;
        };
        /**
         * CasePage
         * @description A page of cases.
         */
        CasePage: {
            /**
             * Items
             * @description The items of this page, possibly empty.
             */
            items: components["schemas"]["CaseListItem"][];
            /**
             * Limit
             * @description Page size requested.
             * @example 25
             */
            limit: number;
            /**
             * Offset
             * @description Number of matching items skipped.
             * @example 0
             */
            offset: number;
            /**
             * Total
             * @description Number of items matching the filters, across all pages.
             * @example 42
             */
            total: number;
        };
        /**
         * CaseRetrievedChunk
         * @description One knowledge chunk retrieved for the turn: ids, document and similarity, never its
         *     text.
         */
        CaseRetrievedChunk: {
            /**
             * Chunk Id
             * Format: uuid
             * @description The chunk, as it was then (reprocessing a document replaces its chunks).
             * @example 5b0d7c2e-9a41-4f3e-8c6d-2e1f0a9b7c34
             */
            chunk_id: string;
            /**
             * Chunk Index
             * @description The chunk's position in its document now (from 0), to open the document on it; null when the chunk is no longer stored: the document was reprocessed or replaced since (its chunks were replaced) or deleted.
             * @example 3
             */
            chunk_index: number | null;
            /**
             * Doc Id
             * @description The document it came from.
             * @example upload-1f2e3d4c5b6a
             */
            doc_id: string;
            /**
             * Document Deleted
             * @description The document no longer exists in the case's tenant.
             * @example false
             */
            document_deleted: boolean;
            /**
             * Document Title
             * @description The document's current title; null when it has none or was deleted.
             * @example Procedimiento de calibración de la llenadora
             */
            document_title: string | null;
            /**
             * Similarity
             * @description Cosine similarity to the query.
             * @example 0.82
             */
            similarity: number;
        };
        /**
         * CaseSummary
         * @description The stored AI summary of a case: a narrative generated on request, never updated by
         *     itself.
         */
        CaseSummary: {
            /**
             * Content
             * @description The summary, as the model wrote it (Markdown).
             * @example La línea 2 pierde un 4 % en el envasado desde el lunes 9. ...
             */
            content: string;
            /**
             * Generated At
             * Format: date-time
             * @description When it was generated (UTC).
             * @example 2026-11-13T16:05:40Z
             */
            generated_at: string;
            /**
             * Model
             * @description The model that wrote it.
             * @example openai/gpt-4.1-mini
             */
            model: string;
            /**
             * Source Version
             * @description The case `version` it was generated from.
             * @example 7
             */
            source_version: number;
            /**
             * Stale
             * @description The case has changed since (its `version` is past `source_version`): generate it again to include the latest turns.
             * @example false
             */
            stale: boolean;
            /** @description What generating it used: one call, its total tokens and cost (prompt and completion tokens are not stored, so null). Regenerating replaces it. */
            usage: components["schemas"]["LLMUsage"];
        };
        /**
         * CaseToolCall
         * @description One tool call of the turn: its name and outcome, never its arguments or result, except
         *     the question of a `search_knowledge` call and the documents it was narrowed to.
         */
        CaseToolCall: {
            /**
             * Argument Errors
             * @description Refused with `invalid_arguments`: which argument failed and on which rule, as `<argument>:<rule>` codes (a JSON Schema keyword, or `empty`), at most five; `(arguments)` when the argument is not one the tool defines. Never the values. Empty otherwise, and in traces recorded before it was stored.
             * @example [
             *       "content:maxLength"
             *     ]
             */
            argument_errors: string[];
            /**
             * Documents
             * @description `search_knowledge` only: the catalog documents (`doc_id`s, at most three) the search was narrowed to. Empty for a search of the whole knowledge base, for other tools, and in traces recorded before it was stored.
             * @example [
             *       "upload-1f2e3d4c5b6a"
             *     ]
             */
            documents: string[];
            /**
             * Error Code
             * @description Why it was refused (`invalid_arguments`, `criteria_not_met`, `transition_not_allowed`, ...); null when accepted.
             * @example criteria_not_met
             */
            error_code: string | null;
            /**
             * Missing
             * @description `propose_transition` refused with `criteria_not_met`: the codes of what the target phase still needs (`what`, `evidence`, ...); empty otherwise.
             * @example [
             *       "evidence"
             *     ]
             */
            missing: string[];
            /**
             * Name
             * @description The tool: `record_field`, `log_event`, `add_action`, `update_action`, `propose_transition` or `search_knowledge` (any other name was refused).
             * @example propose_transition
             */
            name: string;
            /**
             * Ok
             * @description Whether it was accepted. A refused call changed nothing.
             * @example false
             */
            ok: boolean;
            /**
             * Query
             * @description `search_knowledge` only (`RETRIEVAL_MODE=model`): the question the model searched with. It may hold customer content, like the messages. Null for other tools and for a search with invalid arguments.
             * @example cómo analizar paradas cortas por variación del material
             */
            query: string | null;
            /**
             * Target
             * @description `propose_transition` only: the phase proposed. Null for other tools, for a proposal with invalid arguments and in traces recorded before it was stored.
             * @example analyse
             */
            target: ("understand" | "challenge" | "analyse" | "action" | "followup" | "closed") | null;
        };
        /**
         * CaseTrace
         * @description The turn's metrics. No prompts, messages, tool arguments or retrieved text.
         */
        CaseTrace: {
            /**
             * Calls
             * @description The turn's model calls, in order; empty for turns recorded before they were stored (2026-12-03).
             */
            calls: components["schemas"]["CaseModelCall"][];
            /**
             * Capped
             * @description The turn hit `MAX_TOOL_ROUNDS` or `TURN_TIMEOUT_SECONDS` and ended with the fallback message.
             * @example false
             */
            capped: boolean;
            /**
             * Duration Ms
             * @description How long the turn took.
             * @example 2450
             */
            duration_ms: number;
            /**
             * Embed Ms
             * @description Time spent embedding the turn's knowledge searches, summed (a failed embedding included); null when the turn did not search, or was recorded before it was stored.
             * @example 420
             */
            embed_ms: number | null;
            /**
             * Model
             * @description The model that answered; null if no call returned.
             * @example openai/gpt-4.1-mini
             */
            model: string | null;
            /**
             * Prompts Version
             * @description The prompt files' version used.
             * @example draft-1
             */
            prompts_version: string;
            /**
             * Retrieval Error
             * @description Why the knowledge search failed (`embedding_failed`); null when it ran or was not needed.
             * @example null
             */
            retrieval_error: string | null;
            /**
             * Retrieved
             * @description The chunks retrieved, in the order the copilot saw them; empty when the phase does not search.
             */
            retrieved: components["schemas"]["CaseRetrievedChunk"][];
            /**
             * Search Ms
             * @description Time spent in the vector search of those searches, summed; null as `embed_ms`.
             * @example 35
             */
            search_ms: number | null;
            /**
             * Tool Calls
             * @description The tool calls, in order.
             */
            tool_calls: components["schemas"]["CaseToolCall"][];
            /** @description What the turn's model calls used, summed over them. */
            usage: components["schemas"]["LLMUsage"];
        };
        /**
         * CaseTurn
         * @description One committed turn: the user's message, the copilot's reply and the trace.
         */
        CaseTurn: {
            /**
             * Created At
             * Format: date-time
             * @description When the turn was committed (UTC).
             * @example 2026-11-12T09:31:05Z
             */
            created_at: string;
            /**
             * Phase After
             * @description The phase it ended in.
             * @example analyse
             * @enum {string}
             */
            phase_after: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * Phase Before
             * @description The phase the turn started in.
             * @example challenge
             * @enum {string}
             */
            phase_before: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /** @description What the copilot answered. */
            reply: components["schemas"]["CaseTurnMessage"];
            /** @description The turn's metrics. */
            trace: components["schemas"]["CaseTrace"];
            /**
             * Turn
             * @description The turn's number in the case, from 1.
             * @example 3
             */
            turn: number;
            /** @description What the user sent. */
            user_message: components["schemas"]["CaseTurnMessage"];
        };
        /**
         * CaseTurnMessage
         * @description One message of a turn.
         */
        CaseTurnMessage: {
            /**
             * Content
             * @description The message.
             * @example Tenemos un 4 % de merma en la llenadora de la línea 2.
             */
            content: string;
            /**
             * Created At
             * Format: date-time
             * @description When it was stored (UTC).
             * @example 2026-11-12T09:30:58Z
             */
            created_at: string;
            /**
             * State At Time
             * @description The phase when it was sent: the user message carries the phase its turn started in, the reply the phase it ended in.
             * @example understand
             * @enum {string}
             */
            state_at_time: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
        };
        /**
         * CaseTurnPage
         * @description A page of a case's turns, oldest first.
         */
        CaseTurnPage: {
            /**
             * Items
             * @description The items of this page, possibly empty.
             */
            items: components["schemas"]["CaseTurn"][];
            /**
             * Limit
             * @description Page size requested.
             * @example 25
             */
            limit: number;
            /**
             * Offset
             * @description Number of matching items skipped.
             * @example 0
             */
            offset: number;
            /**
             * Total
             * @description The case's committed turns.
             * @example 4
             */
            total: number;
        };
        /**
         * Chunk
         * @description One stored chunk of a document.
         */
        Chunk: {
            /**
             * Char Count
             * @description Length of `chunk_text` in characters (not bytes).
             * @example 86
             */
            char_count: number;
            /**
             * Chunk Index
             * @description Position of the chunk in the document, from 0.
             * @example 2
             */
            chunk_index: number;
            /**
             * Chunk Text
             * @description The chunk's text. The text that was embedded is `heading`, a blank line and this text (only this text when `heading` is null).
             * @example Comprobar la presión de la junta antes de cada turno y anotar el valor en el registro.
             */
            chunk_text: string;
            /**
             * Embedding
             * @description The stored vector, one float per dimension of the embedding model. Null unless `include_embedding=true`.
             * @example null
             */
            embedding: number[] | null;
            /**
             * Heading
             * @description Path of the Markdown headings the chunk sits under, joined with ` > `; null before the first heading.
             * @example PRO-014 Control de sellado > 3. Pasos
             */
            heading: string | null;
        };
        /**
         * ChunkPage
         * @description A page of a document's chunks.
         */
        ChunkPage: {
            /**
             * Items
             * @description The items of this page, possibly empty.
             */
            items: components["schemas"]["Chunk"][];
            /**
             * Limit
             * @description Page size requested.
             * @example 50
             */
            limit: number;
            /**
             * Offset
             * @description Number of matching items skipped.
             * @example 0
             */
            offset: number;
            /**
             * Total
             * @description Number of items matching the filters, across all pages.
             * @example 42
             */
            total: number;
        };
        /**
         * ChunkingSettings
         * @description How new uploads and reprocesses are chunked.
         */
        ChunkingSettings: {
            /**
             * Chunk Overlap
             * @description Characters shared by consecutive chunks of a split section (`CHUNK_OVERLAP`).
             * @example 80
             */
            chunk_overlap: number;
            /**
             * Chunk Size
             * @description Target chunk size in characters (`CHUNK_SIZE`).
             * @example 800
             */
            chunk_size: number;
            /**
             * Chunker Config
             * @description All of the above as one string: a document whose `chunker_config` differs is outdated (`chunker_changed`).
             * @example md-header+recursive@v3/size=800/overlap=80/min=100/merge=fwd,back1.5x,keep/breadcrumb=1
             */
            chunker_config: string;
            /**
             * Chunker Version
             * @description Version of the chunking algorithm and of the embedded text format.
             * @example md-header+recursive@v3
             */
            chunker_version: string;
            /**
             * Min Chunk Size
             * @description Chunks shorter than this are merged into a neighbour (`MIN_CHUNK_SIZE`).
             * @example 100
             */
            min_chunk_size: number;
        };
        /**
         * CopilotMessageRequest
         * @description One message from the plant team to the copilot.
         * @example {
         *       "session_id": "3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14",
         *       "tenant": "cliente-acme",
         *       "text": "Tenemos un 4 % de merma en la llenadora de la línea 2.",
         *       "user_id": "operario-17"
         *     }
         */
        CopilotMessageRequest: {
            /**
             * Session Id
             * Format: uuid
             * @description The conversation, generated by the client (a UUID). The first message of a session opens a case; the next ones continue it.
             * @example 3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14
             */
            session_id: string;
            /**
             * Tenant
             * @description The customer. A session belongs to the tenant of its first message; another tenant gets `422 tenant_mismatch`.
             * @example cliente-acme
             */
            tenant: string;
            /**
             * Text
             * @description The message. Surrounding whitespace is removed; 1 to `MAX_USER_MESSAGE_CHARS` (default 4000) characters remain. Never logged.
             * @example Tenemos un 4 % de merma en la llenadora de la línea 2.
             */
            text: string;
            /**
             * User Id
             * @description Who writes, 1 to 200 characters; optional. Recorded as the case's creator on the first message.
             * @example operario-17
             */
            user_id?: string | null;
        };
        /**
         * CopilotMessageResponse
         * @description The copilot's reply and where the case stands after the turn.
         * @example {
         *       "case_id": "8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52",
         *       "phase": "challenge",
         *       "phase_changed": true,
         *       "previous_phase": "understand",
         *       "reply": "Entendido. ¿Qué datos tenéis de la llenadora desde el lunes?",
         *       "session_id": "3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14",
         *       "tools_used": [
         *         {
         *           "name": "record_field",
         *           "ok": true
         *         },
         *         {
         *           "name": "propose_transition",
         *           "ok": true
         *         }
         *       ],
         *       "turn": 3
         *     }
         */
        CopilotMessageResponse: {
            /**
             * Case Id
             * Format: uuid
             * @description The case behind the session: the same for every message of the session.
             * @example 8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52
             */
            case_id: string;
            /**
             * Phase
             * @description The phase after the turn: `understand` (the four facts), `challenge` (evidence), `analyse` (the cause), `action` (actions with owner and date), `followup` (tracking them) or `closed`.
             * @example challenge
             * @enum {string}
             */
            phase: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * Phase Changed
             * @description Whether the turn moved the case to another phase.
             * @example true
             */
            phase_changed: boolean;
            /**
             * Previous Phase
             * @description The phase before the turn.
             * @example understand
             * @enum {string}
             */
            previous_phase: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * Reply
             * @description The copilot's answer, in Spanish. When a phase changed, it already opens the new phase.
             * @example Entendido. ¿Qué datos tenéis de la llenadora desde el lunes?
             */
            reply: string;
            /**
             * Session Id
             * Format: uuid
             * @description The session, as sent.
             * @example 3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14
             */
            session_id: string;
            /**
             * Tools Used
             * @description The tool calls of the turn, in order; empty when the copilot only wrote.
             */
            tools_used: components["schemas"]["ToolUse"][];
            /**
             * Turn
             * @description The turn's number in the case, from 1.
             * @example 3
             */
            turn: number;
        };
        /**
         * CopilotSession
         * @description A session's case, for inspection while testing. No prompts, traces or retrieved
         *     text.
         */
        CopilotSession: {
            /**
             * Actions
             * @description The actions, oldest first.
             */
            actions: components["schemas"]["CopilotSessionAction"][];
            /**
             * Case Id
             * Format: uuid
             * @description The case behind the session.
             * @example 8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52
             */
            case_id: string;
            /**
             * Events
             * @description The annotations, oldest first.
             */
            events: components["schemas"]["CopilotSessionEvent"][];
            /** @description The four facts. */
            fields: components["schemas"]["CopilotSessionFields"];
            /**
             * Messages
             * @description The conversation, oldest first.
             */
            messages: components["schemas"]["CopilotSessionMessage"][];
            /**
             * Phase
             * @description The current phase: `understand` (the four facts), `challenge` (evidence), `analyse` (the cause), `action` (actions with owner and date), `followup` (tracking them) or `closed`.
             * @example analyse
             * @enum {string}
             */
            phase: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
            /**
             * Session Id
             * Format: uuid
             * @description The session.
             * @example 3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14
             */
            session_id: string;
            /**
             * Tenant
             * @description The case's tenant.
             * @example cliente-acme
             */
            tenant: string;
            /**
             * Turns
             * @description Committed turns.
             * @example 4
             */
            turns: number;
            /**
             * Version
             * @description Bumped by every committed turn.
             * @example 7
             */
            version: number;
        };
        /**
         * CopilotSessionAction
         * @description An agreed action.
         */
        CopilotSessionAction: {
            /**
             * Description
             * @description What to do.
             * @example Recalibrar el sensor de nivel de la llenadora
             */
            description: string;
            /**
             * Due Date
             * Format: date
             * @description By when.
             * @example 2026-11-20
             */
            due_date: string;
            /**
             * Id
             * @description The action's id.
             * @example 3
             */
            id: number;
            /**
             * Overdue
             * @description Pending and past its due date, in `APP_TIMEZONE` (computed, not stored).
             * @example false
             */
            overdue: boolean;
            /**
             * Owner
             * @description Who does it.
             * @example Ana (mantenimiento)
             */
            owner: string;
            /**
             * Status
             * @description `pending` or `done`.
             * @example pending
             * @enum {string}
             */
            status: "pending" | "done";
        };
        /**
         * CopilotSessionEvent
         * @description An annotation the copilot recorded: evidence, a hypothesis, a discarded hypothesis or
         *     the validated cause.
         */
        CopilotSessionEvent: {
            /**
             * Content
             * @description The annotation, as recorded.
             * @example El sensor de nivel marca 3 mm de más desde el cambio de formato
             */
            content: string;
            /**
             * Created At
             * Format: date-time
             * @description When it was recorded (UTC).
             * @example 2026-11-12T09:31:04Z
             */
            created_at: string;
            /**
             * Event Type
             * @description What kind of annotation it is.
             * @example evidence
             * @enum {string}
             */
            event_type: "evidence" | "hypothesis" | "hypothesis_discarded" | "validated_cause";
            /**
             * Id
             * @description The annotation's id, in recording order.
             * @example 12
             */
            id: number;
            /**
             * State At Time
             * @description The phase it was recorded in.
             * @example challenge
             * @enum {string}
             */
            state_at_time: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
        };
        /**
         * CopilotSessionFields
         * @description The four facts of the problem; null until recorded.
         */
        CopilotSessionFields: {
            /**
             * Since
             * @description Since when.
             * @example Desde el lunes 9
             */
            since: string | null;
            /**
             * Standard
             * @description What should happen instead (the standard).
             * @example Merma máxima del 1,5 %
             */
            standard: string | null;
            /**
             * What
             * @description What happens.
             * @example Merma del 4 % en el envasado
             */
            what: string | null;
            /**
             * Where
             * @description Where it happens.
             * @example Línea 2, llenadora
             */
            where: string | null;
        };
        /**
         * CopilotSessionMessage
         * @description One message of the conversation.
         */
        CopilotSessionMessage: {
            /**
             * Content
             * @description The message.
             * @example Tenemos un 4 % de merma en la llenadora de la línea 2.
             */
            content: string;
            /**
             * Created At
             * Format: date-time
             * @description When it was stored (UTC).
             * @example 2026-11-12T09:30:58Z
             */
            created_at: string;
            /**
             * Role
             * @description `user` (the plant team) or `assistant` (the copilot).
             * @example user
             * @enum {string}
             */
            role: "user" | "assistant";
            /**
             * State At Time
             * @description The phase when it was sent: a user message carries the phase its turn started in, a reply the phase it ended in.
             * @example understand
             * @enum {string}
             */
            state_at_time: "understand" | "challenge" | "analyse" | "action" | "followup" | "closed";
        };
        /**
         * CopilotSettings
         * @description The models and prompt versions the copilot uses; never the provider key.
         */
        CopilotSettings: {
            /**
             * Configured
             * @description Whether a model provider key is set (`OPENROUTER_API_KEY`); without one, messages and summaries answer `503 llm_not_configured`. The key is never returned.
             * @example true
             */
            configured: boolean;
            /**
             * Model
             * @description The conversation's model (`LLM_MODEL`).
             * @example mistralai/mistral-small-3.2-24b-instruct
             */
            model: string;
            /**
             * Prompts Version
             * @description The conversation prompts' version (`PROMPTS_VERSION`).
             * @example draft-1
             */
            prompts_version: string;
            /**
             * Summary Max Tokens
             * @description The most tokens a summary may take (`SUMMARY_MAX_TOKENS`).
             * @example 800
             */
            summary_max_tokens: number;
            /**
             * Summary Model
             * @description The model a new AI case summary uses: `SUMMARY_MODEL`, else `LLM_MODEL`.
             * @example mistralai/mistral-small-3.2-24b-instruct
             */
            summary_model: string;
            /**
             * Summary Model Source
             * @description Where `summary_model` comes from: `SUMMARY_MODEL` (`summary_model`) or, when that is unset, `LLM_MODEL` (`llm_model`).
             * @example llm_model
             * @enum {string}
             */
            summary_model_source: "summary_model" | "llm_model";
            /**
             * Summary Prompts Version
             * @description The summary prompt's version (`SUMMARY_PROMPTS_VERSION`).
             * @example summary-draft-1
             */
            summary_prompts_version: string;
        };
        /**
         * DatabaseHealth
         * @description One query through the connection pool, run on every request. Where the database
         *     runs is given as a category only: never its host or URL.
         */
        DatabaseHealth: {
            /**
             * Error
             * @description `timeout` (no answer, or no free connection, within 2 s) or `connection failed`; null when up.
             * @example timeout
             */
            error: string | null;
            /**
             * Latency Ms
             * @description How long the check took, waiting for a connection included.
             * @example 4
             */
            latency_ms: number;
            /**
             * Location
             * @description Where it runs, from `DATABASE_URL`: `local` (localhost or a Unix socket), `neon` (a `*.neon.tech` host, pooled or direct) or `remote` (any other host). Known even when it is down.
             * @example neon
             * @enum {string}
             */
            location: "local" | "neon" | "remote";
            /**
             * Pgvector Version
             * @description Version of the `vector` extension; null when down or not installed.
             * @example 0.8.1
             */
            pgvector_version: string | null;
            /**
             * Postgres Version
             * @description PostgreSQL server version, its number only; null when down.
             * @example 18.1
             */
            postgres_version: string | null;
            /**
             * Status
             * @description `up` if the query answered in time.
             * @example up
             * @enum {string}
             */
            status: "up" | "down";
        };
        /**
         * DeletedDocument
         * @description A document that was deleted, with its chunks.
         */
        DeletedDocument: {
            /**
             * Chunk Count
             * @description Chunks deleted with it.
             * @example 12
             */
            chunk_count: number;
            /**
             * Doc Id
             * @description Id of the deleted document.
             * @example upload-1890b5dc5335
             */
            doc_id: string;
            /**
             * Tenant
             * @description Tenant it belonged to.
             * @example acme
             */
            tenant: string;
        };
        /**
         * Document
         * @description A stored document, the same in the listing and on its own. `status` compares it with
         *     the current settings.
         */
        Document: {
            /**
             * Chunk Count
             * @description Number of stored chunks.
             * @example 12
             */
            chunk_count: number;
            /**
             * Chunk Signature
             * @description Hash of the content and `chunker_config`.
             * @example 4e1b9c0d7a2f5e8b3c6d9a0f1e4b7c2d5a8f3e6b9c0d1a4f7e2b5c8d3a6f9e0b
             */
            chunk_signature: string;
            /**
             * Chunked At
             * @description When the current chunks were made (UTC).
             * @example 2026-10-15T09:30:01Z
             */
            chunked_at: string | null;
            /**
             * Chunker Config
             * @description Chunking settings the document was processed with (null if indexed before they were recorded).
             * @example md-header+recursive@v3/size=800/overlap=80/min=100/merge=fwd,back1.5x,keep/breadcrumb=1
             */
            chunker_config: string | null;
            /**
             * Content Hash
             * @description SHA-256 (hex) of the stored Markdown; equal hashes mean equal content.
             * @example 9f2c1a7e5b0d4c3a8e6f1b2d7c9a0e4f3b5d8c1a2e7f6b9d0c4a3e8f5b1d2c7a
             */
            content_hash: string;
            /**
             * Created At
             * Format: date-time
             * @description First upload (UTC).
             * @example 2026-10-15T09:30:00Z
             */
            created_at: string;
            /**
             * Doc Id
             * @description Stable id of the document, derived from the tenant and the source key.
             * @example upload-1890b5dc5335
             */
            doc_id: string;
            /**
             * Embed Signature
             * @description Hash of `chunk_signature` and `embedder_config`. An upload whose signature equals it is `up_to_date`.
             * @example 17047d562b7e9a3c0f5d8b1e4a7c2f6d9b0e3a8c5f1d4b7e2a9c6f0d3b8e5a1c
             */
            embed_signature: string;
            /**
             * Embedded At
             * @description When the current chunks were embedded (UTC).
             * @example 2026-10-15T09:30:04Z
             */
            embedded_at: string | null;
            /**
             * Embedder Config
             * @description Embedding model and dimensions the document was processed with (null if indexed before they were recorded).
             * @example voyage-4/document/1024
             */
            embedder_config: string | null;
            /**
             * Has Card
             * @description Whether the document has a card (its ficha): `GET /admin/documents/{doc_id}/card`.
             * @example true
             */
            has_card: boolean;
            /**
             * Outdated Reason
             * @description Why it is `outdated` (null when `indexed`): the chunking settings changed, the embedding model changed, or `unknown` (indexed before the settings were recorded). The chunker wins when both changed.
             * @example null
             */
            outdated_reason: ("chunker_changed" | "embedder_changed" | "unknown") | null;
            /**
             * Size Bytes
             * @description Size of the stored Markdown in bytes (UTF-8, after normalization).
             * @example 8421
             */
            size_bytes: number | null;
            /**
             * Source Key
             * @description Name that identifies the document within the tenant. Uploading with the same `tenant` and `source_key` replaces it.
             * @example pro-014-control-sellado.md
             */
            source_key: string;
            /**
             * Status
             * @description `indexed`: processed with the current chunking and embedding settings. `outdated`: the current settings would index it differently; reprocess or upload it again.
             * @example indexed
             * @enum {string}
             */
            status: "indexed" | "outdated";
            /**
             * Tenant
             * @description Tenant the document belongs to.
             * @example acme
             */
            tenant: string;
            /**
             * Title
             * @description Display title: given at upload, else the first `# ` heading, else the file name.
             * @example PRO-014 Control de sellado
             */
            title: string | null;
            /**
             * Updated At
             * Format: date-time
             * @description Last change: upload or rename (UTC).
             * @example 2026-10-15T09:30:00Z
             */
            updated_at: string;
        };
        /**
         * DocumentCard
         * @description A document's card: its ficha read into fields. The ficha's Markdown is stored too,
         *     so the card can be read again when the parser changes.
         */
        DocumentCard: {
            /**
             * Content Sha256
             * @description SHA-256 (hex) of the stored ficha (UTF-8, after normalization).
             * @example 9f2c1a7e5b0d4c3a8e6f1b2d7c9a0e4f3b5d8c1a2e7f6b9d0c4a3e8f5b1d2c7a
             */
            content_sha256: string;
            /**
             * Created At
             * Format: date-time
             * @description When the document first got a card (UTC).
             * @example 2026-12-04T09:30:00Z
             */
            created_at: string;
            /**
             * Doc Id
             * @description The document the card describes.
             * @example upload-1890b5dc5335
             */
            doc_id: string;
            /** @description What the ficha says, by field. */
            fields: components["schemas"]["CardFields"];
            /**
             * Markdown
             * @description The stored ficha (Markdown, after normalization): download it, edit it and store it again to replace the card.
             * @example ## Ficha de documento para la base de conocimiento del copiloto
             *
             *     ...
             */
            markdown: string;
            /**
             * Parser Version
             * @description Version of the parser that read the fields from the ficha.
             * @example 1
             */
            parser_version: string;
            /**
             * Source Key
             * @description File name of the ficha the card was read from.
             * @example Ficha de documento_03 OEE.md
             */
            source_key: string;
            /**
             * Updated At
             * Format: date-time
             * @description Last change of the card (UTC); storing the same ficha again does not move it.
             * @example 2026-12-04T09:30:00Z
             */
            updated_at: string;
        };
        /**
         * DocumentDeleteRequest
         * @description The documents to delete at once.
         */
        DocumentDeleteRequest: {
            /**
             * Doc Ids
             * @description Ids of the documents to delete: 1 to 100, no repeats.
             * @example [
             *       "upload-1890b5dc5335",
             *       "upload-4be0c2a91d7f"
             *     ]
             */
            doc_ids: string[];
        };
        /**
         * DocumentDeleteResult
         * @description What a bulk delete did. Both lists keep the order of the request.
         */
        DocumentDeleteResult: {
            /**
             * Deleted
             * @description The documents deleted, with their chunks.
             * @example [
             *       {
             *         "chunk_count": 12,
             *         "doc_id": "upload-1890b5dc5335",
             *         "tenant": "acme"
             *       }
             *     ]
             */
            deleted: components["schemas"]["DeletedDocument"][];
            /**
             * Not Found
             * @description Requested ids with no document (never stored, or already deleted).
             * @example [
             *       "upload-4be0c2a91d7f"
             *     ]
             */
            not_found: string[];
        };
        /**
         * DocumentPage
         * @description A page of documents.
         */
        DocumentPage: {
            /**
             * Items
             * @description The items of this page, possibly empty.
             */
            items: components["schemas"]["Document"][];
            /**
             * Limit
             * @description Page size requested.
             * @example 25
             */
            limit: number;
            /**
             * Offset
             * @description Number of matching items skipped.
             * @example 0
             */
            offset: number;
            /**
             * Total
             * @description Number of items matching the filters, across all pages.
             * @example 42
             */
            total: number;
        };
        /**
         * DocumentStatusCounts
         * @description How the stored documents compare with the current settings, across all tenants.
         */
        DocumentStatusCounts: {
            /**
             * Indexed
             * @description Documents the current settings would index the same way.
             * @example 9
             */
            indexed: number;
            /** @description The other documents, by reason; reprocessing brings them up to date. */
            outdated: components["schemas"]["OutdatedCounts"];
            /**
             * Total
             * @description Stored documents.
             * @example 12
             */
            total: number;
        };
        /**
         * DocumentUpdate
         * @description Changes to a document that need no reprocessing. Only the title, for now.
         */
        DocumentUpdate: {
            /**
             * Title
             * @description New display title. Surrounding whitespace is removed; 1 to 200 characters remain.
             * @example PRO-014 Control de sellado (rev. 3)
             */
            title: string;
        };
        /**
         * EmbeddingHealth
         * @description The embedding provider: a check embedding one short word (cached for 60 s), and the
         *     outcome of the last real embedding calls since the service started.
         */
        EmbeddingHealth: {
            /**
             * Cached
             * @description Whether this is the result of an earlier check (up to 60 s old). `refresh=true` always checks again.
             * @example true
             */
            cached: boolean;
            /**
             * Checked At
             * Format: date-time
             * @description When the check ran (UTC); older than this request when `cached`.
             * @example 2026-11-05T10:14:03Z
             */
            checked_at: string;
            /**
             * Error
             * @description Why the check failed; null when up.
             * @example Embedding provider unreachable (ReadTimeout)
             */
            error: string | null;
            /**
             * Last Error
             * @description Why that call failed.
             * @example Embedding provider returned HTTP 503
             */
            last_error: string | null;
            /**
             * Last Error At
             * @description Last failed embedding call by an upload, a reprocess or a search (UTC); null if none since the service started.
             * @example 2026-11-05T10:12:10Z
             */
            last_error_at: string | null;
            /**
             * Last Success At
             * @description Last successful embedding call by an upload, a reprocess or a search (UTC); null if none since the service started.
             * @example 2026-11-05T09:58:41Z
             */
            last_success_at: string | null;
            /**
             * Latency Ms
             * @description How long the check took.
             * @example 180
             */
            latency_ms: number;
            /**
             * Provider
             * @description Embedding provider (`EMBEDDING_PROVIDER`); `fake` is always up.
             * @example voyage
             * @enum {string}
             */
            provider: "voyage" | "fake";
            /**
             * Status
             * @description `up` if the check embedded its word within 5 s, without retries.
             * @example up
             * @enum {string}
             */
            status: "up" | "down";
        };
        /**
         * EmbeddingSettings
         * @description How chunks are embedded. No keys or URLs.
         */
        EmbeddingSettings: {
            /**
             * Batch Size
             * @description Texts per provider request (`EMBEDDING_BATCH_SIZE`).
             * @example 128
             */
            batch_size: number;
            /**
             * Dimensions
             * @description Vector size (`EMBEDDING_DIMENSIONS`); the database column must match.
             * @example 1024
             */
            dimensions: number;
            /**
             * Embedder Config
             * @description Model and dimensions as one string: a document whose `embedder_config` differs is outdated (`embedder_changed`).
             * @example voyage-4/document/1024
             */
            embedder_config: string;
            /**
             * Model
             * @description Embedding model (`EMBEDDING_MODEL`).
             * @example voyage-4
             */
            model: string;
            /**
             * Provider
             * @description Embedding provider (`EMBEDDING_PROVIDER`); `fake` is for tests and local runs.
             * @example voyage
             * @enum {string}
             */
            provider: "voyage" | "fake";
        };
        /**
         * ErrorItem
         * @description One error. The items of FastAPI's `HTTPValidationError` have this shape too.
         */
        ErrorItem: {
            /**
             * Ctx
             * @description Extra details, such as the expected pattern. Request validation errors only.
             */
            ctx?: {
                [key: string]: unknown;
            } | null;
            /**
             * Input
             * @description The rejected value. Request validation errors only.
             */
            input?: unknown;
            /**
             * Loc
             * @description Where the error is: `["body", "<field>"]`, `["header", "x-api-key"]`, or `[]` when no single input is at fault.
             * @example [
             *       "body",
             *       "file"
             *     ]
             */
            loc: (string | number)[];
            /**
             * Msg
             * @description Human-readable explanation.
             * @example file is empty
             */
            msg: string;
            /**
             * Type
             * @description Stable, machine-readable error code: branch on this, not on `msg`.
             * @example file_empty
             */
            type: string;
        };
        /**
         * ErrorResponse
         * @description The body of every error response.
         * @example {
         *       "detail": [
         *         {
         *           "loc": [
         *             "body",
         *             "file"
         *           ],
         *           "msg": "file is empty",
         *           "type": "file_empty"
         *         }
         *       ]
         *     }
         */
        ErrorResponse: {
            /**
             * Detail
             * @description One or more errors.
             */
            detail: components["schemas"]["ErrorItem"][];
        };
        /** HealthResponse */
        HealthResponse: {
            /**
             * Status
             * @description Always `ok` when the process is serving.
             * @example ok
             * @constant
             */
            status: "ok";
        };
        /**
         * IndexingSettings
         * @description The settings new uploads and reprocesses use, the documents' status against them,
         *     and the copilot's models. The name is historical (it held indexing settings only).
         */
        IndexingSettings: {
            /** @description Chunking settings. */
            chunking: components["schemas"]["ChunkingSettings"];
            /** @description The copilot's models and prompt versions. */
            copilot: components["schemas"]["CopilotSettings"];
            /** @description Document counts by status. */
            documents: components["schemas"]["DocumentStatusCounts"];
            /** @description Embedding settings. */
            embedding: components["schemas"]["EmbeddingSettings"];
            /** @description Upload limits. */
            uploads: components["schemas"]["UploadSettings"];
        };
        /**
         * IngestResponse
         * @description The outcome of an upload or a reprocess. Sent without the optional fields when
         *     `up_to_date`.
         * @example {
         *       "chunk_count": 12,
         *       "doc_id": "upload-1890b5dc5335",
         *       "embed_signature": "17047d562b7e9a3c0f5d8b1e4a7c2f6d9b0e3a8c5f1d4b7e2a9c6f0d3b8e5a1c",
         *       "embedding_model": "voyage-4",
         *       "status": "indexed"
         *     }
         */
        IngestResponse: {
            /**
             * Chunk Count
             * @description Number of chunks stored. Only when `indexed`.
             * @example 12
             */
            chunk_count?: number | null;
            /**
             * Doc Id
             * @description Stable id of the document, derived from the tenant and the source key.
             * @example upload-1890b5dc5335
             */
            doc_id: string;
            /**
             * Embed Signature
             * @description Signature that decides whether a later upload is `up_to_date`: the document's `embed_signature`. Only when `indexed`.
             * @example 17047d562b7e9a3c0f5d8b1e4a7c2f6d9b0e3a8c5f1d4b7e2a9c6f0d3b8e5a1c
             */
            embed_signature?: string | null;
            /**
             * Embedding Model
             * @description Embedding model used for the chunks. Only when `indexed`.
             * @example voyage-4
             */
            embedding_model?: string | null;
            /**
             * Status
             * @description `indexed`: chunked, embedded and stored (HTTP 201 on upload, 200 on reprocess). `up_to_date`: the stored version has the same content and settings, nothing was done (HTTP 200).
             * @example indexed
             * @enum {string}
             */
            status: "indexed" | "up_to_date";
        };
        /**
         * LLMUsage
         * @description Model usage as the provider reported it: calls, tokens and cost. The same shape for
         *     a turn, the AI summary and a whole case; a total adds what was reported, and a figure
         *     is null when nothing reported it.
         */
        LLMUsage: {
            /**
             * Completion Tokens
             * @description Output tokens; null if not reported.
             * @example 210
             */
            completion_tokens: number | null;
            /**
             * Cost
             * @description Cost in US dollars (OpenRouter credits, which are dollar-denominated; the fee on buying credits is not included); null if not reported.
             * @example 0.0021
             */
            cost: number | null;
            /**
             * Llm Calls
             * @description Model calls.
             * @example 2
             */
            llm_calls: number;
            /**
             * Prompt Tokens
             * @description Input tokens; null if not reported.
             * @example 3120
             */
            prompt_tokens: number | null;
            /**
             * Total Tokens
             * @description All tokens; null if not reported.
             * @example 3330
             */
            total_tokens: number | null;
        };
        /**
         * OutdatedCounts
         * @description Outdated documents by reason, as `outdated_reason` reports them. A document whose
         *     chunker and embedder configs both differ counts as `chunker_changed` only.
         */
        OutdatedCounts: {
            /**
             * Chunker Changed
             * @description Chunked with other chunking settings.
             * @example 2
             */
            chunker_changed: number;
            /**
             * Embedder Changed
             * @description Same chunking, embedded with another model or vector size.
             * @example 1
             */
            embedder_changed: number;
            /**
             * Unknown
             * @description Indexed before configs were stored: their settings are not known.
             * @example 0
             */
            unknown: number;
        };
        /**
         * SearchDebug
         * @description How the search ran, for diagnosis.
         */
        SearchDebug: {
            /**
             * Chunker Config
             * @description Current chunking settings (documents chunked otherwise are still searched).
             * @example md-header+recursive@v3/size=800/overlap=80/min=100/merge=fwd,back1.5x,keep/breadcrumb=1
             */
            chunker_config: string;
            /**
             * Embedded Query
             * @description The text sent to the embedding provider: the trimmed query. The provider adds its own retrieval prompt for `input_type`.
             * @example ¿Qué herramienta uso si tengo muchos tipos de defecto?
             */
            embedded_query: string;
            /**
             * Embedder Config
             * @description Embedding model and dimensions searched with; documents with another value are skipped unless `include_outdated`.
             * @example voyage-4/document/1024
             */
            embedder_config: string;
            /**
             * Input Type
             * @description How the query was embedded (documents are embedded as `document`).
             * @example query
             * @constant
             */
            input_type: "query";
            /** @description Durations of the stages. */
            timings_ms: components["schemas"]["SearchTimings"];
        };
        /**
         * SearchHitResult
         * @description One chunk found, with what a result list shows of its document.
         */
        SearchHitResult: {
            /**
             * Char Count
             * @description Length of `chunk_text` in characters (not bytes).
             * @example 148
             */
            char_count: number;
            /**
             * Chunk Id
             * Format: uuid
             * @description Stable id of the chunk until its document is reprocessed or replaced.
             * @example 0b9f6c1e-3d2a-4f5b-8c7d-9e0a1b2c3d4e
             */
            chunk_id: string;
            /**
             * Chunk Index
             * @description Position of the chunk in its document, from 0 (as in the chunks listing).
             * @example 3
             */
            chunk_index: number;
            /**
             * Chunk Text
             * @description The chunk's text (without the heading path that was embedded with it).
             * @example Usa el diagrama de Pareto cuando tengas muchos tipos de defecto y necesites decidir cuáles atacar primero: el 20% de las causas suele explicar el 80%.
             */
            chunk_text: string;
            /**
             * Doc Id
             * @description The document the chunk belongs to (link to its detail).
             * @example upload-3f9a1c2b7d4e
             */
            doc_id: string;
            /**
             * Document Title
             * @description The document's display title.
             * @example Método Pareto
             */
            document_title: string | null;
            /**
             * Embedder Outdated
             * @description The document was embedded with another (or an unknown) embedding model: its similarity is not comparable. Only true with `include_outdated`; reprocess the document to fix it.
             * @example false
             */
            embedder_outdated: boolean;
            /**
             * Heading
             * @description Path of the Markdown headings the chunk sits under, joined with ` > `; null before the first heading.
             * @example Método Pareto > Cuándo aplicarlo
             */
            heading: string | null;
            /**
             * Rank
             * @description Position in the results, from 1.
             * @example 1
             */
            rank: number;
            /**
             * Similarity
             * @description Cosine similarity between the query and the chunk, rounded to 4 decimals: 1 for the same direction, 0 for unrelated, negative for opposite. Results are ordered by it, highest first; ties by `chunk_id`.
             * @example 0.8734
             */
            similarity: number;
            /**
             * Source Key
             * @description Name that identifies the document within its tenant.
             * @example pareto.md
             */
            source_key: string;
            /**
             * Tenant
             * @description Tenant the document belongs to.
             * @example ayo
             */
            tenant: string;
        };
        /**
         * SearchRequest
         * @description A question to find the nearest chunks for, and where to look.
         */
        SearchRequest: {
            /**
             * Debug
             * @description Add `debug` to the answer: the text embedded, the configs and timings.
             * @default false
             * @example false
             */
            debug: boolean;
            /**
             * Doc Ids
             * @description Search only these documents, 1 to 50 ids, no repeats; null searches every document. Useful to debug one document. Unknown ids add no results.
             * @example [
             *       "upload-1890b5dc5335"
             *     ]
             */
            doc_ids?: string[] | null;
            /**
             * Include Outdated
             * @description Also search documents embedded with another embedding model (or an unknown one), flagged with `embedder_outdated`. Their vectors live in another space, so their similarities are not comparable; by default they are skipped and counted in `skipped`. A chunking change alone never skips a document.
             * @default false
             * @example false
             */
            include_outdated: boolean;
            /**
             * Min Similarity
             * @description Drop results whose `similarity` is below this, 0 to 1; null keeps them all. Not calibrated yet: the evaluation harness reports the similarities of answerable and unanswerable questions to choose it.
             * @example 0.5
             */
            min_similarity?: number | null;
            /**
             * Query
             * @description The question, in the plant team's words. Surrounding whitespace is removed; 1 to 2000 characters remain. Never logged.
             * @example ¿Qué herramienta uso si tengo muchos tipos de defecto?
             */
            query: string;
            /**
             * Tenants
             * @description Tenants to search, 1 to 50, no repeats; null searches every tenant. A tenant without documents is not an error, it just adds no results. The production agent will always search one customer's tenant plus the shared `ayo` tenant, never across customers; searching every tenant is for administrators.
             * @example [
             *       "cliente-acme",
             *       "ayo"
             *     ]
             */
            tenants?: string[] | null;
            /**
             * Top K
             * @description How many chunks to return at most, 1 to 50.
             * @default 5
             * @example 5
             */
            top_k: number;
        };
        /**
         * SearchResponse
         * @description The nearest chunks, what was skipped and, on request, how the search ran.
         */
        SearchResponse: {
            /**
             * @description Present (not null) only with `debug=true`.
             * @example {
             *       "chunker_config": "md-header+recursive@v3/size=800/overlap=80/min=100/merge=fwd,back1.5x,keep/breadcrumb=1",
             *       "embedded_query": "¿Qué herramienta uso si tengo muchos tipos de defecto?",
             *       "embedder_config": "voyage-4/document/1024",
             *       "input_type": "query",
             *       "timings_ms": {
             *         "embed": 41.2,
             *         "search": 6.3,
             *         "total": 47.5
             *       }
             *     }
             */
            debug: components["schemas"]["SearchDebug"] | null;
            /**
             * Query
             * @description The query as searched (trimmed).
             * @example ¿Qué herramienta uso si tengo muchos tipos de defecto?
             */
            query: string;
            /**
             * Results
             * @description The nearest chunks, best first; empty when nothing matches the filters or passes `min_similarity`.
             */
            results: components["schemas"]["SearchHitResult"][];
            /** @description Documents left out of the search. */
            skipped: components["schemas"]["SearchSkipped"];
        };
        /**
         * SearchSkipped
         * @description Documents matching the filters that were not searched.
         */
        SearchSkipped: {
            /**
             * Embedder Mismatch
             * @description Documents embedded with another embedding model, or an unknown one, and so skipped (0 with `include_outdated`). Reprocess them to make them searchable again.
             * @example 2
             */
            embedder_mismatch: number;
        };
        /**
         * SearchTimings
         * @description Where the time went, in milliseconds rounded to 0.1.
         */
        SearchTimings: {
            /**
             * Embed
             * @description Embedding the query (the provider call).
             * @example 41.2
             */
            embed: number;
            /**
             * Search
             * @description The database search.
             * @example 6.3
             */
            search: number;
            /**
             * Total
             * @description Both, as measured around them.
             * @example 47.5
             */
            total: number;
        };
        /**
         * ServiceHealth
         * @description Whether the services the API depends on work.
         */
        ServiceHealth: {
            /** @description The database. */
            database: components["schemas"]["DatabaseHealth"];
            /** @description The embedding provider. */
            embeddings: components["schemas"]["EmbeddingHealth"];
            /**
             * Status
             * @description `ok` when the database and the embedding provider are both up.
             * @example ok
             * @enum {string}
             */
            status: "ok" | "degraded";
        };
        /**
         * TenantSummary
         * @description A tenant with stored documents.
         */
        TenantSummary: {
            /**
             * Chunk Count
             * @description Total chunks of those documents (the sum of their `chunk_count`).
             * @example 57
             */
            chunk_count: number;
            /**
             * Document Count
             * @description Number of the tenant's stored documents, whatever their status.
             * @example 4
             */
            document_count: number;
            /**
             * Tenant
             * @description Tenant id, as given on upload.
             * @example acme
             */
            tenant: string;
        };
        /**
         * Term
         * @description One entry of the ficha's vocabulary.
         */
        Term: {
            /**
             * Definition
             * @description Its short definition; empty when the ficha gives none.
             * @example Interrupciones breves de la máquina, de menos de 5 minutos.
             */
            definition: string;
            /**
             * Term
             * @description The term, as the ficha writes it.
             * @example Microparadas
             */
            term: string;
        };
        /**
         * ToolUse
         * @description One tool call the copilot made in the turn: what it tried to record, not the values.
         * @example {
         *       "name": "record_field",
         *       "ok": true
         *     }
         */
        ToolUse: {
            /**
             * Name
             * @description The tool: `record_field`, `log_event`, `add_action`, `update_action` or `propose_transition` (any other name was refused).
             * @example record_field
             */
            name: string;
            /**
             * Ok
             * @description Whether it was accepted. A refused call (invalid values, criteria not met) changed nothing; the copilot was told why.
             * @example true
             */
            ok: boolean;
        };
        /**
         * UploadSettings
         * @description Limits on uploads.
         */
        UploadSettings: {
            /**
             * Max Upload Bytes
             * @description Largest accepted file in bytes (`MAX_UPLOAD_BYTES`); larger ones get `413`.
             * @example 5242880
             */
            max_upload_bytes: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    get_card_template: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The template, as a Markdown file to download. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/markdown; charset=utf-8": string;
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_cases: {
        parameters: {
            query?: {
                /** @description Only this tenant's cases. */
                tenant?: string | null;
                /** @description Only cases in this phase. */
                phase?: ("understand" | "challenge" | "analyse" | "action" | "followup" | "closed") | null;
                /** @description `true`: only closed cases; `false`: only open ones; absent: both. */
                closed?: boolean | null;
                /** @description Case-insensitive substring of what happens (`what`). Never logged (the access log drops query strings). */
                q?: string | null;
                /** @description Page size, 1 to 100. */
                limit?: number;
                /** @description Number of matching cases to skip. */
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description A page of cases. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CasePage"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description A query parameter is not acceptable. `type` is a FastAPI validation code such as `literal_error` (unknown `phase`), `bool_parsing` (`closed`), `greater_than_equal` or `less_than_equal` (`limit`, `offset`), `string_too_long` (`q`) or `string_pattern_mismatch` (`tenant`). */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_case: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description The case id (a UUID), as `case_id` in the listing or the copilot's replies. */
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The case. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No case with that id: `type` is `case_not_found`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `case_id` is not a UUID: `type` is `uuid_parsing`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_case: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description The case id (a UUID), as `case_id` in the listing or the copilot's replies. */
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Deleted, with everything it owned. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No case with that id: `type` is `case_not_found`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `case_id` is not a UUID: `type` is `uuid_parsing`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    generate_case_summary: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description The case id (a UUID), as `case_id` in the listing or the copilot's replies. */
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The summary now stored. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseSummary"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No case with that id: `type` is `case_not_found`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The case has no turns yet (`case_empty`): there is nothing to summarise, and no model call was made. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `case_id` is not a UUID: `type` is `uuid_parsing`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The language model failed after retries, or answered without text (`llm_error`), or its answer hit `SUMMARY_MAX_TOKENS` before the summary was finished (`summary_truncated`; reasoning counts against the cap). Nothing was stored. One fixed message per `type`, never the provider's details. */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No language model is configured (`OPENROUTER_API_KEY` is unset). Nothing was stored. */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_case_turns: {
        parameters: {
            query?: {
                /** @description Page size, 1 to 50. */
                limit?: number;
                /** @description Number of turns to skip, oldest first. */
                offset?: number;
            };
            header?: never;
            path: {
                /** @description The case id (a UUID), as `case_id` in the listing or the copilot's replies. */
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description A page of turns. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseTurnPage"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No case with that id: `type` is `case_not_found`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `case_id` is not a UUID (`uuid_parsing`), or `limit` or `offset` is out of range (`greater_than_equal`, `less_than_equal`). */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_documents: {
        parameters: {
            query?: {
                /** @description Only this tenant's documents. */
                tenant?: string | null;
                /** @description Case-insensitive substring of the title or the source key. */
                q?: string | null;
                /** @description Only documents with this `status` against the current settings. */
                status?: ("indexed" | "outdated") | null;
                /** @description Only documents with (`true`) or without (`false`) a card. */
                has_card?: boolean | null;
                /** @description Sort key; prefix `-` for descending. Ties are broken by an internal id, so the order is stable. */
                sort?: "updated_at" | "-updated_at" | "created_at" | "-created_at" | "title" | "-title" | "chunk_count" | "-chunk_count";
                /** @description Page size, 1 to 100. */
                limit?: number;
                /** @description Number of matching documents to skip. */
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description A page of documents. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentPage"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description A query parameter is not acceptable. `type` is a FastAPI validation code such as `literal_error` (unknown `sort` or `status`), `bool_parsing` (`has_card`), `greater_than_equal` or `less_than_equal` (`limit`, `offset`) or `string_pattern_mismatch` (`tenant`). */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    upload_document: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_upload_document"];
            };
        };
        responses: {
            /** @description Already up to date: same content and settings, nothing was done. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestResponse"];
                };
            };
            /** @description Indexed: the document was chunked, embedded and stored. */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestResponse"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The file is larger than `MAX_UPLOAD_BYTES`. */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The file or a field is not acceptable. `type` is one of `file_extension`, `file_encoding`, `file_empty`, `file_no_content`, `source_key_invalid`, or a FastAPI validation code such as `missing` or `string_pattern_mismatch`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The embedding provider failed after retries. Nothing was stored; retrying later is safe. */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_documents: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DocumentDeleteRequest"];
            };
        };
        responses: {
            /** @description The deleted documents and the ids that were not found. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentDeleteResult"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The body is not acceptable. `type` is a FastAPI validation code such as `too_short` (no ids), `too_long` (more than 100), `string_pattern_mismatch` (an id, `loc` ends with its index), `duplicate_doc_ids`, `missing`, `extra_forbidden` or `json_invalid`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_document: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The document. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id (FastAPI validation): it never matches a document. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_document: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Deleted, with its chunks. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id (FastAPI validation): it never matches a document. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    update_document: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DocumentUpdate"];
            };
        };
        responses: {
            /** @description The document, renamed. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id, or the body is not acceptable. `type` is a FastAPI validation code such as `string_too_short` or `string_too_long` (`title`), `missing`, `extra_forbidden` (a field other than `title`), `json_invalid` or `string_pattern_mismatch` (`doc_id`). */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_document_card: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The card. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentCard"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id` (`document_not_found`), or it has no card (`card_not_found`). */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id (FastAPI validation): it never matches a document. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    put_document_card: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_put_document_card"];
            };
        };
        responses: {
            /** @description Stored: it replaced the document's card (or was the same). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentCard"];
                };
            };
            /** @description Stored: the document had no card. */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentCard"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The file is larger than `MAX_UPLOAD_BYTES`. */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The file is not acceptable, or `doc_id` is malformed. `type` is one of `invalid_card`, `file_extension`, `file_encoding`, `file_empty`, `source_key_invalid`, or a FastAPI validation code such as `missing` or `string_pattern_mismatch`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    delete_document_card: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Removed. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id` (`document_not_found`), or it has no card (`card_not_found`). */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id (FastAPI validation): it never matches a document. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_document_chunks: {
        parameters: {
            query?: {
                /** @description Page size, 1 to 200. */
                limit?: number;
                /** @description Number of chunks to skip. */
                offset?: number;
                /** @description Also return each chunk's vector. Heavy: one float per dimension. */
                include_embedding?: boolean;
            };
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description A page of chunks. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChunkPage"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id, or a query parameter is not acceptable. `type` is a FastAPI validation code such as `string_pattern_mismatch` (`doc_id`), `greater_than_equal` or `less_than_equal` (`limit`, `offset`) or `bool_parsing` (`include_embedding`). */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_document_content: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The stored Markdown. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/markdown; charset=utf-8": string;
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id (FastAPI validation): it never matches a document. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reprocess_document: {
        parameters: {
            query?: {
                /** @description Reprocess even when the document is up to date. */
                force?: boolean;
            };
            header?: never;
            path: {
                /** @description Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`. */
                doc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Reprocessed, or already up to date. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestResponse"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No document has this `doc_id`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description A newer upload replaced the document while it was being reprocessed. Nothing was written; the newer version stays. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `doc_id` is not a document id (`string_pattern_mismatch`) or `force` is not a boolean (`bool_parsing`); FastAPI validation. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The embedding provider failed after retries. Nothing was stored; retrying later is safe. */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_service_health: {
        parameters: {
            query?: {
                /** @description Check the embedding provider again instead of using the result of a check in the last 60 s. */
                refresh?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The status of each service. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ServiceHealth"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `refresh` is not a boolean (`bool_parsing`). */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    search_documents: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SearchRequest"];
            };
        };
        responses: {
            /** @description The nearest chunks, the documents skipped and, with `debug`, how the search ran. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SearchResponse"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The body is not acceptable. `type` is a FastAPI validation code such as `string_too_short` (blank `query`), `string_too_long` (over 2000 characters), `greater_than_equal` / `less_than_equal` (`top_k`, `min_similarity`), `string_pattern_mismatch` (a tenant or doc id; `loc` ends with its index), `too_short` (an empty list: send null instead), `too_long`, `duplicate_tenants`, `duplicate_doc_ids`, `missing`, `extra_forbidden` or `json_invalid`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The embedding provider failed after retries. Nothing was searched; retrying later is safe. */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The current settings and the document counts by status. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IndexingSettings"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_tenants: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The tenants, ordered by tenant. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TenantSummary"][];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    send_copilot_message: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CopilotMessageRequest"];
            };
        };
        responses: {
            /** @description The copilot's reply and the case's phase after the turn. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CopilotMessageResponse"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The case is closed (`case_closed`), or another turn of the session was committed while this one ran (`case_changed`: nothing was stored, send the message again). */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The body is not acceptable. `type` is `tenant_mismatch` (the session belongs to another tenant; nothing was stored), `string_too_long` (`text` over `MAX_USER_MESSAGE_CHARS`, default 4000) or a FastAPI validation code: `string_too_short` (blank `text` or `user_id`), `uuid_parsing` (`session_id`), `string_pattern_mismatch` (`tenant`), `missing`, `extra_forbidden` or `json_invalid`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description The language model failed after retries. Nothing was stored; sending the message again later is safe. One fixed message per `type`, never the provider's details. */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No language model is configured (`OPENROUTER_API_KEY` is unset). Nothing was stored. */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_copilot_session: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description The session id (a UUID) sent with the session's messages. */
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The session's case. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CopilotSession"];
                };
            };
            /** @description `X-API-Key` is missing or wrong. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description No session has this id. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description `session_id` is not a UUID: `type` is `uuid_parsing`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    health: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
}
