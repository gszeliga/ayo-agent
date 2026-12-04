"""Read a ficha (docling's Markdown of AYO's Word template) into `CardFields`.

Strict about the template's shape, so a changed template shows at upload instead of
silently losing fields: a missing or unknown section, an unknown table label, an unknown
part of section 3, a repeated label, or an empty required field (`REQUIRED_FIELDS`) is a
`CardParseError` naming it. Lenient about content: a row left out is an empty field.

Kept: every field of `template.SECTIONS`, but the rows whose field is None (people's
names). Dropped: the text before section 1 (the template's introduction) and the
instruction paragraph opening sections 3 and 4. Values: "No aplica" is empty; the
template's `[…]` placeholder is empty and listed in `unfilled`.

Bump `CARD_PARSER_VERSION` when what a ficha parses to changes: stored cards keep the
version they were read with, so they can be read again from their Markdown.
"""

import re
from collections.abc import Iterator

from ayo_copilot.cards.model import CardFields, Term
from ayo_copilot.cards.template import (
    CARD_HEADING,
    CONTENTS_PARTS,
    HEADER_LABELS,
    REQUIRED_FIELDS,
    SECTIONS,
    Section,
)

CARD_PARSER_VERSION = "1"

_SECTION_HEADING = re.compile(r"^###\s+(\d+)\.\s*(.*?)\s*$")
# docling escapes Markdown characters in text ("03\_Problem\_Solving").
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>])")
_PLACEHOLDER = re.compile(r"^\[[^\[\]]*\]$")
_NOT_APPLICABLE = re.compile(r"^no aplica\.?$", re.IGNORECASE)
_SEPARATOR_ROW = re.compile(r"^\|[\s|:-]*\|$")
_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")
# A part's opening line: "**Ideas clave:**" or "**Ideas clave**:".
_PART_LABEL = re.compile(r"^\*\*(.+?):?\*\*:?$")
# A vocabulary entry: "**Term:** definition" or "**Term**: definition".
_BOLD_TERM = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$")


class CardParseError(ValueError):
    """The text is not a ficha on the template; the message says where (no content)."""


def parse_ficha(markdown: str) -> CardFields:
    """The card of `markdown`, or `CardParseError`."""
    text = _ESCAPE.sub(r"\1", markdown)
    sections = _split_sections(text)
    values: dict[str, object] = {}
    unfilled: list[str] = []
    for spec in SECTIONS:
        body = sections[spec.number]
        if spec.rows:
            _read_table(spec, body, values, unfilled)
        elif spec.number == 3:
            _read_contents(spec, body, values, unfilled)
        else:
            values["importance"] = _items(_paragraphs(body, spec), "importance", unfilled)
    for name in REQUIRED_FIELDS:
        if not values.get(name):
            raise CardParseError(f"required field {name!r} is empty")
    return CardFields(**values, unfilled=_in_template_order(unfilled))  # type: ignore[arg-type]


def _split_sections(text: str) -> dict[int, list[str]]:
    lines = text.split("\n")
    first = next((line.strip() for line in lines if line.strip()), "")
    if not first.lstrip("#").strip().startswith(CARD_HEADING) or not first.startswith("#"):
        raise CardParseError(f"not a ficha: the first heading must start with {CARD_HEADING!r}")
    expected = {spec.number: spec for spec in SECTIONS}
    sections: dict[int, list[str]] = {}
    current: list[str] | None = None
    for line in lines:
        match = _SECTION_HEADING.match(line.strip())
        if match is None:
            if current is not None:
                current.append(line)
            continue
        number, title = int(match.group(1)), match.group(2)
        spec = expected.get(number)
        if spec is None or _norm(title) != _norm(spec.title):
            raise CardParseError(f"unknown section {number}. {title!r}")
        if number in sections:
            raise CardParseError(f"section {number} appears twice")
        current = sections[number] = []
    missing = [f"{n}. {expected[n].title}" for n in expected if n not in sections]
    if missing:
        raise CardParseError(f"missing section {missing[0]!r}")
    return sections


