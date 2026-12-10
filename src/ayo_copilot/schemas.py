"""Request and response bodies of the API. Every field is described for the OpenAPI docs."""

from datetime import UTC, datetime
from datetime import date as date_type
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from ayo_copilot.cards.model import CardFields
from ayo_copilot.cases import CaseDetail as CaseDetailData
from ayo_copilot.cases import CaseTurns
from ayo_copilot.config import MAX_SEARCH_TOP_K, Settings
from ayo_copilot.conversation.case import FIELDS, Event, Phase
from ayo_copilot.conversation.store import SessionAction, SessionView
from ayo_copilot.db.cards import StoredCard
from ayo_copilot.db.conversations import (
    CaseRow,
    CaseUsage,
    StoredSummary,
    StoredTrace,
    SummaryRecord,
    TraceRecord,
)
from ayo_copilot.db.repository import ChunkRow, DeletedRow, DocumentRow, StatusCounts, TenantRow
from ayo_copilot.ingestion import signatures
from ayo_copilot.ingestion.service import IngestResult, current_configs, document_status
from ayo_copilot.ingestion.signatures import DOC_ID_PATTERN
from ayo_copilot.ingestion.storage import TENANT_PATTERN
from ayo_copilot.search import SearchOutcome, SearchResult

# The sort keys of `db.repository.SORT_KEYS`, each also with `-` for descending.
DocumentSort = Literal[
    "updated_at",
    "-updated_at",
    "created_at",
    "-created_at",
    "title",
    "-title",
    "chunk_count",
    "-chunk_count",
]

