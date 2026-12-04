"""`template.md` (AYO's blank template through docling) and `template.SECTIONS` (what the
parser reads) must describe the same template."""

import re

import pytest

from ayo_copilot.cards.model import CardFields
from ayo_copilot.cards.parse import CardParseError, parse_ficha
from ayo_copilot.cards.template import CONTENTS_PARTS, HEADER_LABELS, SECTIONS, load_template

TEMPLATE = load_template()

# What a consultant writes in place of each prose placeholder.
PROSE = {
    "[Resumen de qué trata el documento]": "Resumen del documento.",
    "[Lista de apartados, pasos o secciones, en el orden en que aparecen]": "1. Apartado",
    "[Entre 3 y 7 ideas]": "- Idea",
    "[Términos y su significado breve]": "- **Término:** significado.",
    "[Entre 3 y 7 razones, cada una en una o dos frases]": "1. Razón",
}


def filled(template: str) -> str:
    for placeholder, text in PROSE.items():
        assert placeholder in template, placeholder
        template = template.replace(placeholder, text)
    # Every table cell left: a value.
    return re.sub(r"\[[^\[\]\n]*\]", "valor", template)


def test_the_template_has_exactly_the_sections_the_parser_reads() -> None:
    headings = re.findall(r"^### (\d+)\. (.+)$", TEMPLATE, flags=re.MULTILINE)

    assert [(int(n), t) for n, t in headings] == [(s.number, s.title) for s in SECTIONS]


@pytest.mark.parametrize("section", [s for s in SECTIONS if s.rows], ids=lambda s: s.title)
def test_each_table_has_exactly_the_parsers_labels(section) -> None:
    body = TEMPLATE.split(f"### {section.number}. ")[1].split("\n### ")[0]
    labels = [
        line.strip("|").split("|")[0].strip()
        for line in body.splitlines()
        if line.startswith("|") and not set(line) <= set("|-: ")
    ]

    assert labels[0] in HEADER_LABELS
    assert labels[1:] == [row.label for row in section.rows]


def test_section_3_has_the_parsers_parts() -> None:
    for label, _ in CONTENTS_PARTS:
        assert f"**{label}:**" in TEMPLATE


def test_the_blank_template_is_not_a_card() -> None:
    with pytest.raises(CardParseError, match="required field 'title' is empty"):
        parse_ficha(TEMPLATE)


def test_a_filled_template_sets_every_field() -> None:
    card = parse_ficha(filled(TEMPLATE))

    empty = [name for name, value in card if value in (None, []) and name != "unfilled"]
    assert empty == []
    assert card.unfilled == []
    # Every field the template fills exists on the model, and the reverse.
    from_template = {row.field for s in SECTIONS for row in s.rows if row.field}
    from_parts = {"summary", "importance"} | {field for _, field in CONTENTS_PARTS}
    assert from_template | from_parts | {"unfilled"} == set(CardFields.model_fields)
