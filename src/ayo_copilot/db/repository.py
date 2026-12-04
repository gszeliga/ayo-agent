"""Hand-written SQL for documents and chunks.

Every function takes a connection and never commits: the caller owns the transaction, so
the document upsert and the chunk replacement can share one.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields
from datetime import datetime
from uuid import UUID

from pgvector import Vector
from psycopg import Connection, sql
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

# Sort keys the documents list accepts, prefixed with `-` for descending. Each one is a
# column name; only these ever reach the SQL text.
SORT_KEYS = ("updated_at", "created_at", "title", "chunk_count")
DEFAULT_SORT = "-updated_at"
# Status filters of the documents list (the statuses of `service.document_status`).
DOCUMENT_STATUSES = ("indexed", "outdated")

# A document is `indexed` when both its stored configs equal the current ones; anything
# else, a missing config included, is `outdated`. `coalesce` turns the null of a missing
# config into false, so `not` of it is a plain boolean. The one definition the status
# filter and the status counts share; it needs the `chunker` and `embedder` parameters.
INDEXED_CONDITION = (
    "coalesce(chunker_config = %(chunker)s and embedder_config = %(embedder)s, false)"
)


@dataclass(frozen=True)
class DocumentRecord:
    doc_id: str
    tenant: str
    source_key: str
    title: str | None
    markdown: str
    content_hash: str
    chunk_signature: str
    embed_signature: str
    chunk_count: int
    # The descriptors the signatures were built from; null on rows indexed before they
    # were stored, which the admin API reports as outdated.
    chunker_config: str | None
    embedder_config: str | None
    source_type: str = "upload"


@dataclass(frozen=True)
class ChunkRecord:
    index: int
    heading: str | None
    text: str
    embedding: Sequence[float]
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DocumentRow:
    """A stored document without its Markdown, as the admin API reads it."""

    id: UUID
    doc_id: str
    tenant: str
    source_type: str
    source_key: str
    title: str | None
    content_hash: str
    chunk_signature: str
    embed_signature: str
    chunk_count: int
    size_bytes: int | None
    chunker_config: str | None
    embedder_config: str | None
    created_at: datetime
    updated_at: datetime
    chunked_at: datetime | None
    embedded_at: datetime | None
    # Not a column: whether a card describes the document (`document_cards`).
    has_card: bool = False


# Works in a `select ... from documents` and in an `update documents ... returning`.
HAS_CARD = "exists (select 1 from document_cards c where c.document_id = documents.id)"
_DOCUMENT_COLUMNS = sql.SQL(", ").join(
    [
        *(sql.Identifier(f.name) for f in fields(DocumentRow) if f.name != "has_card"),
        sql.SQL(HAS_CARD + " as has_card"),
    ]
)


@dataclass(frozen=True)
class ChunkRow:
    """A stored chunk, as the admin API reads it. `embedding` is None unless requested."""

    chunk_index: int
    heading: str | None
    chunk_text: str
    char_count: int
    embedding: list[float] | None


@dataclass(frozen=True)
class TenantRow:
    """A tenant with stored documents, and how many documents and chunks it has."""

    tenant: str
    document_count: int
    chunk_count: int


@dataclass(frozen=True)
class DeletedRow:
    """A document removed by a bulk delete."""

    doc_id: str
    tenant: str
    chunk_count: int


@dataclass(frozen=True)
class StatusCounts:
    """How many stored documents the given configs would index the same way, and why the
    others are outdated (the buckets of `service.document_status`)."""

    total: int
    indexed: int
    unknown: int
    chunker_changed: int
    embedder_changed: int


@dataclass(frozen=True)
class SearchHit:
    """A chunk found by `search_chunks`, with what the search results show of its document."""

    chunk_id: UUID
    chunk_index: int
    heading: str | None
    chunk_text: str
    char_count: int
    doc_id: str
    title: str | None
    source_key: str
    tenant: str
    # The document's vectors come from another embedder config (or an unknown one).
    embedder_outdated: bool
    distance: float


def upsert_document(conn: Connection, document: DocumentRecord) -> UUID:
    """Insert the document, or update the row with the same tenant, source type and key.

    `size_bytes` is derived here from the Markdown, the same way migration 0002 backfills it.
    The upsert locks the row until the transaction ends, so a concurrent upload of the
    same document waits here and its chunk replacement runs after this one commits.
    """
    (document_id,) = conn.execute(
        """
        insert into documents (doc_id, tenant, source_type, source_key, title, markdown,
                               content_hash, chunk_signature, embed_signature,
                               chunk_count, size_bytes, chunker_config, embedder_config,
                               chunked_at, embedded_at)
        values (%(doc_id)s, %(tenant)s, %(source_type)s, %(source_key)s, %(title)s,
                %(markdown)s, %(content_hash)s, %(chunk_signature)s, %(embed_signature)s,
                %(chunk_count)s, octet_length(%(markdown)s), %(chunker_config)s,
                %(embedder_config)s, now(), now())
        on conflict (tenant, source_type, source_key) do update set
          title = excluded.title,
          markdown = excluded.markdown,
          content_hash = excluded.content_hash,
          chunk_signature = excluded.chunk_signature,
          embed_signature = excluded.embed_signature,
          chunk_count = excluded.chunk_count,
          size_bytes = excluded.size_bytes,
          chunker_config = excluded.chunker_config,
          embedder_config = excluded.embedder_config,
          chunked_at = excluded.chunked_at,
          embedded_at = excluded.embedded_at,
          updated_at = now()
        returning id
        """,
        {
            "doc_id": document.doc_id,
            "tenant": document.tenant,
            "source_type": document.source_type,
            "source_key": document.source_key,
            "title": document.title,
            "markdown": document.markdown,
            "content_hash": document.content_hash,
            "chunk_signature": document.chunk_signature,
            "embed_signature": document.embed_signature,
            "chunk_count": document.chunk_count,
            "chunker_config": document.chunker_config,
            "embedder_config": document.embedder_config,
        },
    ).fetchone()
    return document_id


def update_indexed_document(conn: Connection, document: DocumentRecord) -> UUID | None:
    """Write a reprocessed version of a stored document: its signatures, chunk count,
    configs and processing times, and nothing else (not the title, the Markdown or
    `updated_at`). Only while the stored content is still `document.content_hash`, and
    never inserts. Returns the row id, or None if no row matched (the document was deleted
    or its content replaced). Locks the row, like `upsert_document`.
    """
    row = conn.execute(
        """
        update documents set
          chunk_signature = %(chunk_signature)s,
          embed_signature = %(embed_signature)s,
          chunk_count = %(chunk_count)s,
          chunker_config = %(chunker_config)s,
          embedder_config = %(embedder_config)s,
          chunked_at = now(),
          embedded_at = now()
        where doc_id = %(doc_id)s and content_hash = %(content_hash)s
        returning id
        """,
        {
            "doc_id": document.doc_id,
            "content_hash": document.content_hash,
            "chunk_signature": document.chunk_signature,
            "embed_signature": document.embed_signature,
            "chunk_count": document.chunk_count,
            "chunker_config": document.chunker_config,
            "embedder_config": document.embedder_config,
        },
    ).fetchone()
    return row[0] if row is not None else None


def record_configs(
    conn: Connection, doc_id: str, embed_signature: str, chunker_config: str, embedder_config: str
) -> bool:
    """Store the configs of a document indexed before they were recorded. Only while its
    embed signature is still `embed_signature`: that equality is what proves the stored
    chunks were made with these configs. False if no row matched."""
    cursor = conn.execute(
        "update documents set chunker_config = %s, embedder_config = %s"
        " where doc_id = %s and embed_signature = %s",
        (chunker_config, embedder_config, doc_id, embed_signature),
    )
    return cursor.rowcount == 1


def get_embed_signature(conn: Connection, doc_id: str) -> str | None:
    """The stored embed signature of the document, or None if it doesn't exist yet."""
    row = conn.execute(
        "select embed_signature from documents where doc_id = %s", (doc_id,)
    ).fetchone()
    return row[0] if row else None