# The `status` filter of the documents list: `db.repository.DOCUMENT_STATUSES`.
DocumentStatus = Literal["indexed", "outdated"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(
        description="Always `ok` when the process is serving.", examples=["ok"]
    )


EMBED_SIGNATURE_EXAMPLE = "17047d562b7e9a3c0f5d8b1e4a7c2f6d9b0e3a8c5f1d4b7e2a9c6f0d3b8e5a1c"


class IngestResponse(BaseModel):
    """The outcome of an upload or a reprocess. Sent without the optional fields when
    `up_to_date`."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "doc_id": "upload-1890b5dc5335",
                    "status": "indexed",
                    "chunk_count": 12,
                    "embedding_model": "voyage-4",
                    "embed_signature": EMBED_SIGNATURE_EXAMPLE,
                }
            ]
        }
    )

    doc_id: str = Field(
        description="Stable id of the document, derived from the tenant and the source key.",
        examples=["upload-1890b5dc5335"],
    )
    status: Literal["indexed", "up_to_date"] = Field(
        description="`indexed`: chunked, embedded and stored (HTTP 201 on upload, 200 on"
        " reprocess). `up_to_date`: the stored version has the same content and settings,"
        " nothing was done (HTTP 200).",
        examples=["indexed"],
    )
    chunk_count: int | None = Field(
        default=None,
        ge=1,
        description="Number of chunks stored. Only when `indexed`.",
        examples=[12],
    )
    embedding_model: str | None = Field(
        default=None,
        description="Embedding model used for the chunks. Only when `indexed`.",
        examples=["voyage-4"],
    )
    embed_signature: str | None = Field(
        default=None,
        description="Signature that decides whether a later upload is `up_to_date`: the"
        " document's `embed_signature`. Only when `indexed`.",
        examples=[EMBED_SIGNATURE_EXAMPLE],
    )

    @classmethod
    def from_result(cls, result: IngestResult) -> "IngestResponse":
        return cls(
            doc_id=result.doc_id,
            status=result.status,
            chunk_count=result.chunk_count,
            embedding_model=result.embedding_model,
            embed_signature=result.embed_signature,
        )


class ErrorItem(BaseModel):
    """One error. The items of FastAPI's `HTTPValidationError` have this shape too."""

    type: str = Field(
        description="Stable, machine-readable error code: branch on this, not on `msg`.",
        examples=["file_empty"],
    )
    loc: list[str | int] = Field(
        description='Where the error is: `["body", "<field>"]`, `["header", "x-api-key"]`,'
        " or `[]` when no single input is at fault.",
        examples=[["body", "file"]],
    )
    msg: str = Field(description="Human-readable explanation.", examples=["file is empty"])
    # Only FastAPI's request validation errors carry these; ours never echo input back.
    input: Any = Field(
        default=None,
        description="The rejected value. Request validation errors only.",
    )
    ctx: dict[str, Any] | None = Field(
        default=None,
        description="Extra details, such as the expected pattern. Request validation errors only.",
    )


class ErrorResponse(BaseModel):
    """The body of every error response."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "detail": [
                        {"type": "file_empty", "loc": ["body", "file"], "msg": "file is empty"}
                    ]
                }
            ]
        }
    )

    detail: list[ErrorItem] = Field(description="One or more errors.")


def _utc(value: datetime | None) -> datetime | None:
    """Timestamps come back in the session's time zone; the API always speaks UTC (`Z`)."""
    return value.astimezone(UTC) if value is not None else None


# Models with nullable fields carry examples per field only: FastAPI drops null values
# from object-level examples (`exclude_none` in `get_openapi`), so a whole-object example
# would lose them. Swagger builds the sample from the field examples, nulls included.


class DocumentCard(BaseModel):
    """A document's card: its ficha read into fields. The ficha's Markdown is stored too,
    so the card can be read again when the parser changes."""

    doc_id: str = Field(
        description="The document the card describes.", examples=["upload-1890b5dc5335"]
    )
    source_key: str = Field(
        description="File name of the ficha the card was read from.",
        examples=["Ficha de documento_03 OEE.md"],
    )
    parser_version: str = Field(
        description="Version of the parser that read the fields from the ficha.", examples=["1"]
    )
    content_sha256: str = Field(
        description="SHA-256 (hex) of the stored ficha (UTF-8, after normalization).",
        examples=["9f2c1a7e5b0d4c3a8e6f1b2d7c9a0e4f3b5d8c1a2e7f6b9d0c4a3e8f5b1d2c7a"],
    )
    fields: CardFields = Field(description="What the ficha says, by field.")
    markdown: str = Field(
        description="The stored ficha (Markdown, after normalization): download it, edit it and"
        " store it again to replace the card.",
        examples=["## Ficha de documento para la base de conocimiento del copiloto\n\n..."],
    )
    created_at: datetime = Field(
        description="When the document first got a card (UTC).",
        examples=["2026-12-04T09:30:00Z"],
    )
    updated_at: datetime = Field(
        description="Last change of the card (UTC); storing the same ficha again does not move it.",
        examples=["2026-12-04T09:30:00Z"],
    )

    @classmethod
    def from_stored(cls, card: StoredCard) -> "DocumentCard":
        return cls(
            doc_id=card.doc_id,
            source_key=card.source_key,
            parser_version=card.parser_version,
            content_sha256=card.content_sha256,
            fields=CardFields.model_validate(card.fields),
            markdown=card.markdown,
            created_at=card.created_at,
            updated_at=card.updated_at,
        )


class Document(BaseModel):
    """A stored document, the same in the listing and on its own. `status` compares it with
    the current settings."""

    doc_id: str = Field(
        description="Stable id of the document, derived from the tenant and the source key.",
        examples=["upload-1890b5dc5335"],
    )
    tenant: str = Field(description="Tenant the document belongs to.", examples=["acme"])
    title: str | None = Field(
        description="Display title: given at upload, else the first `# ` heading, else the"
        " file name.",
        examples=["PRO-014 Control de sellado"],
    )
    source_key: str = Field(
        description="Name that identifies the document within the tenant. Uploading with the"
        " same `tenant` and `source_key` replaces it.",
        examples=["pro-014-control-sellado.md"],
    )
    status: DocumentStatus = Field(
        description="`indexed`: processed with the current chunking and embedding settings."
        " `outdated`: the current settings would index it differently; reprocess or"
        " upload it again.",
        examples=["indexed"],
    )
    outdated_reason: Literal["chunker_changed", "embedder_changed", "unknown"] | None = Field(
        description="Why it is `outdated` (null when `indexed`): the chunking settings changed,"
        " the embedding model changed, or `unknown` (indexed before the settings were"
        " recorded). The chunker wins when both changed.",
        examples=[None],
    )
    chunk_count: int = Field(description="Number of stored chunks.", examples=[12])
    size_bytes: int | None = Field(
        description="Size of the stored Markdown in bytes (UTF-8, after normalization).",
        examples=[8421],
    )
    content_hash: str = Field(
        description="SHA-256 (hex) of the stored Markdown; equal hashes mean equal content.",
        examples=["9f2c1a7e5b0d4c3a8e6f1b2d7c9a0e4f3b5d8c1a2e7f6b9d0c4a3e8f5b1d2c7a"],
    )
    chunk_signature: str = Field(
        description="Hash of the content and `chunker_config`.",
        examples=["4e1b9c0d7a2f5e8b3c6d9a0f1e4b7c2d5a8f3e6b9c0d1a4f7e2b5c8d3a6f9e0b"],
    )
    embed_signature: str = Field(
        description="Hash of `chunk_signature` and `embedder_config`. An upload whose signature"
        " equals it is `up_to_date`.",
        examples=[EMBED_SIGNATURE_EXAMPLE],
    )
    chunker_config: str | None = Field(
        description="Chunking settings the document was processed with (null if indexed"
        " before they were recorded).",
        examples=[
            "md-header+recursive@v3/size=800/overlap=80/min=100/merge=fwd,back1.5x,keep/breadcrumb=1"
        ],
    )
    embedder_config: str | None = Field(
        description="Embedding model and dimensions the document was processed with (null if"
        " indexed before they were recorded).",
        examples=["voyage-4/document/1024"],
    )
    created_at: datetime = Field(
        description="First upload (UTC).", examples=["2026-10-15T09:30:00Z"]
    )
    updated_at: datetime = Field(
        description="Last change: upload or rename (UTC).", examples=["2026-10-15T09:30:00Z"]
    )
    chunked_at: datetime | None = Field(
        description="When the current chunks were made (UTC).",
        examples=["2026-10-15T09:30:01Z"],
    )
    embedded_at: datetime | None = Field(
        description="When the current chunks were embedded (UTC).",
        examples=["2026-10-15T09:30:04Z"],
    )
    has_card: bool = Field(
        description="Whether the document has a card (its ficha): `GET"
        " /admin/documents/{doc_id}/card`.",
        examples=[True],
    )

    @classmethod
    def from_row(cls, row: DocumentRow, settings: Settings) -> "Document":
        status, reason = document_status(row.chunker_config, row.embedder_config, settings)
        return cls(
            doc_id=row.doc_id,
            tenant=row.tenant,
            title=row.title,
            source_key=row.source_key,
            status=status,
            outdated_reason=reason,
            chunk_count=row.chunk_count,
            size_bytes=row.size_bytes,
            content_hash=row.content_hash,
            chunk_signature=row.chunk_signature,
            embed_signature=row.embed_signature,
            chunker_config=row.chunker_config,
            embedder_config=row.embedder_config,
            created_at=_utc(row.created_at),
            updated_at=_utc(row.updated_at),
            chunked_at=_utc(row.chunked_at),
            embedded_at=_utc(row.embedded_at),
            has_card=row.has_card,
        )


class Page[T](BaseModel):
    """One page of a listing. Subclass it per item type, so OpenAPI gets a clean name."""

    items: list[T] = Field(description="The items of this page, possibly empty.")
    total: int = Field(
        description="Number of items matching the filters, across all pages.", examples=[42]
    )
    limit: int = Field(description="Page size requested.", examples=[25])
    offset: int = Field(description="Number of matching items skipped.", examples=[0])


class DocumentPage(Page[Document]):
    """A page of documents."""


class Chunk(BaseModel):
    """One stored chunk of a document."""

    chunk_index: int = Field(
        description="Position of the chunk in the document, from 0.", examples=[2]
    )
    heading: str | None = Field(
        description="Path of the Markdown headings the chunk sits under, joined with ` > `;"
        " null before the first heading.",
        examples=["PRO-014 Control de sellado > 3. Pasos"],
    )
    chunk_text: str = Field(
        description="The chunk's text. The text that was embedded is `heading`, a blank line"
        " and this text (only this text when `heading` is null).",
        examples=[
            "Comprobar la presión de la junta antes de cada turno y anotar el valor en el registro."
        ],
    )
    char_count: int = Field(
        description="Length of `chunk_text` in characters (not bytes).", examples=[86]
    )
    embedding: list[float] | None = Field(
        description="The stored vector, one float per dimension of the embedding model. Null"
        " unless `include_embedding=true`.",
        examples=[None],
    )

    @classmethod
    def from_row(cls, row: ChunkRow) -> "Chunk":
        return cls(
            chunk_index=row.chunk_index,
            heading=row.heading,
            chunk_text=row.chunk_text,
            char_count=row.char_count,
            embedding=row.embedding,
        )


class ChunkPage(Page[Chunk]):
    """A page of a document's chunks."""

    # Redeclared only for the example: the chunks' default page size is 50.
    limit: int = Field(description="Page size requested.", examples=[50])


class DocumentUpdate(BaseModel):
    """Changes to a document that need no reprocessing. Only the title, for now."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] = Field(
        description="New display title. Surrounding whitespace is removed; 1 to 200"
        " characters remain.",
        examples=["PRO-014 Control de sellado (rev. 3)"],
    )


MAX_BULK_DELETE = 100


class DocumentDeleteRequest(BaseModel):
    """The documents to delete at once."""

    model_config = ConfigDict(extra="forbid")

    doc_ids: list[Annotated[str, StringConstraints(pattern=DOC_ID_PATTERN)]] = Field(
        min_length=1,
        max_length=MAX_BULK_DELETE,
        json_schema_extra={"uniqueItems": True},
        description=f"Ids of the documents to delete: 1 to {MAX_BULK_DELETE}, no repeats.",
        examples=[["upload-1890b5dc5335", "upload-4be0c2a91d7f"]],
    )

    @field_validator("doc_ids")
    @classmethod
    def _no_repeats(cls, doc_ids: list[str]) -> list[str]:
        if len(set(doc_ids)) != len(doc_ids):
            raise PydanticCustomError("duplicate_doc_ids", "doc_ids must not repeat an id")
        return doc_ids


class DeletedDocument(BaseModel):
    """A document that was deleted, with its chunks."""

    doc_id: str = Field(description="Id of the deleted document.", examples=["upload-1890b5dc5335"])
    tenant: str = Field(description="Tenant it belonged to.", examples=["acme"])
    chunk_count: int = Field(description="Chunks deleted with it.", examples=[12])

    @classmethod
    def from_row(cls, row: DeletedRow) -> "DeletedDocument":
        return cls(doc_id=row.doc_id, tenant=row.tenant, chunk_count=row.chunk_count)


class DocumentDeleteResult(BaseModel):
    """What a bulk delete did. Both lists keep the order of the request."""

    deleted: list[DeletedDocument] = Field(
        description="The documents deleted, with their chunks.",
        examples=[[{"doc_id": "upload-1890b5dc5335", "tenant": "acme", "chunk_count": 12}]],
    )
    not_found: list[str] = Field(
        description="Requested ids with no document (never stored, or already deleted).",
        examples=[["upload-4be0c2a91d7f"]],
    )


class TenantSummary(BaseModel):
    """A tenant with stored documents."""

    tenant: str = Field(description="Tenant id, as given on upload.", examples=["acme"])
    document_count: int = Field(
        description="Number of the tenant's stored documents, whatever their status.",
        examples=[4],
    )
    chunk_count: int = Field(
        description="Total chunks of those documents (the sum of their `chunk_count`).",
        examples=[57],
    )

    @classmethod
    def from_row(cls, row: TenantRow) -> "TenantSummary":
        return cls(
            tenant=row.tenant, document_count=row.document_count, chunk_count=row.chunk_count
        )


CHUNKER_CONFIG_EXAMPLE = (
    "md-header+recursive@v3/size=800/overlap=80/min=100/merge=fwd,back1.5x,keep/breadcrumb=1"
)


class ChunkingSettings(BaseModel):
    """How new uploads and reprocesses are chunked."""

    chunker_version: str = Field(
        description="Version of the chunking algorithm and of the embedded text format.",
        examples=["md-header+recursive@v3"],
    )
    chunk_size: int = Field(
        description="Target chunk size in characters (`CHUNK_SIZE`).", examples=[800]
    )
    chunk_overlap: int = Field(
        description="Characters shared by consecutive chunks of a split section (`CHUNK_OVERLAP`).",
        examples=[80],
    )
    min_chunk_size: int = Field(
        description="Chunks shorter than this are merged into a neighbour (`MIN_CHUNK_SIZE`).",
        examples=[100],
    )
    chunker_config: str = Field(
        description="All of the above as one string: a document whose `chunker_config`"
        " differs is outdated (`chunker_changed`).",
        examples=[CHUNKER_CONFIG_EXAMPLE],
    )


class EmbeddingSettings(BaseModel):
    """How chunks are embedded. No keys or URLs."""

    provider: Literal["voyage", "fake"] = Field(
        description="Embedding provider (`EMBEDDING_PROVIDER`); `fake` is for tests and"
        " local runs.",
        examples=["voyage"],
    )
    model: str = Field(description="Embedding model (`EMBEDDING_MODEL`).", examples=["voyage-4"])
    dimensions: int = Field(
        description="Vector size (`EMBEDDING_DIMENSIONS`); the database column must match.",
        examples=[1024],
    )
    batch_size: int = Field(
        description="Texts per provider request (`EMBEDDING_BATCH_SIZE`).", examples=[128]
    )
    embedder_config: str = Field(
        description="Model and dimensions as one string: a document whose `embedder_config`"
        " differs is outdated (`embedder_changed`).",
        examples=["voyage-4/document/1024"],
    )


class UploadSettings(BaseModel):
    """Limits on uploads."""

    max_upload_bytes: int = Field(
        description="Largest accepted file in bytes (`MAX_UPLOAD_BYTES`); larger ones get `413`.",
        examples=[5242880],
    )


class OutdatedCounts(BaseModel):
    """Outdated documents by reason, as `outdated_reason` reports them. A document whose
    chunker and embedder configs both differ counts as `chunker_changed` only."""

    unknown: int = Field(
        description="Indexed before configs were stored: their settings are not known.",
        examples=[0],
    )
    chunker_changed: int = Field(description="Chunked with other chunking settings.", examples=[2])
    embedder_changed: int = Field(
        description="Same chunking, embedded with another model or vector size.", examples=[1]
    )


class DocumentStatusCounts(BaseModel):
    """How the stored documents compare with the current settings, across all tenants."""

    total: int = Field(description="Stored documents.", examples=[12])
    indexed: int = Field(
        description="Documents the current settings would index the same way.", examples=[9]
    )
    outdated: OutdatedCounts = Field(
        description="The other documents, by reason; reprocessing brings them up to date."
    )


class CopilotSettings(BaseModel):
    """The models and prompt versions the copilot uses; never the provider key."""

    configured: bool = Field(
        description="Whether a model provider key is set (`OPENROUTER_API_KEY`); without one,"
        " messages and summaries answer `503 llm_not_configured`. The key is never returned.",
        examples=[True],
    )
    model: str = Field(
        description="The conversation's model (`LLM_MODEL`).",
        examples=["mistralai/mistral-small-3.2-24b-instruct"],
    )
    summary_model: str = Field(
        description="The model a new AI case summary uses: `SUMMARY_MODEL`, else `LLM_MODEL`.",
        examples=["mistralai/mistral-small-3.2-24b-instruct"],
    )
    summary_model_source: Literal["summary_model", "llm_model"] = Field(
        description="Where `summary_model` comes from: `SUMMARY_MODEL` (`summary_model`) or,"
        " when that is unset, `LLM_MODEL` (`llm_model`).",
        examples=["llm_model"],
    )
    prompts_version: str = Field(
        description="The conversation prompts' version (`PROMPTS_VERSION`).",
        examples=["draft-1"],
    )
    summary_prompts_version: str = Field(
        description="The summary prompt's version (`SUMMARY_PROMPTS_VERSION`).",
        examples=["summary-draft-1"],
    )
    summary_max_tokens: int = Field(
        description="The most tokens a summary may take (`SUMMARY_MAX_TOKENS`).", examples=[800]
    )

    @classmethod
    def build(cls, settings: Settings) -> "CopilotSettings":
        return cls(
            configured=settings.openrouter_api_key is not None,
            model=settings.llm_model,
            summary_model=settings.summary_model or settings.llm_model,
            summary_model_source="summary_model" if settings.summary_model else "llm_model",
            prompts_version=settings.prompts_version,
            summary_prompts_version=settings.summary_prompts_version,
            summary_max_tokens=settings.summary_max_tokens,
        )


class IndexingSettings(BaseModel):
    """The settings new uploads and reprocesses use, the documents' status against them,
    and the copilot's models. The name is historical (it held indexing settings only)."""

    chunking: ChunkingSettings = Field(description="Chunking settings.")
    embedding: EmbeddingSettings = Field(description="Embedding settings.")
    uploads: UploadSettings = Field(description="Upload limits.")
    documents: DocumentStatusCounts = Field(description="Document counts by status.")
    copilot: CopilotSettings = Field(description="The copilot's models and prompt versions.")

    @classmethod
    def build(cls, settings: Settings, counts: StatusCounts) -> "IndexingSettings":
        chunker_config, embedder_config = current_configs(settings)
        return cls(
            chunking=ChunkingSettings(
                chunker_version=signatures.CHUNKER_VERSION,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                min_chunk_size=settings.min_chunk_size,
                chunker_config=chunker_config,
            ),
            embedding=EmbeddingSettings(
                provider=settings.embedding_provider,
                model=settings.embedding_model,
                dimensions=settings.embedding_dimensions,
                batch_size=settings.embedding_batch_size,
                embedder_config=embedder_config,
            ),
            uploads=UploadSettings(max_upload_bytes=settings.max_upload_bytes),
            copilot=CopilotSettings.build(settings),
            documents=DocumentStatusCounts(
                total=counts.total,
                indexed=counts.indexed,
                outdated=OutdatedCounts(
                    unknown=counts.unknown,
                    chunker_changed=counts.chunker_changed,
                    embedder_changed=counts.embedder_changed,
                ),
            ),
        )


ServiceState = Literal["up", "down"]


class DatabaseHealth(BaseModel):
    """One query through the connection pool, run on every request. Where the database
    runs is given as a category only: never its host or URL."""

    status: ServiceState = Field(description="`up` if the query answered in time.", examples=["up"])
    latency_ms: int = Field(
        description="How long the check took, waiting for a connection included.", examples=[4]
    )
    error: str | None = Field(
        description="`timeout` (no answer, or no free connection, within 2 s) or"
        " `connection failed`; null when up.",
        examples=["timeout"],
    )
    location: Literal["local", "neon", "remote"] = Field(
        description="Where it runs, from `DATABASE_URL`: `local` (localhost or a Unix"
        " socket), `neon` (a `*.neon.tech` host, pooled or direct) or `remote` (any other"
        " host). Known even when it is down.",
        examples=["neon"],
    )
    postgres_version: str | None = Field(
        description="PostgreSQL server version, its number only; null when down.",
        examples=["18.1"],
    )
    pgvector_version: str | None = Field(
        description="Version of the `vector` extension; null when down or not installed.",
        examples=["0.8.1"],
    )


class EmbeddingHealth(BaseModel):
    """The embedding provider: a check embedding one short word (cached for 60 s), and the
    outcome of the last real embedding calls since the service started."""

    status: ServiceState = Field(
        description="`up` if the check embedded its word within 5 s, without retries.",
        examples=["up"],
    )
    provider: Literal["voyage", "fake"] = Field(
        description="Embedding provider (`EMBEDDING_PROVIDER`); `fake` is always up.",
        examples=["voyage"],
    )
    checked_at: datetime = Field(
        description="When the check ran (UTC); older than this request when `cached`.",
        examples=["2026-11-05T10:14:03Z"],
    )
    latency_ms: int = Field(description="How long the check took.", examples=[180])
    error: str | None = Field(
        description="Why the check failed; null when up.",
        examples=["Embedding provider unreachable (ReadTimeout)"],
    )
    cached: bool = Field(
        description="Whether this is the result of an earlier check (up to 60 s old)."
        " `refresh=true` always checks again.",
        examples=[True],
    )
    last_success_at: datetime | None = Field(
        description="Last successful embedding call by an upload, a reprocess or a search"
        " (UTC); null if none since the service started.",
        examples=["2026-11-05T09:58:41Z"],
    )
    last_error_at: datetime | None = Field(
        description="Last failed embedding call by an upload, a reprocess or a search"
        " (UTC); null if none since the service started.",
        examples=["2026-11-05T10:12:10Z"],
    )
    last_error: str | None = Field(
        description="Why that call failed.", examples=["Embedding provider returned HTTP 503"]
    )


class ServiceHealth(BaseModel):
    """Whether the services the API depends on work."""

    status: Literal["ok", "degraded"] = Field(
        description="`ok` when the database and the embedding provider are both up.",
        examples=["ok"],
    )
    database: DatabaseHealth = Field(description="The database.")
    embeddings: EmbeddingHealth = Field(description="The embedding provider.")


MAX_QUERY_CHARS = 2000
MAX_SEARCH_TENANTS = 50
MAX_SEARCH_DOC_IDS = 50


def _no_repeats(values: list[str] | None, field: str) -> list[str] | None:
    if values is not None and len(set(values)) != len(values):
        raise PydanticCustomError(f"duplicate_{field}", f"{field} must not repeat a value")
    return values


class SearchRequest(BaseModel):
    """A question to find the nearest chunks for, and where to look."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_CHARS)
    ] = Field(
        description="The question, in the plant team's words. Surrounding whitespace is"
        f" removed; 1 to {MAX_QUERY_CHARS} characters remain. Never logged.",
        examples=["¿Qué herramienta uso si tengo muchos tipos de defecto?"],
    )
    tenants: list[Annotated[str, StringConstraints(pattern=TENANT_PATTERN)]] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_SEARCH_TENANTS,
        json_schema_extra={"uniqueItems": True},
        description="Tenants to search, 1 to"
        f" {MAX_SEARCH_TENANTS}, no repeats; null searches every tenant. A tenant without"
        " documents is not an error, it just adds no results. The production agent will"
        " always search one customer's tenant plus the shared `ayo` tenant, never across"
        " customers; searching every tenant is for administrators.",
        examples=[["cliente-acme", "ayo"]],
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=MAX_SEARCH_TOP_K,
        description=f"How many chunks to return at most, 1 to {MAX_SEARCH_TOP_K}.",
        examples=[5],
    )
    min_similarity: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Drop results whose `similarity` is below this, 0 to 1; null keeps them"
        " all. Not calibrated yet: the evaluation harness reports the similarities of"
        " answerable and unanswerable questions to choose it.",
        examples=[0.5],
    )
    doc_ids: list[Annotated[str, StringConstraints(pattern=DOC_ID_PATTERN)]] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_SEARCH_DOC_IDS,
        json_schema_extra={"uniqueItems": True},
        description=f"Search only these documents, 1 to {MAX_SEARCH_DOC_IDS} ids, no repeats;"
        " null searches every document. Useful to debug one document. Unknown ids add no"
        " results.",
        examples=[["upload-1890b5dc5335"]],
    )
    include_outdated: bool = Field(
        default=False,
        description="Also search documents embedded with another embedding model (or an"
        " unknown one), flagged with `embedder_outdated`. Their vectors live in another"
        " space, so their similarities are not comparable; by default they are skipped and"
        " counted in `skipped`. A chunking change alone never skips a document.",
        examples=[False],
    )
    debug: bool = Field(
        default=False,
        description="Add `debug` to the answer: the text embedded, the configs and timings.",
        examples=[False],
    )

    @field_validator("tenants")
    @classmethod
    def _unique_tenants(cls, tenants: list[str] | None) -> list[str] | None:
        return _no_repeats(tenants, "tenants")

    @field_validator("doc_ids")
    @classmethod
    def _unique_doc_ids(cls, doc_ids: list[str] | None) -> list[str] | None:
        return _no_repeats(doc_ids, "doc_ids")


class SearchHitResult(BaseModel):
    """One chunk found, with what a result list shows of its document."""

    rank: int = Field(description="Position in the results, from 1.", examples=[1])
    similarity: float = Field(
        description="Cosine similarity between the query and the chunk, rounded to 4"
        " decimals: 1 for the same direction, 0 for unrelated, negative for opposite."
        " Results are ordered by it, highest first; ties by `chunk_id`.",
        examples=[0.8734],
    )
    chunk_id: UUID = Field(
        description="Stable id of the chunk until its document is reprocessed or replaced.",
        examples=["0b9f6c1e-3d2a-4f5b-8c7d-9e0a1b2c3d4e"],
    )
    chunk_index: int = Field(
        description="Position of the chunk in its document, from 0 (as in the chunks listing).",
        examples=[3],
    )
    heading: str | None = Field(
        description="Path of the Markdown headings the chunk sits under, joined with ` > `;"
        " null before the first heading.",
        examples=["Método Pareto > Cuándo aplicarlo"],
    )
    chunk_text: str = Field(
        description="The chunk's text (without the heading path that was embedded with it).",
        examples=[
            "Usa el diagrama de Pareto cuando tengas muchos tipos de defecto y necesites"
            " decidir cuáles atacar primero: el 20% de las causas suele explicar el 80%."
        ],
    )
    char_count: int = Field(
        description="Length of `chunk_text` in characters (not bytes).", examples=[148]
    )
    doc_id: str = Field(
        description="The document the chunk belongs to (link to its detail).",
        examples=["upload-3f9a1c2b7d4e"],
    )
    document_title: str | None = Field(
        description="The document's display title.", examples=["Método Pareto"]
    )
    source_key: str = Field(
        description="Name that identifies the document within its tenant.",
        examples=["pareto.md"],
    )
    tenant: str = Field(description="Tenant the document belongs to.", examples=["ayo"])
    embedder_outdated: bool = Field(
        description="The document was embedded with another (or an unknown) embedding model:"
        " its similarity is not comparable. Only true with `include_outdated`; reprocess the"
        " document to fix it.",
        examples=[False],
    )

    @classmethod
    def from_result(cls, result: SearchResult) -> "SearchHitResult":
        hit = result.hit
        return cls(
            rank=result.rank,
            similarity=result.similarity,
            chunk_id=hit.chunk_id,
            chunk_index=hit.chunk_index,
            heading=hit.heading,
            chunk_text=hit.chunk_text,
            char_count=hit.char_count,
            doc_id=hit.doc_id,
            document_title=hit.title,
            source_key=hit.source_key,
            tenant=hit.tenant,
            embedder_outdated=hit.embedder_outdated,
        )


class SearchSkipped(BaseModel):
    """Documents matching the filters that were not searched."""

    embedder_mismatch: int = Field(
        description="Documents embedded with another embedding model, or an unknown one,"
        " and so skipped (0 with `include_outdated`). Reprocess them to make them"
        " searchable again.",
        examples=[2],
    )


class SearchTimings(BaseModel):
    """Where the time went, in milliseconds rounded to 0.1."""

    embed: float = Field(description="Embedding the query (the provider call).", examples=[41.2])
    search: float = Field(description="The database search.", examples=[6.3])
    total: float = Field(description="Both, as measured around them.", examples=[47.5])


class SearchDebug(BaseModel):
    """How the search ran, for diagnosis."""

    embedded_query: str = Field(
        description="The text sent to the embedding provider: the trimmed query. The"
        " provider adds its own retrieval prompt for `input_type`.",
        examples=["¿Qué herramienta uso si tengo muchos tipos de defecto?"],
    )
    input_type: Literal["query"] = Field(
        description="How the query was embedded (documents are embedded as `document`).",
        examples=["query"],
    )
    embedder_config: str = Field(
        description="Embedding model and dimensions searched with; documents with another"
        " value are skipped unless `include_outdated`.",
        examples=["voyage-4/document/1024"],
    )
    chunker_config: str = Field(
        description="Current chunking settings (documents chunked otherwise are still searched).",
        examples=[CHUNKER_CONFIG_EXAMPLE],
    )
    timings_ms: SearchTimings = Field(description="Durations of the stages.")


def _ms(value: float) -> float:
    return round(value, 1)


class SearchResponse(BaseModel):
    """The nearest chunks, what was skipped and, on request, how the search ran."""

    query: str = Field(
        description="The query as searched (trimmed).",
        examples=["¿Qué herramienta uso si tengo muchos tipos de defecto?"],
    )
    results: list[SearchHitResult] = Field(
        description="The nearest chunks, best first; empty when nothing matches the filters"
        " or passes `min_similarity`."
    )
    skipped: SearchSkipped = Field(description="Documents left out of the search.")
    debug: SearchDebug | None = Field(
        description="Present (not null) only with `debug=true`.",
        examples=[
            {
                "embedded_query": "¿Qué herramienta uso si tengo muchos tipos de defecto?",
                "input_type": "query",
                "embedder_config": "voyage-4/document/1024",
                "chunker_config": CHUNKER_CONFIG_EXAMPLE,
                "timings_ms": {"embed": 41.2, "search": 6.3, "total": 47.5},
            }
        ],
    )

    @classmethod
    def from_outcome(cls, outcome: SearchOutcome, *, debug: bool) -> "SearchResponse":
        return cls(
            query=outcome.embedded_query,
            results=[SearchHitResult.from_result(result) for result in outcome.results],
            skipped=SearchSkipped(embedder_mismatch=outcome.embedder_mismatch),
            debug=SearchDebug(
                embedded_query=outcome.embedded_query,
                input_type="query",
                embedder_config=outcome.embedder_config,
                chunker_config=outcome.chunker_config,
                timings_ms=SearchTimings(
                    embed=_ms(outcome.embed_ms),
                    search=_ms(outcome.search_ms),
                    total=_ms(outcome.total_ms),
                ),
            )
            if debug
            else None,
        )


# --- The copilot (conversations) -----------------------------------------------------

# The longest `user_id` a channel may send; stored as the case's `created_by`.
MAX_USER_ID_CHARS = 200
SESSION_ID_EXAMPLE = "3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14"
CASE_ID_EXAMPLE = "8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52"

_PHASE_DESCRIPTION = (
    "`understand` (the four facts), `challenge` (evidence), `analyse` (the cause),"
    " `action` (actions with owner and date), `followup` (tracking them) or `closed`."
)


class CopilotMessageRequest(BaseModel):
    """One message from the plant team to the copilot."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "session_id": SESSION_ID_EXAMPLE,
                    "tenant": "cliente-acme",
                    "text": "Tenemos un 4 % de merma en la llenadora de la línea 2.",
                    "user_id": "operario-17",
                }
            ]
        },
    )

    session_id: UUID = Field(
        description="The conversation, generated by the client (a UUID). The first message"
        " of a session opens a case; the next ones continue it.",
        examples=[SESSION_ID_EXAMPLE],
    )
    tenant: Annotated[str, StringConstraints(pattern=TENANT_PATTERN)] = Field(
        description="The customer. A session belongs to the tenant of its first message;"
        " another tenant gets `422 tenant_mismatch`.",
        examples=["cliente-acme"],
    )
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        description="The message. Surrounding whitespace is removed; 1 to"
        " `MAX_USER_MESSAGE_CHARS` (default 4000) characters remain. Never logged.",
        examples=["Tenemos un 4 % de merma en la llenadora de la línea 2."],
    )
    user_id: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_USER_ID_CHARS),
        ]
        | None
    ) = Field(
        default=None,
        description=f"Who writes, 1 to {MAX_USER_ID_CHARS} characters; optional. Recorded as"
        " the case's creator on the first message.",
        examples=["operario-17"],
    )


