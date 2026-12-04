"""Admin endpoints: upload, list and inspect knowledge documents; search them; the indexing
settings.

Authentication is **provisional**: one shared key in `ADMIN_API_KEY`, sent as `X-API-Key`.
It will be replaced by real identity and per-tenant authorization.
"""

import logging
import secrets
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Query,
    Request,
    Response,
    Security,
    UploadFile,
)
from fastapi import Path as PathParam
from fastapi.routing import APIRoute
from fastapi.security import APIKeyHeader
from psycopg_pool import ConnectionPool

from ayo_copilot.config import Settings
from ayo_copilot.db.repository import DEFAULT_SORT
from ayo_copilot.dependencies import (
    get_embedder,
    get_embedding_monitor,
    get_pool,
    get_settings,
)
from ayo_copilot.documents import (
    delete_document,
    delete_documents,
    read_chunk_page,
    read_document,
    read_document_page,
    read_markdown,
    read_status_counts,
    read_tenants,
    rename_document,
)
from ayo_copilot.errors import ApiError
from ayo_copilot.health import EmbeddingMonitor, check_database, classify_database_location
from ayo_copilot.ingestion.embedding import Embedder, EmbeddingError
from ayo_copilot.ingestion.service import (
    DocumentChangedError,
    DocumentNotFoundError,
    ingest_document,
    reprocess_document,
)
from ayo_copilot.ingestion.signatures import DOC_ID_PATTERN
from ayo_copilot.ingestion.storage import TENANT_PATTERN, InvalidInputError
from ayo_copilot.schemas import (
    CHUNKER_CONFIG_EXAMPLE,
    EMBED_SIGNATURE_EXAMPLE,
    MAX_BULK_DELETE,
    MAX_QUERY_CHARS,
    MAX_SEARCH_TOP_K,
    Chunk,
    ChunkPage,
    DatabaseHealth,
    DeletedDocument,
    Document,
    DocumentDeleteRequest,
    DocumentDeleteResult,
    DocumentPage,
    DocumentSort,
    DocumentStatus,
    DocumentUpdate,
    EmbeddingHealth,
    ErrorResponse,
    IndexingSettings,
    IngestResponse,
    SearchRequest,
    SearchResponse,
    ServiceHealth,
    TenantSummary,
)
from ayo_copilot.search import search

logger = logging.getLogger(__name__)

# Room for the boundaries and the small form fields around the file in a multipart body.
MULTIPART_OVERHEAD_BYTES = 64 * 1024

_api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="AdminApiKey",
    description="Provisional shared admin key (`ADMIN_API_KEY`).",
    auto_error=False,
)


def _error(type: str, loc: list[str | int], msg: str, **extra: object) -> dict[str, object]:
    return {"detail": [{"type": type, "loc": loc, "msg": msg, **extra}]}


def _examples(**examples: tuple[str, dict[str, object]]) -> dict[str, object]:
    """OpenAPI `content` with named JSON examples: name -> (summary, value)."""
    return {
        "application/json": {
            "examples": {
                name: {"summary": summary, "value": value}
                for name, (summary, value) in examples.items()
            }
        }
    }


