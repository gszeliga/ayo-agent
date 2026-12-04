from pathlib import Path

import pytest

from ayo_copilot.cards.model import Term
from ayo_copilot.cards.parse import CardParseError, parse_ficha

FICHA = (Path(__file__).parents[1] / "fixtures" / "ficha_sellado.md").read_text(encoding="utf-8")


def test_reads_the_tables_of_sections_1_2_5_6_and_7() -> None:
    card = parse_ficha(FICHA)

    assert card.title == "PRO-014 Control de sellado"
    assert card.author == "Departamento de Calidad, planta de Burgos"
    assert card.source_year == "Procedimiento interno, 2025"
    assert card.doc_type == "Procedimiento"
    assert card.language == "Español"
    assert card.source_file == "PRO_014_sellado.md"  # docling's escapes undone
    assert card.card_date == "14/11/2026"
    assert card.topic == "Control del sellado de bolsas en envasado"
    assert card.phase == "Analizar causas y proponer contramedidas"
    assert card.level == "Intermedio"
    assert card.context == "Alimentación"
    assert card.retrieve_when == "Bolsas mal selladas, fugas o rechazo por sellado."
    assert card.apply_how == "Como estándar con el que comparar los datos del usuario."
    assert card.guide_questions == "¿Se hizo la comprobación de arranque? ¿Qué temperatura marcaba?"
    assert card.typical_errors == "Fiarse del display de temperatura."
    assert card.illustrative == "Los valores del ejemplo de registro."
    assert card.not_covered == "Las selladoras de la línea 5."
    assert card.outdated == "Específico de la planta de Burgos."
    assert card.restrictions == "Uso interno."
    assert card.confidential == "No"
    assert card.review_date == "20/11/2026"


def test_tags_are_split_trimmed_and_deduplicated() -> None:
    assert parse_ficha(FICHA).tags == ["sellado", "mordaza", "temperatura", "presión", "fugas"]


def test_reads_the_summary_and_the_parts_of_section_3() -> None:
    card = parse_ficha(FICHA)

    assert card.summary.startswith("Procedimiento que fija cómo comprobar el sellado")
    assert card.structure == [
        "Alcance: selladoras de las líneas 1 a 4.",
        # A line without a marker continues the item before it.
        "Comprobación de arranque: temperatura de mordaza, presión y tiempo de sellado,"
        " anotados en el registro del turno.",
        "Prueba de fugas: muestra de cinco bolsas por hora.",
    ]
    assert card.key_ideas == [
        "La temperatura de la mordaza se comprueba con termómetro de contacto, no con el display.",
        "Una bolsa con fuga detiene la línea hasta repetir la prueba.",
    ]


def test_vocabulary_takes_both_bold_styles_and_a_plain_colon() -> None:
    assert parse_ficha(FICHA).vocabulary == [
        Term(term="Mordaza", definition="pieza caliente que cierra la bolsa."),
        Term(
            term="Ventana de sellado",
            definition="rango de temperatura, presión y tiempo en el que el sellado es bueno.",
        ),
        Term(term="Prueba de fugas", definition="inmersión de la bolsa en agua para ver burbujas."),
    ]


def test_reads_section_4_as_a_list_of_reasons() -> None:
    assert parse_ficha(FICHA).importance == [
        "Da el estándar con el que comparar: sin él no se sabe si el sellado ha empeorado.",
        "Separa la comprobación de arranque de la prueba de fugas, que se confunden a menudo.",
    ]


def test_drops_names_and_the_templates_instructions() -> None:
    dumped = parse_ficha(FICHA).model_dump_json()

    assert "Lucía" not in dumped  # Responsable de la ficha
    assert "Andrés" not in dumped  # Revisado por
    assert "Una ficha por cada documento" not in dumped  # the introduction
    assert "Resume el contenido" not in dumped  # section 3's instruction
    assert "Explica qué aporta" not in dumped  # section 4's instruction


def test_placeholders_are_gaps_and_no_aplica_is_empty() -> None:
    card = parse_ficha(FICHA)

    assert card.card_version is None
    assert card.conversion_issues is None
    assert card.chatbot_test is None
    assert card.related is None  # "No aplica": answered, not a gap
    assert card.observations is None  # left blank
    assert card.unfilled == ["card_version", "conversion_issues", "chatbot_test"]


def test_placeholder_parts_are_gaps() -> None:
    blank_parts = FICHA.replace(
        FICHA[FICHA.index("1. Alcance") : FICHA.index("**Ideas clave:**")],
        "[Lista de apartados, pasos o secciones]\n\n",
    )

    card = parse_ficha(blank_parts)

    assert card.structure == []
    assert card.unfilled == ["card_version", "structure", "conversion_issues", "chatbot_test"]


def test_the_templates_first_heading_is_accepted_too() -> None:
    plain = FICHA.replace(
        "## Ficha de documento: Control de sellado (PRO\\_014\\_sellado.pdf)",
        "## Ficha de documento para la base de conocimiento del copiloto",
    )

    assert parse_ficha(plain).title == "PRO-014 Control de sellado"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: "# Otro documento\n\n" + t, "not a ficha"),
        (
            lambda t: t.replace("### 5. Cómo debe usarlo el chatbot", "### 5. Uso"),
            "unknown section",
        ),
        (lambda t: t.replace("### 7. Revisión", "Revisión"), "missing section '7. Revisión'"),
        (lambda t: t + "\n### 8. Anexos\n\nNada.\n", "unknown section 8"),
        (
            lambda t: t.replace("| Idioma original ", "| Idioma de origen"),
            "unknown label 'Idioma de origen' in section 1",
        ),
        (
            lambda t: t.replace("| Nivel de profundidad    ", "| Tema principal          "),
            "label 'Tema principal' appears twice in section 2",
        ),
        (
            lambda t: t.replace("**Ideas clave:**", "**Ejemplos:**"),
            "unknown part 'Ejemplos' in section 3",
        ),
        (
            lambda t: t.replace("PRO-014 Control de sellado", "[título exacto]"),
            "required field 'title' is empty",
        ),
        (
            lambda t: t.replace("Control del sellado de bolsas en envasado", "No aplica"),
            "required field 'topic' is empty",
        ),
    ],
)
def test_a_text_off_the_template_is_refused(change, message: str) -> None:
    with pytest.raises(CardParseError, match=message):
        parse_ficha(change(FICHA))


def test_the_error_never_carries_the_fichas_content() -> None:
    with pytest.raises(CardParseError) as raised:
        parse_ficha(FICHA.replace("PRO-014 Control de sellado", "[título exacto]"))

    assert "sellado" not in str(raised.value)