class ToolUse(BaseModel):
    """One tool call the copilot made in the turn: what it tried to record, not the values."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"name": "record_field", "ok": True}]}
    )

    name: str = Field(
        description="The tool: `record_field`, `log_event`, `add_action`, `update_action` or"
        " `propose_transition` (any other name was refused).",
        examples=["record_field"],
    )
    ok: bool = Field(
        description="Whether it was accepted. A refused call (invalid values, criteria not"
        " met) changed nothing; the copilot was told why.",
        examples=[True],
    )


class CopilotMessageResponse(BaseModel):
    """The copilot's reply and where the case stands after the turn."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "session_id": SESSION_ID_EXAMPLE,
                    "case_id": CASE_ID_EXAMPLE,
                    "reply": "Entendido. ¿Qué datos tenéis de la llenadora desde el lunes?",
                    "phase": "challenge",
                    "previous_phase": "understand",
                    "phase_changed": True,
                    "turn": 3,
                    "tools_used": [
                        {"name": "record_field", "ok": True},
                        {"name": "propose_transition", "ok": True},
                    ],
                }
            ]
        }
    )

    session_id: UUID = Field(description="The session, as sent.", examples=[SESSION_ID_EXAMPLE])
    case_id: UUID = Field(
        description="The case behind the session: the same for every message of the session.",
        examples=[CASE_ID_EXAMPLE],
    )
    reply: str = Field(
        description="The copilot's answer, in Spanish. When a phase changed, it already"
        " opens the new phase.",
        examples=["Entendido. ¿Qué datos tenéis de la llenadora desde el lunes?"],
    )
    phase: Phase = Field(
        description=f"The phase after the turn: {_PHASE_DESCRIPTION}", examples=["challenge"]
    )
    previous_phase: Phase = Field(description="The phase before the turn.", examples=["understand"])
    phase_changed: bool = Field(
        description="Whether the turn moved the case to another phase.", examples=[True]
    )
    turn: int = Field(ge=1, description="The turn's number in the case, from 1.", examples=[3])
    tools_used: list[ToolUse] = Field(
        description="The tool calls of the turn, in order; empty when the copilot only wrote."
    )