def replace_chunks(conn: Connection, document_id: UUID, chunks: Sequence[ChunkRecord]) -> None:
    """Delete the document's chunks and insert these ones.

    Call it after `upsert_document`, in the same transaction: that row lock is what keeps
    two replacements of the same document from interleaving.
    """
    conn.execute("delete from chunks where document_id = %s", (document_id,))
    if not chunks:
        return
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into chunks (document_id, chunk_index, heading, chunk_text, metadata,
                                embedding)
            values (%s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    document_id,
                    chunk.index,
                    chunk.heading,
                    chunk.text,
                    Jsonb(dict(chunk.metadata)),
                    Vector(list(chunk.embedding)),
                )
                for chunk in chunks
            ],
        )


def parse_sort(sort: str) -> tuple[str, bool]:
    """`"-title"` -> `("title", True)`: the column and whether it is descending.

    Raises ValueError for anything outside SORT_KEYS.
    """
    descending = sort.startswith("-")
    key = sort[1:] if descending else sort
    if key not in SORT_KEYS:
        raise ValueError(f"unknown sort key {sort!r}")
    return key, descending


def escape_like(text: str) -> str:
    """Escape `\\`, `%` and `_` so a LIKE pattern matches them literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_documents(
    conn: Connection,
    *,
    tenant: str | None = None,
    q: str | None = None,
    status: str | None = None,
    chunker_config: str | None = None,
    embedder_config: str | None = None,
    has_card: bool | None = None,
    sort: str = DEFAULT_SORT,
    limit: int,
    offset: int,
) -> tuple[list[DocumentRow], int]:
    """One page of documents and the total number matching the filters.

    `q` is a case-insensitive substring of the title or the source key. `status` keeps the
    documents `indexed` or `outdated` against the given configs (the current ones), which
    it then requires. `has_card` keeps the documents with (True) or without (False) a card.
    Ordering always
    ends with `id`, so rows never repeat or vanish across pages. The page and the count are
    two statements: run them in a repeatable-read transaction for a consistent pair.
    """
    column, descending = parse_sort(sort)
    conditions: list[sql.Composable] = []
    params: dict[str, object] = {"limit": limit, "offset": offset}
    if tenant is not None:
        conditions.append(sql.SQL("tenant = %(tenant)s"))
        params["tenant"] = tenant
    if q:
        conditions.append(
            sql.SQL(
                "(title ilike %(pattern)s escape '\\' or source_key ilike %(pattern)s escape '\\')"
            )
        )
        params["pattern"] = f"%{escape_like(q)}%"
    if status is not None:
        if status not in DOCUMENT_STATUSES:
            raise ValueError(f"unknown status: {status!r}")
        if chunker_config is None or embedder_config is None:
            raise ValueError("a status filter needs the current chunker and embedder configs")
        indexed = sql.SQL(INDEXED_CONDITION)
        conditions.append(indexed if status == "indexed" else sql.SQL("not ") + indexed)
        params["chunker"] = chunker_config
        params["embedder"] = embedder_config
    if has_card is not None:
        conditions.append(sql.SQL(HAS_CARD if has_card else "not " + HAS_CARD))
    where = sql.SQL(" where ") + sql.SQL(" and ").join(conditions) if conditions else sql.SQL("")
    order = sql.SQL("{} {}, id").format(
        sql.Identifier(column), sql.SQL("desc" if descending else "asc")
    )

    with conn.cursor(row_factory=class_row(DocumentRow)) as cur:
        rows = cur.execute(
            sql.SQL(
                "select {} from documents{} order by {} limit %(limit)s offset %(offset)s"
            ).format(_DOCUMENT_COLUMNS, where, order),
            params,
        ).fetchall()
    (total,) = conn.execute(
        sql.SQL("select count(*) from documents{}").format(where), params
    ).fetchone()
    return rows, total


def get_document(conn: Connection, doc_id: str) -> DocumentRow | None:
    with conn.cursor(row_factory=class_row(DocumentRow)) as cur:
        return cur.execute(
            sql.SQL("select {} from documents where doc_id = %s").format(_DOCUMENT_COLUMNS),
            (doc_id,),
        ).fetchone()


def rename_document(conn: Connection, doc_id: str, title: str) -> DocumentRow | None:
    """Set the title; `updated_at` moves only if the title changes, so renaming to the same
    title is a no-op. Nothing else is touched. None if there is no such document."""
    with conn.cursor(row_factory=class_row(DocumentRow)) as cur:
        return cur.execute(
            sql.SQL(
                "update documents set title = %(title)s,"
                " updated_at = case when title is distinct from %(title)s then now()"
                " else updated_at end"
                " where doc_id = %(doc_id)s returning {}"
            ).format(_DOCUMENT_COLUMNS),
            {"title": title, "doc_id": doc_id},
        ).fetchone()


def delete_document(conn: Connection, doc_id: str) -> tuple[str, int] | None:
    """Delete the document; its chunks go by cascade. Its tenant and `chunk_count`, or None
    if there is no such document."""
    return conn.execute(
        "delete from documents where doc_id = %s returning tenant, chunk_count", (doc_id,)
    ).fetchone()


def delete_documents(conn: Connection, doc_ids: Sequence[str]) -> list[DeletedRow]:
    """Delete the documents with these ids, in one statement; chunks go by cascade. Ids
    with no document are skipped. The rows are locked in `doc_id` order first, so two
    overlapping bulk deletes wait for each other instead of deadlocking."""
    with conn.cursor(row_factory=class_row(DeletedRow)) as cur:
        return cur.execute(
            "delete from documents where id in ("
            " select id from documents where doc_id = any(%s) order by doc_id for update"
            ") returning doc_id, tenant, chunk_count",
            (list(doc_ids),),
        ).fetchall()


def get_chunk_count(conn: Connection, doc_id: str) -> tuple[UUID, int] | None:
    """The document's row id and `chunk_count`; None if there is no such document."""
    return conn.execute(
        "select id, chunk_count from documents where doc_id = %s", (doc_id,)
    ).fetchone()


