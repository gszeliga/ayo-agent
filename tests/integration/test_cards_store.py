import logging
from pathlib import Path

import pytest
from psycopg_pool import ConnectionPool

from ayo_copilot.cards.parse import CARD_PARSER_VERSION, CardParseError
from ayo_copilot.cards.store import (
    Missing,
    put_card,
    read_card,
    read_card_fields,
    read_catalog,
    remove_card,
)
from ayo_copilot.db.repository import delete_document
from tests.integration.test_document_queries import add_document

pytestmark = pytest.mark.integration

FICHA = (Path(__file__).parents[1] / "fixtures" / "ficha_sellado.md").read_text(encoding="utf-8")
SOURCE_KEY = "Ficha - PRO-014.md"


def put(pool: ConnectionPool, doc_id: str, markdown: str = FICHA):
    return put_card(pool, doc_id, source_key=SOURCE_KEY, markdown=markdown)


def test_put_creates_then_replaces_the_documents_card(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md")

    first = put(db_pool, doc_id)
    second = put(db_pool, doc_id, FICHA.replace("Intermedio", "Avanzado"))

    assert first is not None and first.created
    assert first.card.doc_id == doc_id
    assert first.card.tenant == "acme"
    assert first.card.source_key == SOURCE_KEY
    assert first.card.markdown == FICHA
    assert first.card.fields["title"] == "PRO-014 Control de sellado"
    assert first.card.parser_version == CARD_PARSER_VERSION
    assert second is not None and not second.created
    assert second.card.fields["level"] == "Avanzado"
    assert second.card.content_sha256 != first.card.content_sha256
    assert second.card.updated_at > first.card.updated_at
    assert second.card.created_at == first.card.created_at


def test_the_same_ficha_again_changes_nothing(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md")
    first = put(db_pool, doc_id)

    again = put(db_pool, doc_id)

    assert first is not None and again is not None
    assert not again.created
    assert again.card.updated_at == first.card.updated_at


def test_put_on_an_unknown_document_stores_nothing(db_pool: ConnectionPool) -> None:
    assert put(db_pool, "upload-000000000000") is None
    with db_pool.connection() as conn:
        assert conn.execute("select count(*) from document_cards").fetchone() == (0,)


def test_a_ficha_off_the_template_stores_nothing(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md")
    put(db_pool, doc_id)

    with pytest.raises(CardParseError):
        put(db_pool, doc_id, FICHA.replace("### 7. Revisión", ""))

    card = read_card(db_pool, doc_id)
    assert not isinstance(card, Missing)
    assert card.markdown == FICHA


def test_read_tells_a_missing_document_from_a_missing_card(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md")

    assert read_card(db_pool, "upload-000000000000") is Missing.DOCUMENT
    assert read_card(db_pool, doc_id) is Missing.CARD
    put(db_pool, doc_id)
    card = read_card(db_pool, doc_id)
    assert not isinstance(card, Missing)
    assert card.fields["topic"] == "Control del sellado de bolsas en envasado"


def test_remove_deletes_the_card_and_keeps_the_document(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md")
    put(db_pool, doc_id)

    assert remove_card(db_pool, doc_id) is None
    assert remove_card(db_pool, doc_id) is Missing.CARD
    assert remove_card(db_pool, "upload-000000000000") is Missing.DOCUMENT
    assert read_card(db_pool, doc_id) is Missing.CARD


def test_the_card_stays_when_the_document_is_replaced_and_goes_with_it(
    db_pool: ConnectionPool,
) -> None:
    doc_id = add_document(db_pool, "pro-014.md")
    put(db_pool, doc_id)

    add_document(db_pool, "pro-014.md", title="PRO-014 (rev. 2)")  # an upload replacing it
    assert not isinstance(read_card(db_pool, doc_id), Missing)

    with db_pool.connection() as conn:
        delete_document(conn, doc_id)
    with db_pool.connection() as conn:
        assert conn.execute("select count(*) from document_cards").fetchone() == (0,)


def test_logs_carry_no_ficha_content(db_pool: ConnectionPool, caplog) -> None:
    doc_id = add_document(db_pool, "pro-014.md")
    caplog.set_level(logging.DEBUG)

    put(db_pool, doc_id)
    remove_card(db_pool, doc_id)

    assert doc_id in caplog.text
    for text in ("sellado", "Sellado", "mordaza", "Lucía", SOURCE_KEY):
        assert text not in caplog.text


def test_read_card_fields_returns_the_cards_of_the_documents_that_have_one(
    db_pool: ConnectionPool,
) -> None:
    with_card = add_document(db_pool, "pro-014.md")
    without = add_document(db_pool, "pro-015.md")
    put(db_pool, with_card)

    cards = read_card_fields(db_pool, [with_card, without, "upload-000000000000"])

    assert list(cards) == [with_card]
    assert cards[with_card].title == "PRO-014 Control de sellado"
    assert cards[with_card].apply_how == "Como estándar con el que comparar los datos del usuario."
    assert read_card_fields(db_pool, []) == {}


def test_read_card_fields_skips_a_card_that_no_longer_validates(
    db_pool: ConnectionPool, caplog
) -> None:
    good = add_document(db_pool, "pro-014.md")
    stale = add_document(db_pool, "pro-015.md")
    put(db_pool, good)
    put(db_pool, stale)
    with db_pool.connection() as conn:
        conn.execute(
            "update document_cards set fields = fields - 'title' || '{\"campo\": 1}'::jsonb,"
            " parser_version = 'old' where document_id = (select id from documents"
            " where doc_id = %s)",
            (stale,),
        )
    caplog.set_level(logging.DEBUG)

    cards = read_card_fields(db_pool, [good, stale])

    assert list(cards) == [good]
    assert f"card skipped doc_id={stale} parser=old" in caplog.text
    assert "sellado" not in caplog.text


def test_read_catalog_lists_the_tenants_cards_sorted_by_the_cards_title(
    db_pool: ConnectionPool, caplog
) -> None:
    zeta = add_document(db_pool, "zeta.md", tenant="acme", title="Zeta")
    alfa = add_document(db_pool, "alfa.md", tenant="ayo", title="alfa")
    other = add_document(db_pool, "otro.md", tenant="otro", title="Otro")
    stale = add_document(db_pool, "viejo.md", tenant="ayo", title="Viejo")
    add_document(db_pool, "sin-ficha.md", tenant="ayo", title="Sin ficha")
    for doc_id in (other, stale):
        put(db_pool, doc_id)
    # T29: sorted by the name the copilot gives (the card's title), not the stored title.
    put(db_pool, zeta, FICHA.replace("PRO-014 Control de sellado", "Arranque de línea"))
    put(db_pool, alfa, FICHA.replace("PRO-014 Control de sellado", "Bolsas: sellado"))
    with db_pool.connection() as conn:
        conn.execute(
            "update document_cards set fields = fields - 'title' where document_id ="
            " (select id from documents where doc_id = %s)",
            (stale,),
        )
    caplog.set_level(logging.DEBUG)

    catalog = read_catalog(db_pool, ["acme", "ayo"])

    assert [(e.doc_id, e.title, e.source_key) for e in catalog] == [
        (zeta, "Zeta", "zeta.md"),
        (alfa, "alfa", "alfa.md"),
    ]
    assert catalog[0].card.topic == "Control del sellado de bolsas en envasado"
    assert f"card skipped doc_id={stale}" in caplog.text
    assert read_catalog(db_pool, ["nadie"]) == []