class CopilotSessionFields(BaseModel):
    """The four facts of the problem; null until recorded."""

    what: str | None = Field(description="What happens.", examples=["Merma del 4 % en el envasado"])
    where: str | None = Field(description="Where it happens.", examples=["Línea 2, llenadora"])
    since: str | None = Field(description="Since when.", examples=["Desde el lunes 9"])
    standard: str | None = Field(
        description="What should happen instead (the standard).",
        examples=["Merma máxima del 1,5 %"],
    )


class CopilotSessionEvent(BaseModel):
    """An annotation the copilot recorded: evidence, a hypothesis, a discarded hypothesis or
    the validated cause."""

    id: int = Field(description="The annotation's id, in recording order.", examples=[12])
    event_type: Literal["evidence", "hypothesis", "hypothesis_discarded", "validated_cause"] = (
        Field(description="What kind of annotation it is.", examples=["evidence"])
    )
    content: str = Field(
        description="The annotation, as recorded.",
        examples=["El sensor de nivel marca 3 mm de más desde el cambio de formato"],
    )
    state_at_time: Phase = Field(
        description="The phase it was recorded in.", examples=["challenge"]
    )
    created_at: datetime = Field(
        description="When it was recorded (UTC).", examples=["2026-11-12T09:31:04Z"]
    )

    @classmethod
    def from_event(cls, event: Event) -> "CopilotSessionEvent":
        return cls(
            id=event.id,
            event_type=event.event_type,
            content=event.content,
            state_at_time=event.state_at_time,
            created_at=_utc(event.created_at),
        )


