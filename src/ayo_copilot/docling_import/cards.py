"""Which document each ficha describes (`--cards`): pure logic, no network, no docling.

A ficha is matched to a document of the tenant by, in order:
1. `--card-map`: a JSON object from the ficha's file name without extension to the
   document's `source_key`, or to null to skip that ficha on purpose;
2. its file name: the "Ficha de documento_" / "Ficha - " prefix (the dash may be an en
   dash) dropped, case ignored, then a document extension left in the name ("Plantilla
   QK.pdf"), then `.md` added.
Names compare case-insensitively, after Unicode NFC (file systems differ on accents).

The documents are the tenant's (listed by the API) plus the ones this run uploads. A ficha
matching nothing, or a document matched by two fichas, is a failure; two fichas with the
same text are both skipped, since nothing says which one is right, unless the map skips
all but one.
"""

import hashlib
import json
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

# Casefolded; "\u2013" is the en dash some fichas' names have ("Ficha \u2013 8D Training").
CARD_PREFIXES = (
    "ficha de documento_",
    "ficha de documento ",
    "ficha \u2013 ",
    "ficha - ",
    "ficha_",
)
# Extensions an author leaves in a ficha's name: the original document's.
DOCUMENT_EXTENSIONS = (".pdf", ".docx", ".pptx", ".xlsx", ".doc", ".ppt", ".xls", ".md")
MARKDOWN_SUFFIX = ".md"


class CardMapError(Exception):
    """The `--card-map` file cannot be used; the message says why."""


@dataclass(frozen=True)
class Listed:
    """A document of the tenant: its id and its name."""

    doc_id: str
    source_key: str


class Outcome(StrEnum):
    MATCHED = "matched"
    SKIPPED_MAP = "skipped_map"  # null in --card-map
    SKIPPED_SAME_TEXT = "skipped_same_text"  # identical to another ficha
    UNMATCHED = "unmatched"  # no document of that name
    SHARED = "shared"  # another ficha matched the same document


@dataclass(frozen=True)
class CardMatch:
    """One ficha (its Markdown file) and what matching made of it."""

    ficha: Path
    outcome: Outcome
    document: Listed | None = None
    # How it was matched ("map" or "name"), or the name looked for when unmatched.
    via: str | None = None
    # The other fichas involved (same text, same document).
    others: tuple[Path, ...] = ()


def looks_like_ficha(path: Path) -> bool:
    return _key(path.name).startswith("ficha")


def card_name(stem: str) -> str | None:
    """The document's file name a ficha's name points to; None without a ficha prefix."""
    lowered = _key(stem)
    prefix = next((p for p in CARD_PREFIXES if lowered.startswith(p)), None)
    if prefix is None:
        return None
    name = stem[len(prefix) :].strip()
    for extension in DOCUMENT_EXTENSIONS:
        if _key(name).endswith(extension):
            name = name[: -len(extension)].rstrip()
            break
    return name + MARKDOWN_SUFFIX if name else None


def load_card_map(path: Path) -> dict[str, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise CardMapError(f"cannot read {path} ({type(error).__name__})") from None
    except (ValueError, UnicodeDecodeError) as error:
        raise CardMapError(f"{path} is not valid JSON ({error})") from None
    if not isinstance(data, dict) or not all(
        isinstance(value, str | None) for value in data.values()
    ):
        raise CardMapError(
            f"{path} must be a JSON object from a ficha's file name (without extension)"
            " to a document's source_key, or to null to skip the ficha"
        )
    return {unicodedata.normalize("NFC", key): value for key, value in data.items()}


def unused_map_keys(card_map: Mapping[str, str | None], fichas: Sequence[Path]) -> list[str]:
    """Keys of the map that name no ficha of the run: a typo, or a ficha since renamed."""
    stems = {_key(ficha.stem) for ficha in fichas}
    return sorted(key for key in card_map if _key(key) not in stems)


def same_text_groups(texts: Mapping[Path, str]) -> list[tuple[Path, ...]]:
    """Groups of fichas whose Markdown is identical, each sorted, in path order."""
    by_hash: dict[str, list[Path]] = {}
    for path, text in sorted(texts.items()):
        by_hash.setdefault(hashlib.sha256(text.encode("utf-8")).hexdigest(), []).append(path)
    return [tuple(group) for group in by_hash.values() if len(group) > 1]


def match_cards(
    fichas: Sequence[Path],
    documents: Sequence[Listed],
    card_map: Mapping[str, str | None],
    same_text: Sequence[tuple[Path, ...]] = (),
) -> list[CardMatch]:
    """What each ficha (a Markdown file; its stem is the ficha's name) matches, in order."""
    by_name: dict[str, list[Listed]] = {}
    for document in documents:
        by_name.setdefault(_key(document.source_key), []).append(document)
    mapped = {_key(key): value for key, value in card_map.items()}
    # A twin skipped by the map no longer counts: skipping one of the pair resolves it.
    twins: dict[Path, tuple[Path, ...]] = {}
    for group in same_text:
        left = tuple(p for p in group if mapped.get(_key(p.stem), "") is not None)
        if len(left) > 1:
            twins.update({path: left for path in left})

    matches: list[CardMatch] = []
    for ficha in fichas:
        stem = _key(ficha.stem)
        if stem in mapped and mapped[stem] is None:
            matches.append(CardMatch(ficha, Outcome.SKIPPED_MAP, via="map"))
            continue
        if ficha in twins:
            others = tuple(p for p in twins[ficha] if p != ficha)
            matches.append(CardMatch(ficha, Outcome.SKIPPED_SAME_TEXT, others=others))
            continue
        name, via = (mapped[stem], "map") if stem in mapped else (card_name(ficha.stem), "name")
        found = _find(name, by_name) if name is not None else None
        if found is None:
            looked_for = name or "(the name has no ficha prefix: add it to --card-map)"
            matches.append(CardMatch(ficha, Outcome.UNMATCHED, via=looked_for))
        else:
            matches.append(CardMatch(ficha, Outcome.MATCHED, document=found, via=via))

    # A document gets one card: two fichas for it both fail, rather than one replacing the other.
    claims: dict[str, list[Path]] = {}
    for match in matches:
        if match.document is not None:
            claims.setdefault(match.document.doc_id, []).append(match.ficha)
    return [
        CardMatch(
            m.ficha,
            Outcome.SHARED,
            document=m.document,
            others=tuple(p for p in claims[m.document.doc_id] if p != m.ficha),
        )
        if m.document is not None and len(claims[m.document.doc_id]) > 1
        else m
        for m in matches
    ]


def _find(name: str, by_name: Mapping[str, list[Listed]]) -> Listed | None:
    candidates = by_name.get(_key(name), [])
    exact = [c for c in candidates if unicodedata.normalize("NFC", c.source_key) == name]
    if len(exact) == 1:
        return exact[0]
    return candidates[0] if len(candidates) == 1 else None


def _key(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()
