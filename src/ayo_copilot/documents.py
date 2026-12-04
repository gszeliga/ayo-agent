"""Admin operations on stored documents. These functions own the transactions; the SQL
lives in `db/repository.py`."""

from psycopg_pool import ConnectionPool

from ayo_copilot.config import Settings
from ayo_copilot.db import repository
from ayo_copilot.db.repository import (
    ChunkRow,
    DeletedRow,
    DocumentRow,
    StatusCounts,
    TenantRow,
)
from ayo_copilot.ingestion.service import current_configs


def read_document_page(
    pool: ConnectionPool,
    settings: Settings,
    *,
    tenant: str | None = None,
    q: str | None = None,
    status: str | None = None,
    has_card: bool | None = None,
    sort: str = repository.DEFAULT_SORT,
    limit: int,
    offset: int,
) -> tuple[list[DocumentRow], int]:
    """One page of documents and the total matching the filters; `status` is judged
    against the configs the current settings index with.

    Repeatable read: the page and the count are two statements, and under read committed
    an upload between them could make `total` disagree with the items.
    """
    with pool.connection() as conn, conn.transaction():
        conn.execute("set transaction isolation level repeatable read, read only")
        chunker_config, embedder_config = current_configs(settings)
        return repository.list_documents(
            conn,
            tenant=tenant,
            q=q,
            status=status,
            chunker_config=chunker_config,
            embedder_config=embedder_config,
            has_card=has_card,
            sort=sort,
            limit=limit,
            offset=offset,
        )


def read_document(pool: ConnectionPool, doc_id: str) -> DocumentRow | None:
    with pool.connection() as conn:
        return repository.get_document(conn, doc_id)


def read_chunk_page(
    pool: ConnectionPool, doc_id: str, *, limit: int, offset: int, include_embedding: bool
) -> tuple[list[ChunkRow], int] | None:
    """One page of the document's chunks and their total; None if there is no such document.

    The total is `documents.chunk_count`, which every write keeps in step with the chunks.
    Repeatable read, so a re-upload between the two statements can't split the pair.
    """
    with pool.connection() as conn, conn.transaction():
        conn.execute("set transaction isolation level repeatable read, read only")
        found = repository.get_chunk_count(conn, doc_id)
        if found is None:
            return None
        document_id, total = found
        chunks = repository.list_chunks(
            conn, document_id, limit=limit, offset=offset, include_embedding=include_embedding
        )
        return chunks, total


def read_markdown(pool: ConnectionPool, doc_id: str) -> str | None:
    with pool.connection() as conn:
        return repository.get_markdown(conn, doc_id)


def rename_document(pool: ConnectionPool, doc_id: str, title: str) -> DocumentRow | None:
    with pool.connection() as conn, conn.transaction():
        return repository.rename_document(conn, doc_id, title)


def delete_document(pool: ConnectionPool, doc_id: str) -> tuple[str, int] | None:
    """The deleted document's tenant and chunk count; None if there was no such document."""
    with pool.connection() as conn, conn.transaction():
        return repository.delete_document(conn, doc_id)


def delete_documents(pool: ConnectionPool, doc_ids: list[str]) -> list[DeletedRow]:
    """Delete these documents in one transaction, all or none; ids with no document are
    skipped. The deleted ones come back in the order of `doc_ids`."""
    with pool.connection() as conn, conn.transaction():
        rows = repository.delete_documents(conn, doc_ids)
    position = {doc_id: i for i, doc_id in enumerate(doc_ids)}
    return sorted(rows, key=lambda row: position[row.doc_id])


def read_tenants(pool: ConnectionPool) -> list[TenantRow]:
    with pool.connection() as conn:
        return repository.tenant_summaries(conn)


def read_status_counts(pool: ConnectionPool, settings: Settings) -> StatusCounts:
    """Documents per status against the configs the current settings index with."""
    chunker_config, embedder_config = current_configs(settings)
    with pool.connection() as conn:
        return repository.document_status_counts(
            conn, chunker_config=chunker_config, embedder_config=embedder_config
        )