class CopilotSessionAction(BaseModel):
    """An agreed action."""

    id: int = Field(description="The action's id.", examples=[3])
    description: str = Field(
        description="What to do.", examples=["Recalibrar el sensor de nivel de la llenadora"]
    )
    owner: str = Field(description="Who does it.", examples=["Ana (mantenimiento)"])
    due_date: date_type = Field(description="By when.", examples=["2026-11-20"])
    status: Literal["pending", "done"] = Field(
        description="`pending` or `done`.", examples=["pending"]
    )
    overdue: bool = Field(
        description="Pending and past its due date, in `APP_TIMEZONE` (computed, not stored).",
        examples=[False],
    )

    @classmethod
    def from_item(cls, item: SessionAction) -> "CopilotSessionAction":
        return cls(
            id=item.action.id,
            description=item.action.description,
            owner=item.action.owner,
            due_date=item.action.due_date,
            status=item.action.status,
            overdue=item.overdue,
        )


class CopilotSessionMessage(BaseModel):
    """One message of the conversation."""

    role: Literal["user", "assistant"] = Field(
        description="`user` (the plant team) or `assistant` (the copilot).", examples=["user"]
    )
    content: str = Field(
        description="The message.",
        examples=["Tenemos un 4 % de merma en la llenadora de la línea 2."],
    )
    state_at_time: Phase = Field(
        description="The phase when it was sent: a user message carries the phase its turn"
        " started in, a reply the phase it ended in.",
        examples=["understand"],
    )
    created_at: datetime = Field(
        description="When it was stored (UTC).", examples=["2026-11-12T09:30:58Z"]
    )