def list_chunks(
    conn: Connection,
    document_id: UUID,
    *,
    limit: int,
    offset: int,
    include_embedding: bool = False,
) -> list[ChunkRow]:
    """One page of a document's chunks by `chunk_index`, which is unique per document, so
    the order is stable without a tiebreaker. Vectors are read only when asked for."""
    embedding = sql.SQL("embedding" if include_embedding else "null")
    rows = conn.execute(
        sql.SQL(
            "select chunk_index, heading, chunk_text, char_length(chunk_text), {} from chunks"
            " where document_id = %s order by chunk_index limit %s offset %s"
        ).format(embedding),
        (document_id, limit, offset),
    ).fetchall()
    return [
        ChunkRow(index, heading, text, chars, vector.to_list() if vector is not None else None)
        for index, heading, text, chars, vector in rows
    ]


def get_markdown(conn: Connection, doc_id: str) -> str | None:
    """The stored Markdown; the only read of that column, as `DocumentRow` leaves it out."""
    row = conn.execute("select markdown from documents where doc_id = %s", (doc_id,)).fetchone()
    return row[0] if row is not None else None


def tenant_summaries(conn: Connection) -> list[TenantRow]:
    """Every tenant with at least one document, ordered by tenant. Chunks are the sum of the
    stored `chunk_count`, the number each document reports."""
    with conn.cursor(row_factory=class_row(TenantRow)) as cur:
        return cur.execute(
            "select tenant, count(*) as document_count,"
            " coalesce(sum(chunk_count), 0)::int as chunk_count"
            " from documents group by tenant order by tenant"
        ).fetchall()


