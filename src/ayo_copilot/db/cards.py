"""Hand-written SQL for document cards. Functions take a connection and never commit."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import class_row
from psycopg.types.json import Jsonb


@dataclass(frozen=True)
class CardRecord:
    """A card to store: the ficha's Markdown and what the parser read from it."""

    source_key: str
    markdown: str = field(repr=False)
    fields: dict[str, Any] = field(repr=False)
    parser_version: str
    content_sha256: str


@dataclass(frozen=True)
class StoredCard:
    """A stored card, with its document's public id and tenant."""

    doc_id: str
    tenant: str
    source_key: str
    markdown: str = field(repr=False)
    fields: dict[str, Any] = field(repr=False)
    parser_version: str
    content_sha256: str
    created_at: datetime
    updated_at: datetime


_STORED_COLUMNS = (
    "d.doc_id, d.tenant, c.source_key, c.markdown, c.fields, c.parser_version,"
    " c.content_sha256, c.created_at, c.updated_at"
)


def lock_document(conn: Connection, doc_id: str) -> UUID | None:
    """The document's row id, locked against deletion until the transaction ends (`for key
    share`: uploads and renames may still proceed); None if there is no such document."""
    row = conn.execute(
        "select id from documents where doc_id = %s for key share", (doc_id,)
    ).fetchone()
    return None if row is None else row[0]


def upsert_card(conn: Connection, document_id: UUID, card: CardRecord) -> bool:
    """Insert or replace the document's card; True if it was created. `updated_at` moves
    only when something changed, so storing the same card again is a no-op."""
    row = conn.execute(
        "insert into document_cards"
        " (document_id, source_key, markdown, fields, parser_version, content_sha256)"
        " values (%(document_id)s, %(source_key)s, %(markdown)s, %(fields)s,"
        " %(parser_version)s, %(content_sha256)s)"
        " on conflict (document_id) do update set"
        " source_key = excluded.source_key, markdown = excluded.markdown,"
        " fields = excluded.fields, parser_version = excluded.parser_version,"
        " content_sha256 = excluded.content_sha256,"
        " updated_at = case when (document_cards.source_key, document_cards.content_sha256,"
        " document_cards.parser_version) is distinct from"
        " (excluded.source_key, excluded.content_sha256, excluded.parser_version)"
        " then now() else document_cards.updated_at end"
        " returning (xmax = 0) as created",
        {
            "document_id": document_id,
            "source_key": card.source_key,
            "markdown": card.markdown,
            "fields": Jsonb(card.fields),
            "parser_version": card.parser_version,
            "content_sha256": card.content_sha256,
        },
    ).fetchone()
    assert row is not None
    return bool(row[0])


def get_card(conn: Connection, doc_id: str) -> StoredCard | None:
    with conn.cursor(row_factory=class_row(StoredCard)) as cur:
        return cur.execute(
            f"select {_STORED_COLUMNS} from document_cards c"
            " join documents d on d.id = c.document_id where d.doc_id = %s",
            (doc_id,),
        ).fetchone()


@dataclass(frozen=True)
class CardFieldsRow:
    """A card's parsed fields, for the copilot's reference block (F2)."""

    doc_id: str
    fields: dict[str, Any] = field(repr=False)
    parser_version: str


def card_fields_for(conn: Connection, doc_ids: Sequence[str]) -> list[CardFieldsRow]:
    """The cards of these documents (by public `doc_id`); documents without one are left
    out."""
    with conn.cursor(row_factory=class_row(CardFieldsRow)) as cur:
        return cur.execute(
            "select d.doc_id, c.fields, c.parser_version from document_cards c"
            " join documents d on d.id = c.document_id where d.doc_id = any(%s)",
            (list(doc_ids),),
        ).fetchall()


@dataclass(frozen=True)
class CatalogRow:
    """A card with its document's title and file, for the copilot's catalog (F3)."""

    doc_id: str
    title: str | None
    source_key: str
    fields: dict[str, Any] = field(repr=False)
    parser_version: str


def catalog_rows(conn: Connection, tenants: Sequence[str]) -> list[CatalogRow]:
    """Every card of these tenants' documents, in no particular order."""
    with conn.cursor(row_factory=class_row(CatalogRow)) as cur:
        return cur.execute(
            "select d.doc_id, d.title, d.source_key, c.fields, c.parser_version"
            " from document_cards c join documents d on d.id = c.document_id"
            " where d.tenant = any(%s)",
            (list(tenants),),
        ).fetchall()


def document_exists(conn: Connection, doc_id: str) -> bool:
    return (
        conn.execute("select 1 from documents where doc_id = %s", (doc_id,)).fetchone() is not None
    )


def delete_card(conn: Connection, doc_id: str) -> bool:
    """True if the document had a card, now deleted."""
    row = conn.execute(
        "delete from document_cards c using documents d"
        " where d.id = c.document_id and d.doc_id = %s returning c.document_id",
        (doc_id,),
    ).fetchone()
    return row is not None
