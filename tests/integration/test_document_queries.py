from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from psycopg_pool import ConnectionPool

from ayo_copilot.db.repository import (
    SORT_KEYS,
    DocumentRecord,
    DocumentRow,
    document_status_counts,
    get_document,
    get_markdown,
    list_documents,
    rename_document,
    upsert_document,
)
from ayo_copilot.ingestion.signatures import make_doc_id

pytestmark = pytest.mark.integration

BASE_TIME = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


def add_document(
    pool: ConnectionPool,
    source_key: str,
    *,
    tenant: str = "acme",
    title: str | None = None,
    chunk_count: int = 1,
    minutes: int = 0,
    chunker_config: str | None = "chunker-1",
    embedder_config: str | None = "embedder-1",
) -> str:
    """Insert a document whose created_at and updated_at are BASE_TIME + `minutes`."""
    doc_id = make_doc_id(tenant, source_key)
    record = DocumentRecord(
        doc_id=doc_id,
        tenant=tenant,
        source_key=source_key,
        title=title if title is not None else source_key,
        markdown=f"# {source_key}\n\nTexto del procedimiento.\n",
        content_hash=f"hash-{source_key}",
        chunk_signature="chunk-1",
        embed_signature="embed-1",
        chunk_count=chunk_count,
        chunker_config=chunker_config,
        embedder_config=embedder_config,
    )
    stamp = BASE_TIME + timedelta(minutes=minutes)
    with pool.connection() as conn, conn.transaction():
        upsert_document(conn, record)
        conn.execute(
            "update documents set created_at = %s, updated_at = %s where doc_id = %s",
            (stamp, stamp, doc_id),
        )
    return doc_id


def page(pool: ConnectionPool, limit: int = 100, offset: int = 0, **filters) -> tuple[list, int]:
    with pool.connection() as conn:
        rows, total = list_documents(conn, limit=limit, offset=offset, **filters)
    return [row.source_key for row in rows], total


def test_lists_newest_update_first_by_default(db_pool: ConnectionPool) -> None:
    add_document(db_pool, "a.md", minutes=1)
    add_document(db_pool, "b.md", minutes=3)
    add_document(db_pool, "c.md", minutes=2)

    assert page(db_pool) == (["b.md", "c.md", "a.md"], 3)


def test_filters_by_tenant(db_pool: ConnectionPool) -> None:
    add_document(db_pool, "a.md", tenant="acme")
    add_document(db_pool, "b.md", tenant="beta")

    assert page(db_pool, tenant="beta") == (["b.md"], 1)
    assert page(db_pool, tenant="nadie") == ([], 0)


def test_q_matches_title_or_source_key_ignoring_case(db_pool: ConnectionPool) -> None:
    add_document(db_pool, "pro-014.md", title="Control de SELLADO", minutes=2)
    add_document(db_pool, "sellado-linea-2.md", title="Línea 2", minutes=1)
    add_document(db_pool, "pro-020.md", title="Limpieza de tolvas")

    assert page(db_pool, q="sellado") == (["pro-014.md", "sellado-linea-2.md"], 2)


@pytest.mark.parametrize(
    ("q", "expected"),
    [("50%", ["50%-carga.md"]), ("pro_", ["pro_014.md"]), ("a\\b", ["a\\b.md"])],
)
def test_q_treats_like_wildcards_literally(
    db_pool: ConnectionPool, q: str, expected: list[str]
) -> None:
    for source_key in ("50%-carga.md", "500-carga.md", "pro_014.md", "pro-014.md", "a\\b.md"):
        add_document(db_pool, source_key, title="Procedimiento")

    assert page(db_pool, q=q) == (expected, 1)


def test_filters_combine_and_total_counts_all_matches(db_pool: ConnectionPool) -> None:
    for i in range(3):
        add_document(db_pool, f"sellado-{i}.md", minutes=i)
    add_document(db_pool, "sellado-beta.md", tenant="beta")
    add_document(db_pool, "tolvas.md")

    assert page(db_pool, limit=1, tenant="acme", q="sellado") == (["sellado-2.md"], 3)


CURRENT = {"chunker_config": "chunker-1", "embedder_config": "embedder-1"}


def add_documents_in_every_status(pool: ConnectionPool) -> None:
    """Newest first: two indexed, then one per outdated reason (`both` is chunker_changed)."""
    configs = {
        "indexed-1.md": ("chunker-1", "embedder-1"),
        "indexed-2.md": ("chunker-1", "embedder-1"),
        "chunker.md": ("chunker-0", "embedder-1"),
        "embedder.md": ("chunker-1", "embedder-0"),
        "both.md": ("chunker-0", "embedder-0"),
        "no-chunker.md": (None, "embedder-1"),
        "no-embedder.md": ("chunker-1", None),
        "none.md": (None, None),
    }
    for minutes, (source_key, (chunker, embedder)) in enumerate(reversed(configs.items())):
        add_document(
            pool, source_key, minutes=minutes, chunker_config=chunker, embedder_config=embedder
        )