def require_admin_key(
    key: Annotated[str | None, Security(_api_key_header)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    expected = settings.admin_api_key.get_secret_value().encode()
    # Bytes, because compare_digest refuses non-ASCII str.
    if key is None or not secrets.compare_digest(key.encode(), expected):
        raise ApiError(
            401,
            "invalid_api_key",
            "invalid or missing API key",
            ["header", "x-api-key"],
            headers={"WWW-Authenticate": "APIKey"},
        )


def _too_large(max_bytes: int) -> ApiError:
    return ApiError(413, "file_too_large", f"file exceeds {max_bytes} bytes", ["body", "file"])


class UploadLimitRoute(APIRoute):
    """Rejects a too-large `Content-Length` before FastAPI parses the multipart body.

    Without the header (chunked uploads) the endpoint's own read limit still applies.
    Either way Starlette buffers what it receives, so this protects processing, not
    bandwidth: a hard cap belongs in the proxy in front of the app.
    """

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def limited_handler(request: Request) -> Response:
            max_bytes = request.state.settings.max_upload_bytes
            length = request.headers.get("content-length", "")
            if length.isdigit() and int(length) > max_bytes + MULTIPART_OVERHEAD_BYTES:
                raise _too_large(max_bytes)
            return await handler(request)

        return limited_handler


# Shared with the other `/admin` routers (`routers/cases.py`).
UNAUTHORIZED_RESPONSE: dict[str, object] = {
    "model": ErrorResponse,
    "description": "`X-API-Key` is missing or wrong.",
    "content": _examples(
        invalid_api_key=(
            "Missing or wrong key",
            _error("invalid_api_key", ["header", "x-api-key"], "invalid or missing API key"),
        )
    ),
}

router = APIRouter(
    prefix="/admin",
    tags=["documents"],
    dependencies=[Depends(require_admin_key)],
    route_class=UploadLimitRoute,
    responses={401: UNAUTHORIZED_RESPONSE},
)

INDEXED = {
    "doc_id": "upload-1890b5dc5335",
    "status": "indexed",
    "chunk_count": 12,
    "embedding_model": "voyage-4",
    "embed_signature": EMBED_SIGNATURE_EXAMPLE,
}

EMBEDDING_FAILED_RESPONSE: dict[str, object] = {
    "model": ErrorResponse,
    "description": "The embedding provider failed after retries. Nothing was stored;"
    " retrying later is safe.",
    "content": _examples(
        embedding_failed=(
            "Provider failure",
            _error("embedding_failed", [], "embedding provider failed"),
        )
    ),
}

UPLOAD_DESCRIPTION = """Index one Markdown file for a tenant, so the copilot can retrieve it.

The file is split into chunks along its headings (each chunk keeps its heading path),
each chunk is embedded, and the document, its Markdown and its chunks are stored in one
transaction. A document is identified by `tenant` + `source_key` (by default the file
name): uploading it again replaces its previous version.

**Idempotent.** If the content and the chunking and embedding settings are the same as
the stored version, nothing is done and the answer is `200 up_to_date`, without calling
the embedding provider. Send `force=true` to reindex anyway.

| Status | Meaning |
|---|---|
| `201` | Indexed (new document, or a changed one). |
| `200` | Already up to date: nothing was done. |
| `401` | `X-API-Key` missing or wrong. |
| `413` | The file is larger than `MAX_UPLOAD_BYTES` (default 5 MiB). |
| `422` | Not a `.md` file, not UTF-8, empty, nothing to index, or an invalid field. |
| `502` | The embedding provider failed after retries. Nothing was stored. |

Errors use the API's error format (see the API description) and are told apart by
`detail[].type`.
"""


@router.post(
    "/documents",
    status_code=201,
    operation_id="upload_document",
    summary="Upload a Markdown document",
    description=UPLOAD_DESCRIPTION,
    response_model_exclude_none=True,
    responses={
        201: {
            "description": "Indexed: the document was chunked, embedded and stored.",
            "content": _examples(indexed=("Indexed", INDEXED)),
        },
        200: {
            "model": IngestResponse,
            "description": "Already up to date: same content and settings, nothing was done.",
            "content": _examples(
                up_to_date=(
                    "Up to date",
                    {"doc_id": "upload-1890b5dc5335", "status": "up_to_date"},
                )
            ),
        },
        413: {
            "model": ErrorResponse,
            "description": "The file is larger than `MAX_UPLOAD_BYTES`.",
            "content": _examples(
                file_too_large=(
                    "File too large",
                    _error("file_too_large", ["body", "file"], "file exceeds 5242880 bytes"),
                )
            ),
        },
        422: {
            "model": ErrorResponse,
            "description": "The file or a field is not acceptable. `type` is one of"
            " `file_extension`, `file_encoding`, `file_empty`, `file_no_content`,"
            " `source_key_invalid`, or a FastAPI validation code such as `missing` or"
            " `string_pattern_mismatch`.",
            "content": _examples(
                file_extension=(
                    "Not a .md file",
                    _error("file_extension", ["body", "file"], "file must have a .md extension"),
                ),
                file_encoding=(
                    "Not UTF-8",
                    _error("file_encoding", ["body", "file"], "file is not valid UTF-8"),
                ),
                file_no_content=(
                    "Nothing to index",
                    _error("file_no_content", ["body", "file"], "file has no indexable content"),
                ),
                missing=(
                    "Missing field (FastAPI validation)",
                    _error("missing", ["body", "tenant"], "Field required", input=None),
                ),
                string_pattern_mismatch=(
                    "Invalid tenant (FastAPI validation)",
                    _error(
                        "string_pattern_mismatch",
                        ["body", "tenant"],
                        f"String should match pattern '{TENANT_PATTERN}'",
                        input="Acme Corp",
                        ctx={"pattern": TENANT_PATTERN},
                    ),
                ),
            ),
        },
        502: EMBEDDING_FAILED_RESPONSE,
    },
)
def upload_document(
    response: Response,
    file: Annotated[UploadFile, File(description="The Markdown file (`.md`, UTF-8).")],
    tenant: Annotated[
        str,
        Form(
            pattern=TENANT_PATTERN,
            description="Tenant (plant or customer) the document belongs to: lowercase"
            " letters, digits and hyphens, 2 to 63 characters.",
            examples=["acme"],
        ),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    embedder: Annotated[Embedder, Depends(get_embedder)],
    title: Annotated[
        str | None,
        Form(
            description="Title to store. Default: the first `# ` heading, else the file name.",
            examples=["PRO-014 Control de sellado"],
        ),
    ] = None,
    source_key: Annotated[
        str | None,
        Form(
            description="Name that identifies the document within the tenant; an upload with"
            " the same one replaces it. Paths are reduced to their last component. Default:"
            " the file name.",
            examples=["pro-014-control-sellado.md"],
        ),
    ] = None,
    force: Annotated[
        bool,
        Form(description="Reindex even when the stored version is up to date."),
    ] = False,
) -> IngestResponse:
    filename = file.filename or ""
    if not filename.lower().endswith(".md"):
        raise ApiError(422, "file_extension", "file must have a .md extension", ["body", "file"])

    # Sync endpoint (runs in the threadpool), so read the spooled file directly.
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise _too_large(settings.max_upload_bytes)

    try:
        result = ingest_document(
            settings=settings,
            pool=pool,
            embedder=embedder,
            tenant=tenant,
            filename=filename,
            content=content,
            title=title,
            source_key=source_key,
            force=force,
        )
    except InvalidInputError as exc:
        # Without a source_key, the service derives it from the file name.
        field = "file" if exc.field == "source_key" and source_key is None else exc.field
        raise ApiError(422, exc.code, str(exc), ["body", field]) from None
    except EmbeddingError as exc:
        # The cause stays in the log; provider messages carry no document content.
        logger.warning("embedding failed tenant=%s: %s", tenant, exc)
        raise ApiError(502, "embedding_failed", "embedding provider failed") from None

    if result.status == "up_to_date":
        response.status_code = 200
    return IngestResponse.from_result(result)


DOC_ID_PARAM = (
    "Id of the document, as returned by the upload and the listing: `<source type>-<12 hex>`."
)
NOT_FOUND = _error("document_not_found", ["path", "doc_id"], "document not found")
NOT_FOUND_RESPONSE: dict[str, object] = {
    "model": ErrorResponse,
    "description": "No document has this `doc_id`.",
    "content": _examples(document_not_found=("Unknown document", NOT_FOUND)),
}
DOC_ID_422_RESPONSE: dict[str, object] = {
    "model": ErrorResponse,
    "description": "`doc_id` is not a document id (FastAPI validation): it never matches"
    " a document.",
    "content": _examples(
        string_pattern_mismatch=(
            "Malformed id",
            _error(
                "string_pattern_mismatch",
                ["path", "doc_id"],
                f"String should match pattern '{DOC_ID_PATTERN}'",
                input="pro-014.md",
                ctx={"pattern": DOC_ID_PATTERN},
            ),
        )
    ),
}


DOCUMENT_CHANGED_MSG = "document was replaced by a newer upload while being reprocessed"


def _not_found() -> ApiError:
    return ApiError(404, "document_not_found", "document not found", ["path", "doc_id"])


LIST_DESCRIPTION = """List the stored documents, one page at a time, newest change first.

Filter by `tenant`, by `q`, a case-insensitive substring of the title or the source key
(`%` and `_` match themselves), by `status`, and by `has_card` (documents with or without
a card, their ficha). `total` counts every match, so a client
can page with `offset` until it has `total` items; the order is stable across pages, even
on ties.

Each item carries a `status` computed now against the current settings: `outdated` means
the chunking or embedding settings changed since the document was indexed (or were never
recorded). `status=outdated` lists exactly the documents that `GET /admin/settings` counts
as outdated, whatever their `outdated_reason`.

| Status | Meaning |
|---|---|
| `200` | A page, possibly empty. |
| `401` | `X-API-Key` missing or wrong. |
| `422` | A query parameter is out of range or not allowed (FastAPI validation). |
"""


@router.get(
    "/documents",
    operation_id="list_documents",
    summary="List documents",
    description=LIST_DESCRIPTION,
    responses={
        # The 200 sample comes from the field examples (see `schemas.Document`).
        200: {"description": "A page of documents."},
        422: {
            "model": ErrorResponse,
            "description": "A query parameter is not acceptable. `type` is a FastAPI validation"
            " code such as `literal_error` (unknown `sort` or `status`), `bool_parsing`"
            " (`has_card`), `greater_than_equal` or"
            " `less_than_equal` (`limit`, `offset`) or `string_pattern_mismatch` (`tenant`).",
            "content": _examples(
                literal_error=(
                    "Unknown sort key",
                    _error(
                        "literal_error",
                        ["query", "sort"],
                        "Input should be 'updated_at', '-updated_at', 'created_at',"
                        " '-created_at', 'title', '-title', 'chunk_count' or '-chunk_count'",
                        input="size",
                        ctx={
                            "expected": "'updated_at', '-updated_at', 'created_at',"
                            " '-created_at', 'title', '-title', 'chunk_count' or"
                            " '-chunk_count'"
                        },
                    ),
                ),
                literal_error_status=(
                    "Unknown status",
                    _error(
                        "literal_error",
                        ["query", "status"],
                        "Input should be 'indexed' or 'outdated'",
                        input="stale",
                        ctx={"expected": "'indexed' or 'outdated'"},
                    ),
                ),
                less_than_equal=(
                    "Page too large",
                    _error(
                        "less_than_equal",
                        ["query", "limit"],
                        "Input should be less than or equal to 100",
                        input="500",
                        ctx={"le": 100},
                    ),
                ),
            ),
        },
    },
)
def list_documents(
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    tenant: Annotated[
        str | None,
        Query(
            pattern=TENANT_PATTERN,
            description="Only this tenant's documents.",
            examples=["acme"],
        ),
    ] = None,
    q: Annotated[
        str | None,
        Query(
            max_length=200,
            description="Case-insensitive substring of the title or the source key.",
            examples=["sellado"],
        ),
    ] = None,
    status: Annotated[
        DocumentStatus | None,
        Query(
            description="Only documents with this `status` against the current settings.",
            examples=["outdated"],
        ),
    ] = None,
    has_card: Annotated[
        bool | None,
        Query(
            description="Only documents with (`true`) or without (`false`) a card.",
            examples=[False],
        ),
    ] = None,
    sort: Annotated[
        DocumentSort,
        Query(
            description="Sort key; prefix `-` for descending. Ties are broken by an internal"
            " id, so the order is stable.",
            examples=["-updated_at"],
        ),
    ] = DEFAULT_SORT,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Page size, 1 to 100.", examples=[25])
    ] = 25,
    offset: Annotated[
        int, Query(ge=0, description="Number of matching documents to skip.", examples=[0])
    ] = 0,
) -> DocumentPage:
    rows, total = read_document_page(
        pool,
        settings,
        tenant=tenant,
        q=q or None,
        status=status,
        has_card=has_card,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return DocumentPage(
        items=[Document.from_row(row, settings) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


GET_DESCRIPTION = """One document, with the same fields as an item of the listing.

| Status | Meaning |
|---|---|
| `200` | The document. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`. |
| `422` | `doc_id` is malformed (FastAPI validation). |
"""


@router.get(
    "/documents/{doc_id}",
    operation_id="get_document",
    summary="Get a document",
    description=GET_DESCRIPTION,
    responses={
        200: {"description": "The document."},
        404: NOT_FOUND_RESPONSE,
        422: DOC_ID_422_RESPONSE,
    },
)
def get_document(
    doc_id: Annotated[
        str,
        PathParam(
            pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]
        ),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
) -> Document:
    row = read_document(pool, doc_id)
    if row is None:
        raise _not_found()
    return Document.from_row(row, settings)


CONTENT_DESCRIPTION = """The stored Markdown, as `text/markdown; charset=utf-8`.

It is the uploaded file after normalization (no byte order mark, LF line endings), so its
SHA-256 is the document's `content_hash`. Errors are JSON, like everywhere else.

| Status | Meaning |
|---|---|
| `200` | The Markdown. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`. |
| `422` | `doc_id` is malformed (FastAPI validation). |
"""

MARKDOWN_MEDIA_TYPE = "text/markdown; charset=utf-8"
MARKDOWN_EXAMPLE = (
    "# PRO-014 Control de sellado\n\n## Paso 1\n\nComprobar la presión de la junta antes"
    " de cada turno y anotar el valor en el registro.\n"
)


@router.get(
    "/documents/{doc_id}/content",
    operation_id="get_document_content",
    summary="Get a document's Markdown",
    description=CONTENT_DESCRIPTION,
    # Plain `Response`: no JSON 200 is documented, and the errors stay `application/json`.
    response_class=Response,
    responses={
        200: {
            "description": "The stored Markdown.",
            "content": {
                MARKDOWN_MEDIA_TYPE: {
                    "schema": {"type": "string"},
                    "examples": {"markdown": {"summary": "A procedure", "value": MARKDOWN_EXAMPLE}},
                }
            },
        },
        404: NOT_FOUND_RESPONSE,
        422: DOC_ID_422_RESPONSE,
    },
)
def get_document_content(
    doc_id: Annotated[
        str,
        PathParam(
            pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]
        ),
    ],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
) -> Response:
    markdown = read_markdown(pool, doc_id)
    if markdown is None:
        raise _not_found()
    return Response(markdown, media_type=MARKDOWN_MEDIA_TYPE)


CHUNKS_DESCRIPTION = """The document's chunks in order, one page at a time: how the chunker
split it, and what the embeddings were computed from.

`total` is the document's `chunk_count`. Vectors are left out (`embedding` is null) unless
`include_embedding=true`: each one is a float per dimension (1024 with the default model),
so a full page with vectors is several megabytes of JSON.

| Status | Meaning |
|---|---|
| `200` | A page of chunks, possibly empty. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`. |
| `422` | `doc_id` is malformed or a query parameter is out of range (FastAPI validation). |
"""


@router.get(
    "/documents/{doc_id}/chunks",
    operation_id="list_document_chunks",
    summary="List a document's chunks",
    description=CHUNKS_DESCRIPTION,
    responses={
        200: {"description": "A page of chunks."},
        404: NOT_FOUND_RESPONSE,
        422: {
            "model": ErrorResponse,
            "description": "`doc_id` is not a document id, or a query parameter is not"
            " acceptable. `type` is a FastAPI validation code such as"
            " `string_pattern_mismatch` (`doc_id`), `greater_than_equal` or"
            " `less_than_equal` (`limit`, `offset`) or `bool_parsing` (`include_embedding`).",
            "content": _examples(
                string_pattern_mismatch=(
                    "Malformed id",
                    _error(
                        "string_pattern_mismatch",
                        ["path", "doc_id"],
                        f"String should match pattern '{DOC_ID_PATTERN}'",
                        input="pro-014.md",
                        ctx={"pattern": DOC_ID_PATTERN},
                    ),
                ),
                less_than_equal=(
                    "Page too large",
                    _error(
                        "less_than_equal",
                        ["query", "limit"],
                        "Input should be less than or equal to 200",
                        input="500",
                        ctx={"le": 200},
                    ),
                ),
            ),
        },
    },
)
def list_document_chunks(
    doc_id: Annotated[
        str,
        PathParam(
            pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]
        ),
    ],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    limit: Annotated[
        int, Query(ge=1, le=200, description="Page size, 1 to 200.", examples=[50])
    ] = 50,
    offset: Annotated[int, Query(ge=0, description="Number of chunks to skip.", examples=[0])] = 0,
    include_embedding: Annotated[
        bool,
        Query(
            description="Also return each chunk's vector. Heavy: one float per dimension.",
            examples=[False],
        ),
    ] = False,
) -> ChunkPage:
    found = read_chunk_page(
        pool, doc_id, limit=limit, offset=offset, include_embedding=include_embedding
    )
    if found is None:
        raise _not_found()
    chunks, total = found
    return ChunkPage(
        items=[Chunk.from_row(chunk) for chunk in chunks], total=total, limit=limit, offset=offset
    )


UPDATE_DESCRIPTION = """Rename a document. Only `title` and `updated_at` change: the content,
chunks, signatures and embeddings stay as they are, and the embedding provider is not
called. Renaming to the current title changes nothing, not even `updated_at`.

A later upload of the same `tenant` and `source_key` sets the title again (the `title`
field, else the first `# ` heading, else the file name), so send `title` with it to keep a
rename.

| Status | Meaning |
|---|---|
| `200` | The document, renamed. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`. |
| `422` | `doc_id` is malformed, or the body is not a valid update (FastAPI validation). |
"""


@router.patch(
    "/documents/{doc_id}",
    operation_id="update_document",
    summary="Rename a document",
    description=UPDATE_DESCRIPTION,
    responses={
        200: {"description": "The document, renamed."},
        404: NOT_FOUND_RESPONSE,
        422: {
            "model": ErrorResponse,
            "description": "`doc_id` is not a document id, or the body is not acceptable."
            " `type` is a FastAPI validation code such as `string_too_short` or"
            " `string_too_long` (`title`), `missing`, `extra_forbidden` (a field other than"
            " `title`), `json_invalid` or `string_pattern_mismatch` (`doc_id`).",
            "content": _examples(
                string_too_short=(
                    "Empty title",
                    _error(
                        "string_too_short",
                        ["body", "title"],
                        "String should have at least 1 character",
                        input="   ",
                        ctx={"min_length": 1},
                    ),
                ),
                extra_forbidden=(
                    "Field that can't be changed",
                    _error(
                        "extra_forbidden",
                        ["body", "tenant"],
                        "Extra inputs are not permitted",
                        input="beta",
                    ),
                ),
            ),
        },
    },
)
def update_document(
    doc_id: Annotated[
        str,
        PathParam(
            pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]
        ),
    ],
    update: DocumentUpdate,
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
) -> Document:
    row = rename_document(pool, doc_id, update.title)
    if row is None:
        raise _not_found()
    # No title in the log: it is customer data.
    logger.info("document renamed doc_id=%s tenant=%s", doc_id, row.tenant)
    return Document.from_row(row, settings)


REPROCESS_DESCRIPTION = """Re-chunk and re-embed a document from its stored Markdown, with the
current chunking and embedding settings: the way to bring an `outdated` document back to
`indexed` without uploading it again. The title, the Markdown and `updated_at` are kept;
`chunked_at` and `embedded_at` record the reprocess.

A document that is already up to date is not reprocessed (`up_to_date`, no call to the
embedding provider) unless `force=true`. One indexed before its settings were recorded
(`outdated_reason: unknown`) but processed exactly as the current settings would, gets
them recorded and becomes `indexed`, also without a provider call.

The provider is called before anything is written. If a newer upload replaces the
document meanwhile, the reprocess writes nothing and answers `409`; if the document is
deleted meanwhile, `404`.

| Status | Meaning |
|---|---|
| `200` | Reprocessed (`indexed`) or nothing to do (`up_to_date`). |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`. |
| `409` | A newer upload replaced the document meanwhile; nothing was written. |
| `422` | `doc_id` is malformed or `force` is not a boolean (FastAPI validation). |
| `502` | The embedding provider failed; nothing was written. |
"""


@router.post(
    "/documents/{doc_id}/reprocess",
    operation_id="reprocess_document",
    summary="Reprocess a document",
    description=REPROCESS_DESCRIPTION,
    # Same shape as the upload: the optional fields are left out when `up_to_date`.
    response_model_exclude_none=True,
    responses={
        200: {
            "description": "Reprocessed, or already up to date.",
            "content": _examples(
                indexed=("Reprocessed", INDEXED),
                up_to_date=(
                    "Already up to date",
                    {"doc_id": "upload-1890b5dc5335", "status": "up_to_date"},
                ),
            ),
        },
        404: NOT_FOUND_RESPONSE,
        409: {
            "model": ErrorResponse,
            "description": "A newer upload replaced the document while it was being"
            " reprocessed. Nothing was written; the newer version stays.",
            "content": _examples(
                document_changed=(
                    "Replaced meanwhile",
                    _error("document_changed", [], DOCUMENT_CHANGED_MSG),
                )
            ),
        },
        422: {
            "model": ErrorResponse,
            "description": "`doc_id` is not a document id (`string_pattern_mismatch`) or"
            " `force` is not a boolean (`bool_parsing`); FastAPI validation.",
            "content": _examples(
                string_pattern_mismatch=(
                    "Malformed id",
                    _error(
                        "string_pattern_mismatch",
                        ["path", "doc_id"],
                        f"String should match pattern '{DOC_ID_PATTERN}'",
                        input="pro-014.md",
                        ctx={"pattern": DOC_ID_PATTERN},
                    ),
                ),
            ),
        },
        502: EMBEDDING_FAILED_RESPONSE,
    },
)
def reprocess(
    doc_id: Annotated[
        str,
        PathParam(
            pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]
        ),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    embedder: Annotated[Embedder, Depends(get_embedder)],
    force: Annotated[
        bool,
        Query(description="Reprocess even when the document is up to date.", examples=[False]),
    ] = False,
) -> IngestResponse:
    try:
        result = reprocess_document(
            settings=settings, pool=pool, embedder=embedder, doc_id=doc_id, force=force
        )
    except DocumentNotFoundError:
        raise _not_found() from None
    except DocumentChangedError:
        raise ApiError(409, "document_changed", DOCUMENT_CHANGED_MSG) from None
    except EmbeddingError as exc:
        # The cause stays in the log; provider messages carry no document content.
        logger.warning("embedding failed doc_id=%s: %s", doc_id, exc)
        raise ApiError(502, "embedding_failed", "embedding provider failed") from None
    return IngestResponse.from_result(result)


DELETE_DESCRIPTION = """Delete a document and its chunks, permanently: there is no undo and
no trash. The answer has no body.

Uploading a file with the same `tenant` and file name afterwards creates a new document,
with the same `doc_id` but new timestamps. An upload of it still in progress when the delete
commits creates it again; a reprocess in progress answers `404`.

| Status | Meaning |
|---|---|
| `204` | Deleted. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id` (or it was already deleted). |
| `422` | `doc_id` is malformed (FastAPI validation). |
"""


@router.delete(
    "/documents/{doc_id}",
    operation_id="delete_document",
    summary="Delete a document",
    description=DELETE_DESCRIPTION,
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Deleted, with its chunks."},
        404: NOT_FOUND_RESPONSE,
        422: DOC_ID_422_RESPONSE,
    },
)
def delete(
    doc_id: Annotated[
        str,
        PathParam(
            pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]
        ),
    ],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
) -> Response:
    deleted = delete_document(pool, doc_id)
    if deleted is None:
        raise _not_found()
    tenant, chunk_count = deleted
    # The only trace of the deletion (no audit table yet); no title or content.
    logger.info("document deleted doc_id=%s tenant=%s chunks=%d", doc_id, tenant, chunk_count)
    return Response(status_code=204)