class CopilotSession(BaseModel):
    """A session's case, for inspection while testing. No prompts, traces or retrieved
    text."""

    session_id: UUID = Field(description="The session.", examples=[SESSION_ID_EXAMPLE])
    case_id: UUID = Field(description="The case behind the session.", examples=[CASE_ID_EXAMPLE])
    tenant: str = Field(description="The case's tenant.", examples=["cliente-acme"])
    phase: Phase = Field(
        description=f"The current phase: {_PHASE_DESCRIPTION}", examples=["analyse"]
    )
    version: int = Field(ge=0, description="Bumped by every committed turn.", examples=[7])
    turns: int = Field(ge=0, description="Committed turns.", examples=[4])
    fields: CopilotSessionFields = Field(description="The four facts.")
    events: list[CopilotSessionEvent] = Field(description="The annotations, oldest first.")
    actions: list[CopilotSessionAction] = Field(description="The actions, oldest first.")
    messages: list[CopilotSessionMessage] = Field(description="The conversation, oldest first.")

    @classmethod
    def from_view(cls, session_id: UUID, view: SessionView) -> "CopilotSession":
        return cls(
            session_id=session_id,
            case_id=view.problem_id,
            tenant=view.tenant,
            phase=view.phase,
            version=view.version,
            turns=view.turns,
            fields=CopilotSessionFields(**view.fields),
            events=[CopilotSessionEvent.from_event(event) for event in view.events],
            actions=[CopilotSessionAction.from_item(item) for item in view.actions],
            messages=[
                CopilotSessionMessage(
                    role=message.role,
                    content=message.content,
                    state_at_time=message.state_at_time,
                    created_at=_utc(message.created_at),
                )
                for message in view.messages
            ],
        )


# --- Cases (admin) -----------------------------------------------------------------------

# A case has no title of its own: the listing shows `what`, cut to this length.
CASE_TITLE_MAX_CHARS = 80


def case_title(what: str | None) -> str | None:
    """`what` on one line, cut to `CASE_TITLE_MAX_CHARS` with an ellipsis; None if unset."""
    text = " ".join((what or "").split())
    if not text:
        return None
    if len(text) <= CASE_TITLE_MAX_CHARS:
        return text
    return text[: CASE_TITLE_MAX_CHARS - 1].rstrip() + "…"


class CaseListItem(BaseModel):
    """One case of the listing, from any channel. Content is limited to the title."""

    case_id: UUID = Field(description="The case.", examples=[CASE_ID_EXAMPLE])
    tenant: str = Field(description="The case's tenant.", examples=["cliente-acme"])
    title: str | None = Field(
        description=f"What happens (`what`), on one line and cut to {CASE_TITLE_MAX_CHARS}"
        " characters; null until the copilot records it.",
        examples=["Merma del 4 % en el envasado de la línea 2"],
    )
    phase: Phase = Field(
        description=f"The current phase: {_PHASE_DESCRIPTION}", examples=["analyse"]
    )
    turns: int = Field(ge=0, description="Committed turns.", examples=[4])
    pending_actions: int = Field(ge=0, description="Actions not done yet.", examples=[2])
    overdue_actions: int = Field(
        ge=0,
        description="Pending actions past their due date, in `APP_TIMEZONE` (the same rule as"
        " `overdue` in the session view).",
        examples=[1],
    )
    created_at: datetime = Field(
        description="When the case was opened (UTC).", examples=["2026-11-12T09:30:58Z"]
    )
    updated_at: datetime = Field(
        description="When the last turn was committed, else when it was opened (UTC).",
        examples=["2026-11-13T16:02:11Z"],
    )
    closed_at: datetime | None = Field(
        description="When it was closed (UTC); null while open.", examples=[None]
    )
    web_session_id: UUID | None = Field(
        description="The web session linked to the case, to keep talking through"
        " `POST /copilot/messages`; null for a case opened from another channel.",
        examples=[SESSION_ID_EXAMPLE],
    )

    @classmethod
    def from_row(cls, row: CaseRow) -> "CaseListItem":
        return cls(
            case_id=row.id,
            tenant=row.tenant,
            title=case_title(row.what),
            phase=row.state,
            turns=row.turns,
            pending_actions=row.pending_actions,
            overdue_actions=row.overdue_actions,
            created_at=_utc(row.created_at),
            updated_at=_utc(row.updated_at),
            closed_at=_utc(row.closed_at),
            web_session_id=None if row.web_session_id is None else UUID(row.web_session_id),
        )


class CasePage(Page[CaseListItem]):
    """A page of cases."""


class LLMUsage(BaseModel):
    """Model usage as the provider reported it: calls, tokens and cost. The same shape for
    a turn, the AI summary and a whole case; a total adds what was reported, and a figure
    is null when nothing reported it."""

    llm_calls: int = Field(ge=0, description="Model calls.", examples=[2])
    prompt_tokens: int | None = Field(
        ge=0, description="Input tokens; null if not reported.", examples=[3120]
    )
    completion_tokens: int | None = Field(
        ge=0, description="Output tokens; null if not reported.", examples=[210]
    )
    total_tokens: int | None = Field(
        ge=0, description="All tokens; null if not reported.", examples=[3330]
    )
    cost: float | None = Field(
        ge=0,
        description="Cost in US dollars (OpenRouter credits, which are dollar-denominated; the"
        " fee on buying credits is not included); null if not reported.",
        examples=[0.0021],
    )

    @classmethod
    def from_trace(cls, trace: TraceRecord) -> "LLMUsage":
        return cls(
            llm_calls=trace.llm_calls,
            prompt_tokens=trace.prompt_tokens,
            completion_tokens=trace.completion_tokens,
            total_tokens=trace.total_tokens,
            cost=trace.cost,
        )

    @classmethod
    def from_summary(cls, summary: SummaryRecord) -> "LLMUsage":
        """One call; only its total tokens and cost are stored."""
        return cls(
            llm_calls=1,
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=summary.total_tokens,
            cost=summary.cost,
        )

    @classmethod
    def from_case(cls, case: CaseUsage) -> "LLMUsage":
        usage = case.usage
        return cls(
            llm_calls=case.llm_calls,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cost=usage.cost,
        )


