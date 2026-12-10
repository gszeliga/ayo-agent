"""Which retrieved chunks reach the model: variety across documents, no junk.

The engine asks the search for a larger pool (`pool_size`) and keeps the first `top_k`
chunks that pass two rules, in the search's order:
- at most `max_per_document` chunks from one document, so one long document cannot fill
  every slot;
- no low-content chunk (`is_low_content`): converted slide decks leave tables of contents,
  number grids and image placeholders that sit close to many queries.

The admin search (`POST /admin/search`) does not go through this: it shows the raw ranking.
The rules read chunk text but never log it.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import replace

from ayo_copilot.config import MAX_SEARCH_TOP_K
from ayo_copilot.search import SearchResult

# The pool asked of the search, per chunk kept.
POOL_FACTOR = 4
# Fewer letters than this (after dropping image placeholders): too little to be useful.
MIN_LETTERS = 40
# Letters under this share of the characters (spaces aside): a grid of numbers or symbols.
MIN_LETTER_SHARE = 0.5

_IMAGE_PLACEHOLDER = re.compile(r"<!--\s*image\s*-->", re.IGNORECASE)
# A table of contents' dot leader: "Manufacturing problems ........ 12".
_DOT_LEADER = re.compile(r"(?:\.\s?){6,}|…{2,}")


def pool_size(top_k: int) -> int:
    """How many results to ask the search for, to still have `top_k` after the rules."""
    return min(top_k * POOL_FACTOR, MAX_SEARCH_TOP_K)


def per_document_limit(top_k: int, max_per_document: int, documents: int) -> int:
    """The chunks one document may give. A search narrowed to `documents` catalog documents
    (R7) shares `top_k` among them (5 for one, 3 each for two, 2 each for three); an open
    search keeps R1's `max_per_document`."""
    if documents <= 0:
        return max_per_document
    return math.ceil(top_k / documents)


def is_low_content(text: str) -> bool:
    """A chunk with too little prose to help: few letters, mostly digits or symbols, or a
    table of contents."""
    text = _IMAGE_PLACEHOLDER.sub(" ", text)
    if _DOT_LEADER.search(text):
        return True
    letters = sum(char.isalpha() for char in text)
    if letters < MIN_LETTERS:
        return True
    visible = sum(not char.isspace() for char in text)
    return letters / visible < MIN_LETTER_SHARE


def select_chunks(
    results: Sequence[SearchResult], *, top_k: int, max_per_document: int
) -> tuple[SearchResult, ...]:
    """The first `top_k` results that pass both rules, in order, ranked again from 1.
    Fewer when the pool runs out."""
    kept: list[SearchResult] = []
    per_document: dict[str, int] = {}
    for result in results:
        if len(kept) == top_k:
            break
        doc_id = result.hit.doc_id
        if per_document.get(doc_id, 0) >= max_per_document:
            continue
        if is_low_content(result.hit.chunk_text):
            continue
        per_document[doc_id] = per_document.get(doc_id, 0) + 1
        kept.append(replace(result, rank=len(kept) + 1))
    return tuple(kept)