BULK_DELETE_DESCRIPTION = f"""Delete up to {MAX_BULK_DELETE} documents and their chunks at
once, permanently, in one transaction: all of them or, on a failure, none. A `POST`, since
a body on `DELETE` may be dropped by proxies.

An id with no document (never stored, or already deleted) is listed in `not_found`; that
is not an error, so repeating a request is safe. Uploads and reprocesses in progress behave
as with the single delete.

| Status | Meaning |
|---|---|
| `200` | Done: what was deleted and what was not found, in the request's order. |
| `401` | `X-API-Key` missing or wrong. |
| `422` | Not 1 to {MAX_BULK_DELETE} distinct, well-formed ids (FastAPI validation). |
"""


@router.post(
    "/documents/delete",
    operation_id="delete_documents",
    summary="Delete several documents",
    description=BULK_DELETE_DESCRIPTION,
    responses={
        200: {
            "description": "The deleted documents and the ids that were not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "mixed": {
                            "summary": "One deleted, one already gone",
                            "value": {
                                "deleted": [
                                    {
                                        "doc_id": "upload-1890b5dc5335",
                                        "tenant": "acme",
                                        "chunk_count": 12,
                                    }
                                ],
                                "not_found": ["upload-4be0c2a91d7f"],
                            },
                        },
                    }
                }
            },
        },
        422: {
            "model": ErrorResponse,
            "description": "The body is not acceptable. `type` is a FastAPI validation code"
            " such as `too_short` (no ids), `too_long` (more than"
            f" {MAX_BULK_DELETE}), `string_pattern_mismatch` (an id, `loc` ends with its"
            " index), `duplicate_doc_ids`, `missing`, `extra_forbidden` or `json_invalid`.",
            "content": _examples(
                string_pattern_mismatch=(
                    "Malformed id",
                    _error(
                        "string_pattern_mismatch",
                        ["body", "doc_ids", 1],
                        f"String should match pattern '{DOC_ID_PATTERN}'",
                        input="pro-014.md",
                        ctx={"pattern": DOC_ID_PATTERN},
                    ),
                ),
                duplicate_doc_ids=(
                    "Repeated id",
                    _error(
                        "duplicate_doc_ids",
                        ["body", "doc_ids"],
                        "doc_ids must not repeat an id",
                        input=["upload-1890b5dc5335", "upload-1890b5dc5335"],
                    ),
                ),
                too_short=(
                    "No ids",
                    _error(
                        "too_short",
                        ["body", "doc_ids"],
                        "List should have at least 1 item after validation, not 0",
                        input=[],
                        ctx={"field_type": "List", "min_length": 1, "actual_length": 0},
                    ),
                ),
            ),
        },
    },
)
def bulk_delete(
    request: DocumentDeleteRequest,
    pool: Annotated[ConnectionPool, Depends(get_pool)],
) -> DocumentDeleteResult:
    rows = delete_documents(pool, request.doc_ids)
    for row in rows:
        # Same line as the single delete; no title or content.
        logger.info(
            "document deleted doc_id=%s tenant=%s chunks=%d",
            row.doc_id,
            row.tenant,
            row.chunk_count,
        )
    deleted = {row.doc_id for row in rows}
    return DocumentDeleteResult(
        deleted=[DeletedDocument.from_row(row) for row in rows],
        not_found=[doc_id for doc_id in request.doc_ids if doc_id not in deleted],
    )


