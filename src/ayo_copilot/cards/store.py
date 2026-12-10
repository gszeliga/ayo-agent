"""Card operations for the admin API and the copilot, each in its own transaction; the SQL
is in `db/cards.py`. The ficha is parsed before any transaction opens.

Logs carry `doc_id`, tenant, sizes and the parser version: never the ficha's text.
"""

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from ayo_copilot.cards.model import CardFields
from ayo_copilot.cards.parse import CARD_PARSER_VERSION, parse_ficha
from ayo_copilot.db import cards as db
from ayo_copilot.db.cards import CardRecord, StoredCard

logger = logging.getLogger(__name__)


class Missing(Enum):
    """What a read or a delete did not find."""

    DOCUMENT = "document"
    CARD = "card"


@dataclass(frozen=True)
class PutResult:
    card: StoredCard
    created: bool


def put_card(
    pool: ConnectionPool, doc_id: str, *, source_key: str, markdown: str
) -> PutResult | None:
    """Parse the ficha and store it as the document's card, replacing any; None if there is
    no such document. Raises `CardParseError` (nothing stored) when it is not a ficha."""
    fields = parse_ficha(markdown)
    record = CardRecord(
        source_key=source_key,
        markdown=markdown,
        fields=fields.model_dump(mode="json"),
        parser_version=CARD_PARSER_VERSION,
        content_sha256=hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
    )
    with pool.connection() as conn, conn.transaction():
        document_id = db.lock_document(conn, doc_id)
        if document_id is None:
            return None
        created = db.upsert_card(conn, document_id, record)
        stored = db.get_card(conn, doc_id)
    assert stored is not None
    logger.info(
        "card %s doc_id=%s tenant=%s bytes=%d parser=%s unfilled=%d",
        "created" if created else "stored",
        doc_id,
        stored.tenant,
        len(record.markdown.encode("utf-8")),
        CARD_PARSER_VERSION,
        len(fields.unfilled),
    )
    return PutResult(card=stored, created=created)


def read_card(pool: ConnectionPool, doc_id: str) -> StoredCard | Missing:
    with pool.connection() as conn, conn.transaction():
        conn.execute("set transaction isolation level repeatable read, read only")
        card = db.get_card(conn, doc_id)
        if card is not None:
            return card
        return Missing.CARD if db.document_exists(conn, doc_id) else Missing.DOCUMENT


def remove_card(pool: ConnectionPool, doc_id: str) -> Missing | None:
    """Delete the document's card; None when deleted, else what was missing."""
    with pool.connection() as conn, conn.transaction():
        if db.delete_card(conn, doc_id):
            logger.info("card deleted doc_id=%s", doc_id)
            return None
        return Missing.CARD if db.document_exists(conn, doc_id) else Missing.DOCUMENT


@dataclass(frozen=True)
class CatalogEntry:
    """A document with a card, as the copilot's catalog lists it (F3)."""

    doc_id: str
    title: str | None
    source_key: str
    card: CardFields


def read_catalog(pool: ConnectionPool, tenants: Sequence[str]) -> list[CatalogEntry]:
    """Every document of these tenants that has a card, sorted by the name the copilot
    gives it (the card's title, else the stored title, else the file name), then `doc_id`:
    the same cards always give the same order, so the prompt part stays cacheable. A card
    that no longer validates is left out, with a warning."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("set transaction isolation level repeatable read, read only")
        rows = db.catalog_rows(conn, tenants)
    entries = []
    for row in rows:
        card = _validated(row.doc_id, row.fields, row.parser_version)
        if card is not None:
            entries.append(CatalogEntry(row.doc_id, row.title, row.source_key, card))
    return sorted(
        entries,
        key=lambda e: ((e.card.title.strip() or e.title or e.source_key).casefold(), e.doc_id),
    )


def _validated(doc_id: str, fields: dict[str, Any], parser_version: str) -> CardFields | None:
    try:
        return CardFields.model_validate(fields)
    except ValidationError:
        logger.warning(
            "card skipped doc_id=%s parser=%s: its fields do not validate", doc_id, parser_version
        )
        return None


def read_card_fields(pool: ConnectionPool, doc_ids: Sequence[str]) -> dict[str, CardFields]:
    """The parsed fields of these documents' cards, by `doc_id` (F2: the copilot's reference
    block). A card whose stored fields no longer validate (an older parser) is left out,
    with a warning naming the document."""
    if not doc_ids:
        return {}
    with pool.connection() as conn, conn.transaction():
        conn.execute("set transaction isolation level repeatable read, read only")
        rows = db.card_fields_for(conn, doc_ids)
    cards: dict[str, CardFields] = {}
    for row in rows:
        card = _validated(row.doc_id, row.fields, row.parser_version)
        if card is not None:
            cards[row.doc_id] = card
    return cards