def document_status_counts(
    conn: Connection, *, chunker_config: str, embedder_config: str
) -> StatusCounts:
    """Documents per status bucket against the given configs, with the precedence of
    `service.document_status`: a missing config is `unknown`, then the chunker wins."""
    with conn.cursor(row_factory=class_row(StatusCounts)) as cur:
        row = cur.execute(
            "select count(*)::int as total,"
            f" count(*) filter (where {INDEXED_CONDITION})::int as indexed,"
            " count(*) filter (where chunker_config is null"
            "  or embedder_config is null)::int as unknown,"
            " count(*) filter (where embedder_config is not null"
            "  and chunker_config <> %(chunker)s)::int as chunker_changed,"
            " count(*) filter (where chunker_config = %(chunker)s"
            "  and embedder_config <> %(embedder)s)::int as embedder_changed"
            " from documents",
            {"chunker": chunker_config, "embedder": embedder_config},
        ).fetchone()
    assert row is not None  # an aggregate without group by always returns one row
    return row


def _search_filters(
    *, tenants: Sequence[str] | None, doc_ids: Sequence[str] | None
) -> list[sql.Composable]:
    filters: list[sql.Composable] = []
    if tenants is not None:
        filters.append(sql.SQL("d.tenant = any(%(tenants)s)"))
    if doc_ids is not None:
        filters.append(sql.SQL("d.doc_id = any(%(doc_ids)s)"))
    return filters