SEARCH_DESCRIPTION = """Find the chunks nearest to a question: what the copilot would
retrieve for it. For trying questions against the knowledge base and evaluating
retrieval; the answer has everything a result list needs, without further calls.

The query is embedded as a search query, then compared by cosine similarity with every
chunk that passes the filters (exact search, no approximate index; see ADR 0002).
Results are ordered by similarity, highest first, ties by chunk id, so the same request
on the same data gives the same answer.

**Embedding models.** Vectors from different embedding models are not comparable.
Documents embedded with another model than the current one (or an unknown one) are
skipped and counted in `skipped.embedder_mismatch`; reprocess them to search them again.
With `include_outdated=true` they are searched and flagged with `embedder_outdated`. A
change of the chunking settings alone never skips a document.

**Tenants.** The production agent will always search one customer's tenant plus the
shared `ayo` tenant, never across customers. `tenants=null` searches every tenant, for
administrators only.

The results hold customer content, and queries can be sensitive too: neither is logged.

| Status | Meaning |
|---|---|
| `200` | The results, possibly none (empty knowledge base, filters matching nothing). |
| `401` | `X-API-Key` missing or wrong. |
| `422` | An invalid field: see the codes below. |
| `502` | The embedding provider failed after retries. Nothing was searched. |
"""

