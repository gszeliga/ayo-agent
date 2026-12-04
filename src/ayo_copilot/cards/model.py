"""What a card holds: the fields of a ficha, read by `parse.py`. Also the API's schema.

Texts are as written in the ficha (Spanish), after docling. An empty value (`null`, or
`[]` for lists) means the ficha said "No aplica", left the template's `[…]` placeholder
(then the field is also in `unfilled`), or had no such row.
"""

from pydantic import BaseModel, ConfigDict, Field

_TEXT = "From the ficha's row «{}»."


def _row(label: str) -> str:
    return _TEXT.format(label)


class Term(BaseModel):
    """One entry of the ficha's vocabulary."""

    model_config = ConfigDict(extra="forbid")

    term: str = Field(description="The term, as the ficha writes it.", examples=["Microparadas"])
    definition: str = Field(
        description="Its short definition; empty when the ficha gives none.",
        examples=["Interrupciones breves de la máquina, de menos de 5 minutos."],
    )


class CardFields(BaseModel):
    """A ficha's content, by field. Two people's names ("Responsable de la ficha",
    "Revisado por") and the template's instructions are not kept."""

    model_config = ConfigDict(extra="forbid")

    # 1. Datos básicos
    title: str = Field(
        description=_row("Título del documento"), examples=["Overall Equipment Effectiveness (OEE)"]
    )
    author: str | None = Field(
        None, description=_row("Autor / organización"), examples=["AYO Consulting"]
    )
    source_year: str | None = Field(
        None, description=_row("Fuente y año"), examples=["Documento interno. 2026."]
    )
    doc_type: str | None = Field(None, description=_row("Tipo de documento"), examples=["Manual"])
    language: str | None = Field(None, description=_row("Idioma original"), examples=["Español"])
    source_file: str | None = Field(
        None,
        description=_row("Archivo en la base de conocimiento")
        + " The file the author had in mind; the card is linked to its document by the API.",
        examples=["03 OEE.ppt"],
    )
    card_date: str | None = Field(
        None, description=_row("Fecha de la ficha"), examples=["02/11/2026"]
    )
    card_version: str | None = Field(None, description=_row("Versión"), examples=["1.0"])
    # 2. Clasificación
    topic: str = Field(
        description=_row("Tema principal"), examples=["Overall Equipment Effectiveness (OEE)"]
    )
    tags: list[str] = Field(
        default_factory=list,
        description=_row("Etiquetas (5 a 8)") + " Split on commas.",
        examples=[["OEE", "disponibilidad", "rendimiento", "calidad"]],
    )
    phase: str | None = Field(
        None,
        description=_row("Fase de resolución de problemas a la que ayuda"),
        examples=["Definir el problema, planificar y seguir."],
    )
    level: str | None = Field(
        None, description=_row("Nivel de profundidad"), examples=["Introductorio"]
    )
    context: str | None = Field(
        None, description=_row("Sector o contexto de planta"), examples=["General"]
    )
    # 3. Qué contiene
    summary: str = Field(
        description="Section «Qué contiene»: the summary before its parts.",
        examples=["Manual de AYO que explica qué es el OEE y cómo se calcula."],
    )
    structure: list[str] = Field(
        default_factory=list,
        description="Section «Qué contiene», part «Estructura o apartados principales»: one"
        " item per section or step.",
        examples=[["Definición: qué es el OEE y sus tres pérdidas."]],
    )
    key_ideas: list[str] = Field(
        default_factory=list,
        description="Section «Qué contiene», part «Ideas clave».",
        examples=[["OEE = Disponibilidad x Rendimiento x Calidad."]],
    )
    vocabulary: list[Term] = Field(
        default_factory=list,
        description="Section «Qué contiene», part «Vocabulario propio que el chatbot debe usar».",
    )
    # 4. Por qué es importante
    importance: list[str] = Field(
        default_factory=list,
        description="Section «Por qué es importante (visión de consultor experto)»: one item"
        " per reason.",
        examples=[["Visibiliza las pérdidas ocultas."]],
    )
    # 5. Cómo debe usarlo el chatbot
    retrieve_when: str | None = Field(
        None,
        description=_row("¿En qué situaciones debe recuperar este documento?"),
        examples=["El usuario plantea averías, paradas o microparadas."],
    )
    apply_how: str | None = Field(
        None,
        description=_row("¿Cómo debe aplicarlo en la conversación?"),
        examples=["Como marco para guiar el cálculo del indicador."],
    )
    guide_questions: str | None = Field(
        None,
        description=_row("Preguntas guía que puede hacer al usuario"),
        examples=["¿Cuál es el OEE de la línea y cómo se calcula?"],
    )
    typical_errors: str | None = Field(
        None,
        description=_row("Errores típicos que debe detectar y señalar"),
        examples=["Confundir baja velocidad con paros menores."],
    )
    related: str | None = Field(
        None,
        description=_row("¿Con qué otros documentos de la base se complementa?"),
        examples=["Resolución de problemas, A3, DMAIC."],
    )
    # 6. Límites y precauciones
    illustrative: str | None = Field(
        None,
        description=_row("¿Qué partes son ilustrativas y no deben usarse como datos reales?"),
        examples=["Las cifras del ejemplo de cálculo son ilustrativas."],
    )
    not_covered: str | None = Field(
        None,
        description=_row("¿Qué no cubre el documento?"),
        examples=["No detalla técnicas de análisis de causas."],
    )
    outdated: str | None = Field(
        None,
        description=_row("¿Está desactualizado o es específico de un contexto?"),
        examples=["Atemporal."],
    )
    conversion_issues: str | None = Field(
        None,
        description=_row("¿Hay problemas en la conversión a markdown?"),
        examples=["Las imágenes con texto pueden salir incompletas."],
    )
    restrictions: str | None = Field(
        None,
        description=_row("¿Hay restricciones de uso o derechos de autor?"),
        examples=["Uso interno."],
    )
    confidential: str | None = Field(
        None, description=_row("¿Contiene datos confidenciales?"), examples=["No"]
    )
    # 7. Revisión (without the reviewer's name)
    review_date: str | None = Field(
        None, description=_row("Fecha de revisión"), examples=["20/11/2026"]
    )
    chatbot_test: str | None = Field(
        None,
        description=_row("Prueba con el chatbot realizada"),
        examples=["Sí: «¿cómo calculo el OEE?», respuesta correcta."],
    )
    observations: str | None = Field(None, description=_row("Observaciones"), examples=["Ninguna."])
    unfilled: list[str] = Field(
        default_factory=list,
        description="Fields the ficha left as the template's `[…]` placeholder, in template"
        " order: the gaps still to fill.",
        examples=[["review_date", "chatbot_test"]],
    )