def test_status_filter_splits_indexed_from_every_kind_of_outdated(
    db_pool: ConnectionPool,
) -> None:
    add_documents_in_every_status(db_pool)

    assert page(db_pool, status="indexed", **CURRENT) == (["indexed-1.md", "indexed-2.md"], 2)
    assert page(db_pool, status="outdated", **CURRENT) == (
        ["chunker.md", "embedder.md", "both.md", "no-chunker.md", "no-embedder.md", "none.md"],
        6,
    )
    assert page(db_pool, **CURRENT)[1] == page(db_pool)[1] == 8


def test_status_filter_totals_match_the_status_counts(db_pool: ConnectionPool) -> None:
    add_documents_in_every_status(db_pool)

    with db_pool.connection() as conn:
        counts = document_status_counts(
            conn, chunker_config="chunker-1", embedder_config="embedder-1"
        )

    outdated = counts.unknown + counts.chunker_changed + counts.embedder_changed
    assert page(db_pool, status="indexed", **CURRENT)[1] == counts.indexed
    assert (
        page(db_pool, status="outdated", **CURRENT)[1] == outdated == counts.total - counts.indexed
    )


def test_status_filter_is_judged_against_the_given_configs(db_pool: ConnectionPool) -> None:
    add_document(db_pool, "a.md")

    other = {"chunker_config": "chunker-2", "embedder_config": "embedder-1"}
    assert page(db_pool, status="indexed", **other) == ([], 0)
    assert page(db_pool, status="outdated", **other) == (["a.md"], 1)


def test_status_filter_combines_with_tenant_q_and_paging(db_pool: ConnectionPool) -> None:
    for i in range(3):
        add_document(db_pool, f"sellado-{i}.md", minutes=i, chunker_config="chunker-0")
    add_document(db_pool, "sellado-ok.md", minutes=5)
    add_document(db_pool, "sellado-beta.md", tenant="beta", chunker_config="chunker-0")
    add_document(db_pool, "tolvas.md", chunker_config="chunker-0")

    assert page(
        db_pool, limit=1, offset=1, tenant="acme", q="sellado", status="outdated", **CURRENT
    ) == (
        ["sellado-1.md"],
        3,
    )