class CaseSummary(BaseModel):
    """The stored AI summary of a case: a narrative generated on request, never updated by
    itself."""

    content: str = Field(
        description="The summary, as the model wrote it (Markdown).",
        examples=["La línea 2 pierde un 4 % en el envasado desde el lunes 9. ..."],
    )
    model: str = Field(description="The model that wrote it.", examples=["openai/gpt-4.1-mini"])
    generated_at: datetime = Field(
        description="When it was generated (UTC).", examples=["2026-11-13T16:05:40Z"]
    )
    source_version: int = Field(
        ge=0, description="The case `version` it was generated from.", examples=[7]
    )
    stale: bool = Field(
        description="The case has changed since (its `version` is past `source_version`):"
        " generate it again to include the latest turns.",
        examples=[False],
    )
    usage: LLMUsage = Field(
        description="What generating it used: one call, its total tokens and cost (prompt"
        " and completion tokens are not stored, so null). Regenerating replaces it."
    )

    @classmethod
    def from_stored(cls, stored: StoredSummary, *, case_version: int) -> "CaseSummary":
        return cls(
            content=stored.summary.content,
            model=stored.summary.model,
            generated_at=_utc(stored.created_at),
            source_version=stored.summary.source_version,
            stale=stored.summary.source_version < case_version,
            usage=LLMUsage.from_summary(stored.summary),
        )


class CaseDetail(BaseModel):
    """One case, from any channel: its header, the four facts, the annotations, the
    actions and the AI summary. The conversation and the turn traces are not here."""

    case_id: UUID = Field(description="The case.", examples=[CASE_ID_EXAMPLE])
    tenant: str = Field(description="The case's tenant.", examples=["cliente-acme"])
    title: str | None = Field(
        description=f"What happens (`what`), on one line and cut to {CASE_TITLE_MAX_CHARS}"
        " characters; null until the copilot records it (as in the listing).",
        examples=["Merma del 4 % en el envasado de la línea 2"],
    )
    phase: Phase = Field(
        description=f"The current phase: {_PHASE_DESCRIPTION}", examples=["analyse"]
    )
    version: int = Field(ge=0, description="Bumped by every committed turn.", examples=[7])
    turns: int = Field(ge=0, description="Committed turns.", examples=[4])
    created_at: datetime = Field(
        description="When the case was opened (UTC).", examples=["2026-11-12T09:30:58Z"]
    )
    updated_at: datetime = Field(
        description="When the last turn was committed, else when it was opened (UTC).",
        examples=["2026-11-13T16:02:11Z"],
    )
    closed_at: datetime | None = Field(
        description="When it was closed (UTC); null while open.", examples=[None]
    )
    web_session_id: UUID | None = Field(
        description="The web session linked to the case, to keep talking through"
        " `POST /copilot/messages`; null for a case opened from another channel.",
        examples=[SESSION_ID_EXAMPLE],
    )
    fields: CopilotSessionFields = Field(description="The four facts.")
    events: list[CopilotSessionEvent] = Field(description="The annotations, oldest first.")
    actions: list[CopilotSessionAction] = Field(
        description="The actions, oldest first; `overdue` is computed by the API."
    )
    summary: CaseSummary | None = Field(
        description="The AI summary, null until one is generated.",
        examples=[None],
    )
    usage: LLMUsage = Field(
        description="What the case's model calls used: every turn plus the stored AI"
        " summary. Each figure adds what was reported; null when nothing reported it."
    )

    @classmethod
    def from_detail(cls, detail: CaseDetailData) -> "CaseDetail":
        row, case = detail.row, detail.case
        return cls(
            case_id=row.id,
            tenant=row.tenant,
            title=case_title(case.what),
            phase=case.state,
            version=case.version,
            turns=row.turns,
            created_at=_utc(row.created_at),
            updated_at=_utc(row.updated_at),
            closed_at=_utc(row.closed_at),
            web_session_id=None if row.web_session_id is None else UUID(row.web_session_id),
            fields=CopilotSessionFields(**{name: case.get_field(name) for name in FIELDS}),
            events=[CopilotSessionEvent.from_event(event) for event in detail.events],
            actions=[CopilotSessionAction.from_item(item) for item in detail.actions],
            summary=None
            if detail.summary is None
            else CaseSummary.from_stored(detail.summary, case_version=case.version),
            usage=LLMUsage.from_case(detail.usage),
        )


# --- Case turns (admin) ------------------------------------------------------------------

TURN_PAGE_MAX = 50


class CaseTurnMessage(BaseModel):
    """One message of a turn."""

    content: str = Field(
        description="The message.",
        examples=["Tenemos un 4 % de merma en la llenadora de la línea 2."],
    )
    state_at_time: Phase = Field(
        description="The phase when it was sent: the user message carries the phase its turn"
        " started in, the reply the phase it ended in.",
        examples=["understand"],
    )
    created_at: datetime = Field(
        description="When it was stored (UTC).", examples=["2026-11-12T09:30:58Z"]
    )

    @classmethod
    def from_event(cls, event: Event) -> "CaseTurnMessage":
        return cls(
            content=event.content,
            state_at_time=event.state_at_time,
            created_at=_utc(event.created_at),
        )


class CaseToolCall(BaseModel):
    """One tool call of the turn: its name and outcome, never its arguments or result, except
    the question of a `search_knowledge` call and the documents it was narrowed to."""

    name: str = Field(
        description="The tool: `record_field`, `log_event`, `add_action`, `update_action`,"
        " `propose_transition` or `search_knowledge` (any other name was refused).",
        examples=["propose_transition"],
    )
    ok: bool = Field(
        description="Whether it was accepted. A refused call changed nothing.", examples=[False]
    )
    error_code: str | None = Field(
        description="Why it was refused (`invalid_arguments`, `criteria_not_met`,"
        " `transition_not_allowed`, ...); null when accepted.",
        examples=["criteria_not_met"],
    )
    target: Phase | None = Field(
        description="`propose_transition` only: the phase proposed. Null for other tools, for"
        " a proposal with invalid arguments and in traces recorded before it was stored.",
        examples=["analyse"],
    )
    missing: list[str] = Field(
        description="`propose_transition` refused with `criteria_not_met`: the codes of what"
        " the target phase still needs (`what`, `evidence`, ...); empty otherwise.",
        examples=[["evidence"]],
    )
    argument_errors: list[str] = Field(
        description="Refused with `invalid_arguments`: which argument failed and on which"
        " rule, as `<argument>:<rule>` codes (a JSON Schema keyword, or `empty`), at most"
        " five; `(arguments)` when the argument is not one the tool defines. Never the"
        " values. Empty otherwise, and in traces recorded before it was stored.",
        examples=[["content:maxLength"]],
    )
    query: str | None = Field(
        description="`search_knowledge` only (`RETRIEVAL_MODE=model`): the question the model"
        " searched with. It may hold customer content, like the messages. Null for other"
        " tools and for a search with invalid arguments.",
        examples=["cómo analizar paradas cortas por variación del material"],
    )
    documents: list[str] = Field(
        description="`search_knowledge` only: the catalog documents (`doc_id`s, at most"
        " three) the search was narrowed to. Empty for a search of the whole knowledge base,"
        " for other tools, and in traces recorded before it was stored.",
        examples=[["upload-1f2e3d4c5b6a"]],
    )


class CaseRetrievedChunk(BaseModel):
    """One knowledge chunk retrieved for the turn: ids, document and similarity, never its
    text."""

    chunk_id: UUID = Field(
        description="The chunk, as it was then (reprocessing a document replaces its chunks).",
        examples=["5b0d7c2e-9a41-4f3e-8c6d-2e1f0a9b7c34"],
    )
    doc_id: str = Field(description="The document it came from.", examples=["upload-1f2e3d4c5b6a"])
    document_title: str | None = Field(
        description="The document's current title; null when it has none or was deleted.",
        examples=["Procedimiento de calibración de la llenadora"],
    )
    document_deleted: bool = Field(
        description="The document no longer exists in the case's tenant.", examples=[False]
    )
    chunk_index: int | None = Field(
        ge=0,
        description="The chunk's position in its document now (from 0), to open the document"
        " on it; null when the chunk is no longer stored: the document was reprocessed or"
        " replaced since (its chunks were replaced) or deleted.",
        examples=[3],
    )
    similarity: float = Field(description="Cosine similarity to the query.", examples=[0.82])


