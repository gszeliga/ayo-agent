"""Which retrieved chunks reach the model: the per-document cap and the junk rule."""

from uuid import uuid4

import pytest

from ayo_copilot.config import MAX_SEARCH_TOP_K
from ayo_copilot.conversation.retrieval import (
    POOL_FACTOR,
    is_low_content,
    per_document_limit,
    pool_size,
    select_chunks,
)
from ayo_copilot.db.repository import SearchHit
from ayo_copilot.search import SearchResult

PROSE = (
    "Para analizar paradas cortas, registra cada parada con su causa y su duración durante"
    " varios turnos y ordénalas con un Pareto antes de buscar la causa raíz."
)


def result(doc: str, text: str = PROSE, rank: int = 1) -> SearchResult:
    hit = SearchHit(
        chunk_id=uuid4(),
        chunk_index=0,
        heading=None,
        chunk_text=text,
        char_count=len(text),
        doc_id=doc * 64,
        title=None,
        source_key=f"{doc}.md",
        tenant="ayo",
        embedder_outdated=False,
        distance=0.3,
    )
    return SearchResult(rank=rank, similarity=0.7, hit=hit)


@pytest.mark.parametrize(
    "text",
    [
        # Shapes seen in the knowledge base (made-up text).
        "| 5.2 | Problemas del proceso de fabricación ................................ | 14 |",
        "1 seg 0,05d 1 seg 0,05d 1 seg 0,05d 1seg 24d 3 seg 0,1d 2 seg 0,07d 1 seg 0,05d 4 seg",
        "<!-- image --> <!-- image --> | Plan de acciones | 4 |",
        "| Campo | A rellenar | |------------|------------|------------|------------|-----------|",
        "Resumen …… 3",
        "",
    ],
)
def test_low_content_chunks(text: str) -> None:
    assert is_low_content(text)


@pytest.mark.parametrize(
    "text",
    [
        PROSE,
        "Causas posibles documentadas en un diagrama de Ishikawa por categorías.",
        "<!-- image --> El OEE multiplica disponibilidad, rendimiento y calidad del equipo.",
        "Disponibilidad del turno de tarde: 34 %, con 5,5 h de paro por una avería en la prensa.",
    ],
)
def test_prose_is_kept(text: str) -> None:
    assert not is_low_content(text)


def test_pool_size_is_a_multiple_capped_by_the_search_limit() -> None:
    assert pool_size(5) == 5 * POOL_FACTOR
    assert pool_size(MAX_SEARCH_TOP_K) == MAX_SEARCH_TOP_K


def test_at_most_max_per_document_in_order_and_ranked_again() -> None:
    pool = [result("a", rank=1), result("a", rank=2), result("a", rank=3), result("b", rank=4)]

    kept = select_chunks(pool, top_k=3, max_per_document=2)

    assert [r.hit.chunk_id for r in kept] == [
        pool[0].hit.chunk_id,
        pool[1].hit.chunk_id,
        pool[3].hit.chunk_id,
    ]
    assert [r.rank for r in kept] == [1, 2, 3]


def test_junk_is_skipped_and_fewer_come_back_when_the_pool_runs_out() -> None:
    pool = [result("a", "1 2 3 4 5 6 7 8 9 10"), result("b"), result("b"), result("b")]

    kept = select_chunks(pool, top_k=5, max_per_document=2)

    assert [r.hit.doc_id for r in kept] == ["b" * 64, "b" * 64]


def test_stops_at_top_k() -> None:
    pool = [result(doc) for doc in "abcdefg"]

    assert len(select_chunks(pool, top_k=3, max_per_document=2)) == 3


@pytest.mark.parametrize(
    ("top_k", "documents", "expected"),
    [(5, 0, 2), (5, 1, 5), (5, 2, 3), (5, 3, 2), (8, 3, 3), (1, 3, 1)],
)
def test_a_narrowed_search_shares_its_chunks_among_its_documents(
    top_k: int, documents: int, expected: int
) -> None:
    # R7: an open search keeps R1's limit (2 here); a narrowed one splits top_k.
    assert per_document_limit(top_k, 2, documents) == expected