@pytest.mark.parametrize(
    ("status", "configs", "message"),
    [
        ("stale", CURRENT, "unknown status"),
        ("outdated", {}, "needs the current chunker and embedder configs"),
        ("indexed", {"chunker_config": "chunker-1"}, "needs the current"),
    ],
)
def test_status_filter_rejects_bad_input(
    db_pool: ConnectionPool, status: str, configs: dict[str, str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        page(db_pool, status=status, **configs)


@pytest.mark.parametrize("key", SORT_KEYS)
def test_sorts_by_every_key_in_both_directions(db_pool: ConnectionPool, key: str) -> None:
    # Each document is first, middle or last on every key at once.
    add_document(db_pool, "uno.md", title="Alfa", chunk_count=1, minutes=1)
    add_document(db_pool, "dos.md", title="Beta", chunk_count=2, minutes=2)
    add_document(db_pool, "tres.md", title="Gamma", chunk_count=3, minutes=3)

    assert page(db_pool, sort=key)[0] == ["uno.md", "dos.md", "tres.md"]
    assert page(db_pool, sort=f"-{key}")[0] == ["tres.md", "dos.md", "uno.md"]


@pytest.mark.parametrize("sort", ["-updated_at", "title", "-chunk_count"])
def test_ties_page_through_every_row_exactly_once(db_pool: ConnectionPool, sort: str) -> None:
    for i in range(5):
        add_document(db_pool, f"doc-{i}.md", title="Mismo título", chunk_count=4)

    full, total = page(db_pool, sort=sort)
    one_by_one = [page(db_pool, limit=1, offset=i, sort=sort)[0][0] for i in range(total)]

    assert total == 5
    assert one_by_one == full
    assert sorted(full) == [f"doc-{i}.md" for i in range(5)]


def test_offset_past_the_end_returns_no_items_but_the_real_total(db_pool: ConnectionPool) -> None:
    add_document(db_pool, "a.md", minutes=1)
    add_document(db_pool, "b.md", minutes=2)

    assert page(db_pool, limit=10, offset=5) == ([], 2)
    assert page(db_pool, limit=1, offset=1)[0] == ["a.md"]


def test_unknown_sort_is_rejected(db_pool: ConnectionPool) -> None:
    with pytest.raises(ValueError, match="unknown sort key"):
        page(db_pool, sort="markdown")


def test_get_document_returns_every_column_but_the_markdown(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md", title="Control de sellado", chunk_count=7)

    with db_pool.connection() as conn:
        row = get_document(conn, doc_id)
        markdown = conn.execute("select markdown from documents").fetchone()[0]

    assert isinstance(row, DocumentRow)
    assert (row.doc_id, row.tenant, row.source_type, row.source_key, row.title) == (
        doc_id,
        "acme",
        "upload",
        "pro-014.md",
        "Control de sellado",
    )
    assert (row.content_hash, row.chunk_signature, row.embed_signature) == (
        "hash-pro-014.md",
        "chunk-1",
        "embed-1",
    )
    assert (row.chunk_count, row.size_bytes) == (7, len(markdown.encode()))
    assert (row.chunker_config, row.embedder_config) == ("chunker-1", "embedder-1")
    assert row.created_at == row.updated_at == BASE_TIME
    assert row.chunked_at is not None and row.embedded_at is not None
    assert not hasattr(row, "markdown")


def test_get_document_returns_none_for_an_unknown_doc_id(db_pool: ConnectionPool) -> None:
    with db_pool.connection() as conn:
        assert get_document(conn, "upload-000000000000") is None


def test_get_markdown_returns_the_stored_text(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md")
    add_document(db_pool, "otro.md")

    with db_pool.connection() as conn:
        assert get_markdown(conn, doc_id) == "# pro-014.md\n\nTexto del procedimiento.\n"
        assert get_markdown(conn, "upload-000000000000") is None


def test_rename_changes_only_the_title_and_updated_at(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md", title="Control de sellado", chunk_count=7)
    with db_pool.connection() as conn:
        before = get_document(conn, doc_id)
        markdown_before = get_markdown(conn, doc_id)

    with db_pool.connection() as conn:
        renamed = rename_document(conn, doc_id, "Control de sellado (rev. 3)")
        stored = get_document(conn, doc_id)
        markdown_after = get_markdown(conn, doc_id)

    assert renamed == stored
    assert renamed.title == "Control de sellado (rev. 3)"
    assert renamed.updated_at > BASE_TIME
    assert replace(renamed, title=before.title, updated_at=before.updated_at) == before
    assert markdown_after == markdown_before


def test_rename_to_the_same_title_changes_nothing(db_pool: ConnectionPool) -> None:
    doc_id = add_document(db_pool, "pro-014.md", title="Control de sellado")
    with db_pool.connection() as conn:
        before = get_document(conn, doc_id)

    with db_pool.connection() as conn:
        renamed = rename_document(conn, doc_id, "Control de sellado")

    assert renamed == before
    assert renamed.updated_at == BASE_TIME


def test_rename_returns_none_for_an_unknown_doc_id(db_pool: ConnectionPool) -> None:
    add_document(db_pool, "pro-014.md")

    with db_pool.connection() as conn:
        assert rename_document(conn, "upload-000000000000", "Nuevo") is None


def test_has_card_in_rows_and_as_a_filter(db_pool: ConnectionPool) -> None:
    with_card = add_document(db_pool, "con-ficha.md", minutes=1)
    without = add_document(db_pool, "sin-ficha.md")
    add_document(db_pool, "otro-tenant.md", tenant="beta")
    with db_pool.connection() as conn, conn.transaction():
        conn.execute(
            "insert into document_cards"
            " (document_id, source_key, markdown, fields, parser_version, content_sha256)"
            " select id, 'Ficha - con-ficha.md', '## Ficha', '{}', '1', 'x'"
            " from documents where doc_id = %s",
            (with_card,),
        )

    with db_pool.connection() as conn:

        def ids(**filters: object) -> tuple[list[str], int]:
            rows, total = list_documents(conn, tenant="acme", limit=10, offset=0, **filters)
            return [row.doc_id for row in rows], total

        assert ids() == ([with_card, without], 2)
        assert ids(has_card=True) == ([with_card], 1)
        assert ids(has_card=False) == ([without], 1)
        assert [r.has_card for r in list_documents(conn, limit=10, offset=0)[0]] == [
            True,
            False,
            False,
        ]
        detail = get_document(conn, with_card)
        renamed = rename_document(conn, with_card, "Con ficha")
        assert detail is not None and detail.has_card
        assert renamed is not None and renamed.has_card
        other = get_document(conn, without)
        assert other is not None and not other.has_card