class CaseModelCall(BaseModel):
    """One model call of the turn: content-free metadata as the provider reported it, never
    the prompt, text, tool arguments or reasoning."""

    phase: Phase = Field(
        description="The phase the call ran in (a turn that changes phase has calls in two).",
        examples=["challenge"],
    )
    model: str | None = Field(
        description="The model that answered; null if not reported.",
        examples=["deepseek/deepseek-v4.1-flash-1017"],
    )
    provider: str | None = Field(
        description="The upstream provider OpenRouter routed the call to; null if not reported.",
        examples=["DeepInfra"],
    )
    latency_ms: int = Field(
        ge=0, description="How long the call took, retries and waits included.", examples=[1830]
    )
    attempts: int = Field(ge=1, description="Requests made, retries included.", examples=[1])
    finish_reason: str | None = Field(
        description="Why the model stopped: `stop`, `tool_calls`, `length` (it hit"
        " `LLM_MAX_TOKENS`, reasoning included), ...; null if not reported.",
        examples=["tool_calls"],
    )
    prompt_tokens: int | None = Field(
        ge=0, description="Input tokens; null if not reported.", examples=[7840]
    )
    cached_tokens: int | None = Field(
        ge=0,
        description="Of the input tokens, those read from the provider's prompt cache; null"
        " if not reported.",
        examples=[6400],
    )
    completion_tokens: int | None = Field(
        ge=0,
        description="Output tokens, reasoning included; null if not reported.",
        examples=[312],
    )
    reasoning_tokens: int | None = Field(
        ge=0,
        description="Of the output tokens, those spent reasoning; null if not reported.",
        examples=[190],
    )
    cost: float | None = Field(
        ge=0, description="Cost in US dollars; null if not reported.", examples=[0.00041]
    )
    generation_id: str | None = Field(
        description="OpenRouter's id for the call, to look it up in its activity log; null"
        " if not reported.",
        examples=["gen-1764761234-AbCdEf"],
    )
    tool_calls: int = Field(
        ge=0,
        description="Tool calls the response made: the next ones in the trace's"
        " `tool_calls`, in order.",
        examples=[2],
    )


class CaseTrace(BaseModel):
    """The turn's metrics. No prompts, messages, tool arguments or retrieved text."""

    model: str | None = Field(
        description="The model that answered; null if no call returned.",
        examples=["openai/gpt-4.1-mini"],
    )
    prompts_version: str = Field(
        description="The prompt files' version used.", examples=["draft-1"]
    )
    usage: LLMUsage = Field(description="What the turn's model calls used, summed over them.")
    duration_ms: int = Field(ge=0, description="How long the turn took.", examples=[2450])
    capped: bool = Field(
        description="The turn hit `MAX_TOOL_ROUNDS` or `TURN_TIMEOUT_SECONDS` and ended with"
        " the fallback message.",
        examples=[False],
    )
    retrieval_error: str | None = Field(
        description="Why the knowledge search failed (`embedding_failed`); null when it ran"
        " or was not needed.",
        examples=[None],
    )
    tool_calls: list[CaseToolCall] = Field(description="The tool calls, in order.")
    retrieved: list[CaseRetrievedChunk] = Field(
        description="The chunks retrieved, in the order the copilot saw them; empty when"
        " the phase does not search."
    )
    calls: list[CaseModelCall] = Field(
        description="The turn's model calls, in order; empty for turns recorded before"
        " they were stored (2026-12-03)."
    )
    embed_ms: int | None = Field(
        ge=0,
        description="Time spent embedding the turn's knowledge searches, summed (a failed"
        " embedding included); null when the turn did not search, or was recorded before"
        " it was stored.",
        examples=[420],
    )
    search_ms: int | None = Field(
        ge=0,
        description="Time spent in the vector search of those searches, summed; null as"
        " `embed_ms`.",
        examples=[35],
    )


class CaseTurn(BaseModel):
    """One committed turn: the user's message, the copilot's reply and the trace."""

    turn: int = Field(ge=1, description="The turn's number in the case, from 1.", examples=[3])
    phase_before: Phase = Field(
        description="The phase the turn started in.", examples=["challenge"]
    )
    phase_after: Phase = Field(description="The phase it ended in.", examples=["analyse"])
    created_at: datetime = Field(
        description="When the turn was committed (UTC).", examples=["2026-11-12T09:31:05Z"]
    )
    user_message: CaseTurnMessage = Field(description="What the user sent.")
    reply: CaseTurnMessage = Field(description="What the copilot answered.")
    trace: CaseTrace = Field(description="The turn's metrics.")

    @classmethod
    def build(
        cls,
        stored: StoredTrace,
        user_message: Event,
        reply: Event,
        titles: dict[str, str | None],
        chunk_indexes: dict[UUID, tuple[str, int]],
    ) -> "CaseTurn":
        trace = stored.trace

        def chunk_index(chunk_id: UUID, doc_id: str) -> int | None:
            # Only where the trace says it was: a chunk id is unique, but check anyway.
            found = chunk_indexes.get(chunk_id)
            return found[1] if found is not None and found[0] == doc_id else None

        return cls(
            turn=stored.turn_no,
            phase_before=stored.phase_before,
            phase_after=stored.phase_after,
            created_at=_utc(stored.created_at),
            user_message=CaseTurnMessage.from_event(user_message),
            reply=CaseTurnMessage.from_event(reply),
            trace=CaseTrace(
                model=trace.model,
                prompts_version=trace.prompts_version,
                usage=LLMUsage.from_trace(trace),
                duration_ms=trace.duration_ms,
                capped=trace.capped,
                retrieval_error=trace.retrieval_error,
                tool_calls=[
                    CaseToolCall(
                        name=call.name,
                        ok=call.ok,
                        error_code=call.error_code,
                        target=call.target,
                        missing=list(call.missing),
                        argument_errors=list(call.argument_errors),
                        documents=list(call.documents),
                        query=call.query,
                    )
                    for call in trace.tool_calls
                ],
                retrieved=[
                    CaseRetrievedChunk(
                        chunk_id=chunk.chunk_id,
                        doc_id=chunk.doc_id,
                        document_title=titles.get(chunk.doc_id),
                        document_deleted=chunk.doc_id not in titles,
                        chunk_index=chunk_index(chunk.chunk_id, chunk.doc_id),
                        similarity=chunk.similarity,
                    )
                    for chunk in trace.retrieved
                ],
                calls=[
                    CaseModelCall(
                        phase=call.phase,
                        model=call.model,
                        provider=call.provider,
                        latency_ms=call.latency_ms,
                        attempts=call.attempts,
                        finish_reason=call.finish_reason,
                        prompt_tokens=call.prompt_tokens,
                        cached_tokens=call.cached_tokens,
                        completion_tokens=call.completion_tokens,
                        reasoning_tokens=call.reasoning_tokens,
                        cost=call.cost,
                        generation_id=call.generation_id,
                        tool_calls=call.tool_calls,
                    )
                    for call in trace.calls
                ],
                embed_ms=trace.embed_ms,
                search_ms=trace.search_ms,
            ),
        )


class CaseTurnPage(Page[CaseTurn]):
    """A page of a case's turns, oldest first."""

    total: int = Field(description="The case's committed turns.", examples=[4])

    @classmethod
    def from_turns(cls, turns: CaseTurns, *, limit: int, offset: int) -> "CaseTurnPage":
        return cls(
            items=[
                CaseTurn.build(
                    t.trace, t.user_message, t.reply, turns.document_titles, turns.chunk_indexes
                )
                for t in turns.turns
            ],
            total=turns.total,
            limit=limit,
            offset=offset,
        )