def _where(filters: Sequence[sql.Composable]) -> sql.Composable:
    if not filters:
        return sql.SQL("")
    return sql.SQL(" where ") + sql.SQL(" and ").join(filters)


def search_chunks(
    conn: Connection,
    *,
    embedding: Sequence[float],
    embedder_config: str,
    limit: int,
    tenants: Sequence[str] | None = None,
    doc_ids: Sequence[str] | None = None,
    include_outdated: bool = False,
) -> list[SearchHit]:
    """The `limit` chunks nearest to `embedding` by cosine distance, nearest first, ties
    broken by chunk id. `tenants` and `doc_ids` (None: no filter) restrict the documents.

    Documents embedded with another `embedder_config`, or an unknown (null) one, live in
    another vector space: they are left out unless `include_outdated`, and then flagged.

    Exact search (ADR 0002): the materialized CTE computes the distance of every chunk that
    passes the filters, so the HNSW index is never used. An index scan applies the filters
    after finding its nearest candidates and can return fewer rows than `limit`, or miss
    the nearest ones, even with pgvector's iterative scans.
    """
    filters = _search_filters(tenants=tenants, doc_ids=doc_ids)
    if not include_outdated:
        filters.append(sql.SQL("d.embedder_config = %(embedder)s"))
    query = sql.SQL(
        "with scored as materialized ("
        " select c.id, c.embedding <=> %(query)s as distance"
        " from chunks c join documents d on d.id = c.document_id{}"
        "), nearest as ("
        " select id, distance from scored order by distance, id limit %(limit)s"
        ")"
        " select c.id as chunk_id, c.chunk_index, c.heading, c.chunk_text,"
        " char_length(c.chunk_text) as char_count, d.doc_id, d.title, d.source_key, d.tenant,"
        " d.embedder_config is distinct from %(embedder)s as embedder_outdated, n.distance"
        " from nearest n join chunks c on c.id = n.id join documents d on d.id = c.document_id"
        " order by n.distance, n.id"
    ).format(_where(filters))
    params = {
        "query": Vector(list(embedding)),
        "embedder": embedder_config,
        "tenants": list(tenants) if tenants is not None else None,
        "doc_ids": list(doc_ids) if doc_ids is not None else None,
        "limit": limit,
    }
    with conn.cursor(row_factory=class_row(SearchHit)) as cur:
        return cur.execute(query, params).fetchall()


def count_embedder_mismatches(
    conn: Connection,
    *,
    embedder_config: str,
    tenants: Sequence[str] | None = None,
    doc_ids: Sequence[str] | None = None,
) -> int:
    """Documents matching the search filters whose vectors `search_chunks` leaves out by
    default: embedded with another `embedder_config`, or an unknown one."""
    filters = [
        *_search_filters(tenants=tenants, doc_ids=doc_ids),
        sql.SQL("d.embedder_config is distinct from %(embedder)s"),
    ]
    row = conn.execute(
        sql.SQL("select count(*)::int from documents d{}").format(_where(filters)),
        {
            "embedder": embedder_config,
            "tenants": list(tenants) if tenants is not None else None,
            "doc_ids": list(doc_ids) if doc_ids is not None else None,
        },
    ).fetchone()
    assert row is not None  # an aggregate without group by always returns one row
    return row[0]


def embedding_dimensions(conn: Connection) -> int | None:
    """The `n` of the `chunks.embedding vector(n)` column; None if the table is missing."""
    row = conn.execute(
        "select atttypmod from pg_attribute"
        " where attrelid = to_regclass('chunks') and attname = 'embedding' and not attisdropped"
    ).fetchone()
    return row[0] if row else None