SEARCH_EXAMPLE_QUERY = "¿Qué herramienta uso si tengo muchos tipos de defecto?"


@router.post(
    "/search",
    operation_id="search_documents",
    summary="Search the knowledge base",
    description=SEARCH_DESCRIPTION,
    tags=["search"],
    responses={
        200: {
            # Field examples only: `heading`, `document_title` and `debug` are nullable.
            "description": "The nearest chunks, the documents skipped and, with `debug`,"
            " how the search ran.",
        },
        422: {
            "model": ErrorResponse,
            "description": "The body is not acceptable. `type` is a FastAPI validation code"
            " such as `string_too_short` (blank `query`), `string_too_long` (over"
            f" {MAX_QUERY_CHARS} characters), `greater_than_equal` / `less_than_equal`"
            " (`top_k`, `min_similarity`), `string_pattern_mismatch` (a tenant or doc id;"
            " `loc` ends with its index), `too_short` (an empty list: send null instead),"
            " `too_long`, `duplicate_tenants`, `duplicate_doc_ids`, `missing`,"
            " `extra_forbidden` or `json_invalid`.",
            "content": _examples(
                string_too_short=(
                    "Blank query",
                    _error(
                        "string_too_short",
                        ["body", "query"],
                        "String should have at least 1 character",
                        input="  ",
                        ctx={"min_length": 1},
                    ),
                ),
                less_than_equal=(
                    "top_k too large",
                    _error(
                        "less_than_equal",
                        ["body", "top_k"],
                        f"Input should be less than or equal to {MAX_SEARCH_TOP_K}",
                        input=100,
                        ctx={"le": MAX_SEARCH_TOP_K},
                    ),
                ),
                string_pattern_mismatch=(
                    "Malformed tenant",
                    _error(
                        "string_pattern_mismatch",
                        ["body", "tenants", 0],
                        f"String should match pattern '{TENANT_PATTERN}'",
                        input="Cliente ACME",
                        ctx={"pattern": TENANT_PATTERN},
                    ),
                ),
                too_short=(
                    "Empty tenant list",
                    _error(
                        "too_short",
                        ["body", "tenants"],
                        "List should have at least 1 item after validation, not 0",
                        input=[],
                        ctx={"field_type": "List", "min_length": 1, "actual_length": 0},
                    ),
                ),
            ),
        },
        502: {
            **EMBEDDING_FAILED_RESPONSE,
            "description": "The embedding provider failed after retries. Nothing was"
            " searched; retrying later is safe.",
        },
    },
)
def search_documents(
    request: Annotated[
        SearchRequest,
        Body(
            openapi_examples={
                "customer": {
                    "summary": "One customer plus the shared tenant",
                    "value": {
                        "query": SEARCH_EXAMPLE_QUERY,
                        "tenants": ["cliente-acme", "ayo"],
                        "top_k": 5,
                    },
                },
                "one_document": {
                    "summary": "One document, with debug details",
                    "value": {
                        "query": SEARCH_EXAMPLE_QUERY,
                        "doc_ids": ["upload-3f9a1c2b7d4e"],
                        "top_k": 10,
                        "debug": True,
                    },
                },
                "everything": {
                    "summary": "Every tenant, outdated documents included",
                    "value": {
                        "query": SEARCH_EXAMPLE_QUERY,
                        "top_k": 20,
                        "min_similarity": 0.3,
                        "include_outdated": True,
                    },
                },
            }
        ),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    embedder: Annotated[Embedder, Depends(get_embedder)],
) -> SearchResponse:
    try:
        outcome = search(
            pool,
            embedder,
            settings,
            query=request.query,
            top_k=request.top_k,
            tenants=request.tenants,
            doc_ids=request.doc_ids,
            min_similarity=request.min_similarity,
            include_outdated=request.include_outdated,
        )
    except EmbeddingError as exc:
        # Provider messages carry neither the query nor the key.
        logger.warning("embedding failed for a search: %s", exc)
        raise ApiError(502, "embedding_failed", "embedding provider failed") from None
    return SearchResponse.from_outcome(outcome, debug=request.debug)


TENANTS_DESCRIPTION = """Every tenant that has stored documents, in alphabetical order, with
how many documents and chunks it has: the values for a tenant filter. A tenant whose last
document is deleted is no longer listed. Not paginated.

| Status | Meaning |
|---|---|
| `200` | The tenants, possibly none. |
| `401` | `X-API-Key` missing or wrong. |
"""


@router.get(
    "/tenants",
    operation_id="list_tenants",
    summary="List tenants",
    description=TENANTS_DESCRIPTION,
    responses={
        200: {
            "description": "The tenants, ordered by tenant.",
            "content": {
                "application/json": {
                    "examples": {
                        "tenants": {
                            "summary": "Two tenants",
                            "value": [
                                {"tenant": "acme", "document_count": 4, "chunk_count": 57},
                                {"tenant": "beta", "document_count": 1, "chunk_count": 9},
                            ],
                        },
                        "none": {"summary": "No documents yet", "value": []},
                    }
                }
            },
        },
    },
)
def list_tenants(pool: Annotated[ConnectionPool, Depends(get_pool)]) -> list[TenantSummary]:
    return [TenantSummary.from_row(row) for row in read_tenants(pool)]


SETTINGS_DESCRIPTION = """The chunking, embedding and upload settings that new uploads and
reprocesses use, how many stored documents, across all tenants, are `indexed` with them or
`outdated` (by reason, as each document's `outdated_reason`), and the copilot's models and
prompt versions (`copilot`: the model a new case summary uses, and whether a provider key is
set). Read-only: the settings come from the environment and change with a restart. No keys,
URLs or database settings are included.

The `chunker_config` and `embedder_config` strings are the ones each document is compared
with, so a client can show which part of a document's configs differs.

| Status | Meaning |
|---|---|
| `200` | The settings and the counts. |
| `401` | `X-API-Key` missing or wrong. |
"""


@router.get(
    "/settings",
    operation_id="get_settings",
    summary="Get the indexing and copilot settings",
    description=SETTINGS_DESCRIPTION,
    tags=["settings"],
    responses={
        200: {
            "description": "The current settings and the document counts by status.",
            "content": {
                "application/json": {
                    "examples": {
                        "settings": {
                            "summary": "Some documents outdated",
                            "value": {
                                "chunking": {
                                    "chunker_version": "md-header+recursive@v3",
                                    "chunk_size": 800,
                                    "chunk_overlap": 80,
                                    "min_chunk_size": 100,
                                    "chunker_config": CHUNKER_CONFIG_EXAMPLE,
                                },
                                "embedding": {
                                    "provider": "voyage",
                                    "model": "voyage-4",
                                    "dimensions": 1024,
                                    "batch_size": 128,
                                    "embedder_config": "voyage-4/document/1024",
                                },
                                "uploads": {"max_upload_bytes": 5242880},
                                "copilot": {
                                    "configured": True,
                                    "model": "mistralai/mistral-small-3.2-24b-instruct",
                                    "summary_model": "mistralai/mistral-small-3.2-24b-instruct",
                                    "summary_model_source": "llm_model",
                                    "prompts_version": "draft-1",
                                    "summary_prompts_version": "summary-draft-1",
                                    "summary_max_tokens": 800,
                                },
                                "documents": {
                                    "total": 12,
                                    "indexed": 9,
                                    "outdated": {
                                        "unknown": 0,
                                        "chunker_changed": 2,
                                        "embedder_changed": 1,
                                    },
                                },
                            },
                        },
                    }
                }
            },
        },
    },
)
def read_settings(
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IndexingSettings:
    return IndexingSettings.build(settings, read_status_counts(pool, settings))


SERVICE_HEALTH_DESCRIPTION = """Whether the database and the embedding provider work, for a
status display. Always `200` when the report could be made: a service that is down is
reported in the body (`status: degraded`), not as an error. The public `/health` only
says the process is up and never fails because of these services.

- **Database:** one query through the connection pool, on every request, within 2 s. It
  reports the PostgreSQL and pgvector versions, and where the database runs as a category
  (`local`, `neon` or `remote`).
- **Embeddings:** one request embedding a single short word, within 5 s and without
  retries. The result, a failure included, is kept for 60 s, so loading a page doesn't
  call the provider each time; `refresh=true` checks again. Nothing is checked in the
  background. Also reported: when the last real embedding call (by an upload or a
  reprocess) succeeded and failed since the service started.

No keys, URLs or hosts are included.

| Status | Meaning |
|---|---|
| `200` | The report, with each service `up` or `down`. |
| `401` | `X-API-Key` missing or wrong. |
| `422` | `refresh` is not a boolean (FastAPI validation). |
"""


@router.get(
    "/health",
    operation_id="get_service_health",
    summary="Check the database and the embedding provider",
    description=SERVICE_HEALTH_DESCRIPTION,
    tags=["health"],
    responses={
        # Examples per field only: the body has nullable fields (see schemas.py).
        200: {"description": "The status of each service."},
        422: {
            "model": ErrorResponse,
            "description": "`refresh` is not a boolean (`bool_parsing`).",
            "content": _examples(
                bool_parsing=(
                    "Not a boolean",
                    _error(
                        "bool_parsing",
                        ["query", "refresh"],
                        "Input should be a valid boolean, unable to interpret input",
                        input="maybe",
                    ),
                )
            ),
        },
    },
)
def get_service_health(
    pool: Annotated[ConnectionPool, Depends(get_pool)],
    settings: Annotated[Settings, Depends(get_settings)],
    monitor: Annotated[EmbeddingMonitor, Depends(get_embedding_monitor)],
    refresh: Annotated[
        bool,
        Query(
            description="Check the embedding provider again instead of using the result"
            " of a check in the last 60 s."
        ),
    ] = False,
) -> ServiceHealth:
    database = check_database(pool)
    probe, cached = monitor.check(refresh=refresh)
    tracker = monitor.tracker
    return ServiceHealth(
        status="ok" if database.up and probe.up else "degraded",
        database=DatabaseHealth(
            status="up" if database.up else "down",
            latency_ms=database.latency_ms,
            error=database.error,
            location=classify_database_location(settings.database_url.get_secret_value()),
            postgres_version=database.postgres_version,
            pgvector_version=database.pgvector_version,
        ),
        embeddings=EmbeddingHealth(
            status="up" if probe.up else "down",
            provider=settings.embedding_provider,
            checked_at=probe.checked_at,
            latency_ms=probe.latency_ms,
            error=probe.error,
            cached=cached,
            last_success_at=tracker.last_success_at,
            last_error_at=tracker.last_error_at,
            last_error=tracker.last_error,
        ),
    )