def _read_table(
    spec: Section, body: list[str], values: dict[str, object], unfilled: list[str]
) -> None:
    fields = {_norm(row.label): row.field for row in spec.rows}
    seen: set[str] = set()
    for line in body:
        line = line.strip()
        if not line.startswith("|") or _SEPARATOR_ROW.match(line):
            continue
        cells = line.strip("|").split("|")
        label, value = cells[0].strip(), "|".join(cells[1:]).strip()
        if label in HEADER_LABELS:
            continue
        key = _norm(label)
        if key not in fields:
            raise CardParseError(f"unknown label {label!r} in section {spec.number}")
        if key in seen:
            raise CardParseError(f"label {label!r} appears twice in section {spec.number}")
        seen.add(key)
        field = fields[key]
        if field is None:
            continue  # a person's name: not kept
        cleaned = _value(value, field, unfilled)
        values[field] = _tags(cleaned) if field == "tags" else cleaned


def _read_contents(
    spec: Section, body: list[str], values: dict[str, object], unfilled: list[str]
) -> None:
    parts = {_norm(label): field for label, field in CONTENTS_PARTS}
    current = "summary"
    blocks: dict[str, list[str]] = {"summary": []}
    for paragraph in _paragraphs(body, spec):
        label = _PART_LABEL.match(paragraph)
        if label is not None and "\n" not in paragraph:
            key = _norm(label.group(1))
            if key not in parts:
                raise CardParseError(f"unknown part {label.group(1)!r} in section 3")
            current = parts[key]
            blocks[current] = []
            continue
        blocks[current].append(paragraph)
    values["summary"] = _value("\n\n".join(blocks["summary"]), "summary", unfilled)
    values["structure"] = _items(blocks.get("structure", []), "structure", unfilled)
    values["key_ideas"] = _items(blocks.get("key_ideas", []), "key_ideas", unfilled)
    values["vocabulary"] = [
        _term(item) for item in _items(blocks.get("vocabulary", []), "vocabulary", unfilled)
    ]


def _paragraphs(body: list[str], spec: Section) -> list[str]:
    """The section's blank-line separated paragraphs, without the template's instruction."""
    paragraphs = [p.strip() for p in "\n".join(body).split("\n\n") if p.strip()]
    if spec.instruction is not None:
        paragraphs = [p for p in paragraphs if not p.startswith(spec.instruction)]
    return paragraphs


def _items(paragraphs: list[str], field: str, unfilled: list[str]) -> list[str]:
    """List items (`-`, `*`, `1.`): a line without a marker continues the item before it;
    a paragraph without any marker is one item. A placeholder alone is a gap."""
    if len(paragraphs) == 1 and _PLACEHOLDER.match(paragraphs[0]):
        unfilled.append(field)
        return []
    items: list[str] = []
    for paragraph in paragraphs:
        items.extend(_paragraph_items(paragraph))
    return [item for item in items if item and not _NOT_APPLICABLE.match(item)]


def _paragraph_items(paragraph: str) -> Iterator[str]:
    current: str | None = None
    for line in paragraph.split("\n"):
        match = _LIST_ITEM.match(line)
        if match is not None:
            if current is not None:
                yield current
            current = match.group(1).strip()
        elif current is None:
            current = line.strip()
        else:
            current = f"{current} {line.strip()}".strip()
    if current is not None:
        yield current


def _term(item: str) -> Term:
    match = _BOLD_TERM.match(item)
    if match is not None:
        term, definition = match.group(1), match.group(2)
    elif ":" in item:
        term, definition = item.split(":", 1)
    else:
        term, definition = item, ""
    return Term(term=term.strip().rstrip(":").strip(), definition=definition.lstrip(":").strip())


def _value(value: str, field: str, unfilled: list[str]) -> str | None:
    value = value.strip()
    if not value or _NOT_APPLICABLE.match(value):
        return None
    if _PLACEHOLDER.match(value):
        unfilled.append(field)
        return None
    return value


def _tags(value: str | None) -> list[str]:
    if value is None:
        return []
    tags: list[str] = []
    for tag in re.split(r"[,;]", value):
        tag = tag.strip().rstrip(".").strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def _in_template_order(fields: list[str]) -> list[str]:
    order = [name for name in CardFields.model_fields if name != "unfilled"]
    return sorted(set(fields), key=order.index)


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()
