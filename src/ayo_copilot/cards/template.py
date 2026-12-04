"""The ficha template, as data: its sections, table rows and the field each one fills.

AYO writes a "ficha" (a document card) per document, in Word, on its template
(`Plantilla_Ficha_Documento`); docling turns it into Markdown. `template.md` is that
template through docling, blank. The parser (`parse.py`) reads a filled one with this
definition, and `tests/unit/test_cards_template.py` checks that `template.md` has exactly
these sections and labels, so the two cannot drift apart.

Field names are English (code, API); labels and titles are the template's, in Spanish.
A row whose field is None is read but not kept: people's names.
"""

from dataclasses import dataclass
from importlib.resources import files

# The first heading of every ficha starts with this (some add ": <document> (<file>)").
CARD_HEADING = "Ficha de documento"


@dataclass(frozen=True)
class Row:
    """A table row: the template's label and the field it fills (None: dropped)."""

    label: str
    field: str | None


@dataclass(frozen=True)
class Section:
    """A `### <number>. <title>` section: a table of rows, or prose when it has none."""

    number: int
    title: str
    rows: tuple[Row, ...] = ()
    # The template's instruction paragraph opening a prose section (not content).
    instruction: str | None = None


SECTIONS: tuple[Section, ...] = (
    Section(
        1,
        "Datos básicos",
        (
            Row("Título del documento", "title"),
            Row("Autor / organización", "author"),
            Row("Fuente y año", "source_year"),
            Row("Tipo de documento", "doc_type"),
            Row("Idioma original", "language"),
            Row("Archivo en la base de conocimiento", "source_file"),
            Row("Responsable de la ficha", None),
            Row("Fecha de la ficha", "card_date"),
            Row("Versión", "card_version"),
        ),
    ),
    Section(
        2,
        "Clasificación (etiquetas para el RAG)",
        (
            Row("Tema principal", "topic"),
            Row("Etiquetas (5 a 8)", "tags"),
            Row("Fase de resolución de problemas a la que ayuda", "phase"),
            Row("Nivel de profundidad", "level"),
            Row("Sector o contexto de planta", "context"),
        ),
    ),
    Section(3, "Qué contiene", instruction="Resume el contenido en pocas líneas"),
    Section(
        4,
        "Por qué es importante (visión de consultor experto)",
        instruction="Explica qué aporta este documento",
    ),
    Section(
        5,
        "Cómo debe usarlo el chatbot",
        (
            Row("¿En qué situaciones debe recuperar este documento?", "retrieve_when"),
            Row("¿Cómo debe aplicarlo en la conversación?", "apply_how"),
            Row("Preguntas guía que puede hacer al usuario", "guide_questions"),
            Row("Errores típicos que debe detectar y señalar", "typical_errors"),
            Row("¿Con qué otros documentos de la base se complementa?", "related"),
        ),
    ),
    Section(
        6,
        "Límites y precauciones",
        (
            Row(
                "¿Qué partes son ilustrativas y no deben usarse como datos reales?", "illustrative"
            ),
            Row("¿Qué no cubre el documento?", "not_covered"),
            Row("¿Está desactualizado o es específico de un contexto?", "outdated"),
            Row("¿Hay problemas en la conversión a markdown?", "conversion_issues"),
            Row("¿Hay restricciones de uso o derechos de autor?", "restrictions"),
            Row("¿Contiene datos confidenciales?", "confidential"),
        ),
    ),
    Section(
        7,
        "Revisión",
        (
            Row("Revisado por", None),
            Row("Fecha de revisión", "review_date"),
            Row("Prueba con el chatbot realizada", "chatbot_test"),
            Row("Observaciones", "observations"),
        ),
    ),
)

# Section 3's parts after its summary, each opened by a bold label line ("**Ideas clave:**").
CONTENTS_PARTS: tuple[tuple[str, str], ...] = (
    ("Estructura o apartados principales", "structure"),
    ("Ideas clave", "key_ideas"),
    ("Vocabulario propio que el chatbot debe usar", "vocabulary"),
)
# A table's header row: the first column's label in the template.
HEADER_LABELS = frozenset({"Campo", "Pregunta"})
# Fields a card cannot do without.
REQUIRED_FIELDS: tuple[str, ...] = ("title", "topic", "summary")


def load_template() -> str:
    """The blank template, as docling writes it (Markdown)."""
    return files("ayo_copilot.cards").joinpath("template.md").read_text(encoding="utf-8")
