"""The card endpoints (`/admin/documents/{doc_id}/card`): a document's ficha, read into
fields; and the blank ficha template (`/admin/cards/template`). Behind the admin key, like
the rest of `/admin`.

The ficha is AYO's content: logs carry `doc_id`, tenant and sizes only.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile
from fastapi import Path as PathParam
from psycopg_pool import ConnectionPool

from ayo_copilot.cards.parse import CardParseError
from ayo_copilot.cards.store import Missing, put_card, read_card, remove_card
from ayo_copilot.cards.template import load_template
from ayo_copilot.config import Settings
from ayo_copilot.dependencies import get_pool, get_settings
from ayo_copilot.errors import ApiError
from ayo_copilot.ingestion.service import decode_markdown
from ayo_copilot.ingestion.signatures import DOC_ID_PATTERN
from ayo_copilot.ingestion.storage import InvalidInputError, normalize_source_key
from ayo_copilot.routers.admin import (
    DOC_ID_422_RESPONSE,
    DOC_ID_PARAM,
    MARKDOWN_MEDIA_TYPE,
    UNAUTHORIZED_RESPONSE,
    UploadLimitRoute,
    require_admin_key,
)
from ayo_copilot.schemas import DocumentCard, ErrorResponse


def _error(type: str, loc: list[str | int], msg: str, **extra: object) -> dict[str, object]:
    return {"detail": [{"type": type, "loc": loc, "msg": msg, **extra}]}


def _examples(**examples: tuple[str, dict[str, object]]) -> dict[str, object]:
    """OpenAPI `content` with named JSON examples: name -> (summary, value)."""
    return {
        "application/json": {
            "examples": {
                name: {"summary": summary, "value": value}
                for name, (summary, value) in examples.items()
            }
        }
    }


router = APIRouter(
    prefix="/admin",
    tags=["cards"],
    dependencies=[Depends(require_admin_key)],
    route_class=UploadLimitRoute,
    responses={401: UNAUTHORIZED_RESPONSE},
)

DocId = Annotated[
    str,
    PathParam(pattern=DOC_ID_PATTERN, description=DOC_ID_PARAM, examples=["upload-1890b5dc5335"]),
]

CARD_EXAMPLE: dict[str, object] = {
    "doc_id": "upload-1890b5dc5335",
    "source_key": "Ficha de documento_03 OEE.md",
    "parser_version": "1",
    "content_sha256": "9f2c1a7e5b0d4c3a8e6f1b2d7c9a0e4f3b5d8c1a2e7f6b9d0c4a3e8f5b1d2c7a",
    "fields": {
        "title": "Overall Equipment Effectiveness (OEE)",
        "author": "AYO Consulting",
        "source_year": "Documento interno. 2026.",
        "doc_type": "Manual",
        "language": "Español",
        "source_file": "03 OEE.ppt",
        "card_date": "02/11/2026",
        "card_version": "1.0",
        "topic": "Overall Equipment Effectiveness (OEE)",
        "tags": ["OEE", "disponibilidad", "rendimiento", "calidad"],
        "phase": "Definir el problema, planificar y seguir.",
        "level": "Introductorio",
        "context": "General",
        "summary": "Manual de AYO que explica qué es el OEE y cómo se calcula.",
        "structure": ["Definición: qué es el OEE y sus tres pérdidas."],
        "key_ideas": ["OEE = Disponibilidad x Rendimiento x Calidad."],
        "vocabulary": [
            {
                "term": "Microparadas",
                "definition": "Interrupciones breves de la máquina, de menos de 5 minutos.",
            }
        ],
        "importance": ["Visibiliza las pérdidas ocultas."],
        "retrieve_when": "El usuario plantea averías, paradas o microparadas.",
        "apply_how": "Como marco para guiar el cálculo del indicador.",
        "guide_questions": "¿Cuál es el OEE de la línea y cómo se calcula?",
        "typical_errors": "Confundir baja velocidad con paros menores.",
        "related": "Resolución de problemas, A3, DMAIC.",
        "illustrative": "Las cifras del ejemplo de cálculo son ilustrativas.",
        "not_covered": "No detalla técnicas de análisis de causas.",
        "outdated": "Atemporal.",
        "conversion_issues": "Las imágenes con texto pueden salir incompletas.",
        "restrictions": "Uso interno.",
        "confidential": "No",
        "review_date": "20/11/2026",
        "chatbot_test": "Sí: «¿cómo calculo el OEE?», respuesta correcta.",
        "observations": "Ninguna.",
        "unfilled": [],
    },
    "markdown": "## Ficha de documento para la base de conocimiento del copiloto\n\n...",
    "created_at": "2026-12-04T09:30:00Z",
    "updated_at": "2026-12-04T09:30:00Z",
}

DOCUMENT_NOT_FOUND = _error("document_not_found", ["path", "doc_id"], "document not found")
CARD_NOT_FOUND = _error("card_not_found", ["path", "doc_id"], "the document has no card")
NOT_FOUND_RESPONSE: dict[str, object] = {
    "model": ErrorResponse,
    "description": "No document has this `doc_id` (`document_not_found`), or it has no card"
    " (`card_not_found`).",
    "content": _examples(
        document_not_found=("Unknown document", DOCUMENT_NOT_FOUND),
        card_not_found=("No card", CARD_NOT_FOUND),
    ),
}


def _missing(missing: Missing) -> ApiError:
    if missing is Missing.DOCUMENT:
        return ApiError(404, "document_not_found", "document not found", ["path", "doc_id"])
    return ApiError(404, "card_not_found", "the document has no card", ["path", "doc_id"])


PUT_DESCRIPTION = """Store a document's card: its ficha, a Markdown file on AYO's template
(`Ficha de documento para la base de conocimiento del copiloto`, converted from Word by
docling). Replaces the card the document had.

The ficha is read into fields (see `CardFields`): every row and part of the template,
except two people's names ("Responsable de la ficha", "Revisado por") and the template's
instructions. "No aplica" leaves a field empty; a `[…]` placeholder leaves it empty and
lists it in `unfilled`. The reading is strict about the template's shape, so a changed
template shows here: a missing or unknown section, an unknown label, or an empty title,
topic or summary is `422 invalid_card`, and nothing is stored.

The card is not used by the copilot yet, and the document is not reprocessed. Storing the
same ficha again changes nothing (`updated_at` stays).

| Status | Meaning |
|---|---|
| `201` | Stored: the document had no card. |
| `200` | Stored: it replaced the document's card (or was the same). |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`. |
| `413` | The file is larger than `MAX_UPLOAD_BYTES`. |
| `422` | Not a `.md` file, not UTF-8, empty, not a ficha on the template, or a bad `doc_id`. |
"""


@router.put(
    "/documents/{doc_id}/card",
    status_code=201,
    operation_id="put_document_card",
    summary="Store a document's card",
    description=PUT_DESCRIPTION,
    responses={
        201: {
            "description": "Stored: the document had no card.",
            "content": _examples(card=("A card", CARD_EXAMPLE)),
        },
        200: {
            "model": DocumentCard,
            "description": "Stored: it replaced the document's card (or was the same).",
            "content": _examples(card=("A card", CARD_EXAMPLE)),
        },
        404: {
            "model": ErrorResponse,
            "description": "No document has this `doc_id`.",
            "content": _examples(document_not_found=("Unknown document", DOCUMENT_NOT_FOUND)),
        },
        413: {
            "model": ErrorResponse,
            "description": "The file is larger than `MAX_UPLOAD_BYTES`.",
            "content": _examples(
                file_too_large=(
                    "File too large",
                    _error("file_too_large", ["body", "file"], "file exceeds 5242880 bytes"),
                )
            ),
        },
        422: {
            "model": ErrorResponse,
            "description": "The file is not acceptable, or `doc_id` is malformed. `type` is one"
            " of `invalid_card`, `file_extension`, `file_encoding`, `file_empty`,"
            " `source_key_invalid`, or a FastAPI validation code such as `missing` or"
            " `string_pattern_mismatch`.",
            "content": _examples(
                invalid_card=(
                    "Not a ficha on the template",
                    _error(
                        "invalid_card",
                        ["body", "file"],
                        "missing section '5. Cómo debe usarlo el chatbot'",
                    ),
                ),
                file_extension=(
                    "Not a .md file",
                    _error("file_extension", ["body", "file"], "file must have a .md extension"),
                ),
                file_encoding=(
                    "Not UTF-8",
                    _error("file_encoding", ["body", "file"], "file is not valid UTF-8"),
                ),
                missing=(
                    "No file (FastAPI validation)",
                    _error("missing", ["body", "file"], "Field required", input=None),
                ),
            ),
        },
    },
)
def put_document_card(
    doc_id: DocId,
    response: Response,
    file: Annotated[UploadFile, File(description="The ficha as Markdown (`.md`, UTF-8).")],
    settings: Annotated[Settings, Depends(get_settings)],
    pool: Annotated[ConnectionPool, Depends(get_pool)],
) -> DocumentCard:
    filename = file.filename or ""
    if not filename.lower().endswith(".md"):
        raise ApiError(422, "file_extension", "file must have a .md extension", ["body", "file"])
    # Sync endpoint (runs in the threadpool), so read the spooled file directly.
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise ApiError(
            413,
            "file_too_large",
            f"file exceeds {settings.max_upload_bytes} bytes",
            ["body", "file"],
        )
    try:
        source_key = normalize_source_key(filename)
        markdown = decode_markdown(content)
        result = put_card(pool, doc_id, source_key=source_key, markdown=markdown)
    except InvalidInputError as exc:
        raise ApiError(422, exc.code, str(exc), ["body", "file"]) from None
    except CardParseError as exc:
        raise ApiError(422, "invalid_card", str(exc), ["body", "file"]) from None
    if result is None:
        raise _missing(Missing.DOCUMENT)
    if not result.created:
        response.status_code = 200
    return DocumentCard.from_stored(result.card)


GET_DESCRIPTION = """A document's card: its ficha read into fields, and the stored ficha
itself (`markdown`), to download, edit and store again.

| Status | Meaning |
|---|---|
| `200` | The card. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`, or it has no card. |
| `422` | `doc_id` is malformed (FastAPI validation). |
"""


@router.get(
    "/documents/{doc_id}/card",
    operation_id="get_document_card",
    summary="Get a document's card",
    description=GET_DESCRIPTION,
    responses={
        200: {
            "description": "The card.",
            "content": _examples(card=("A card", CARD_EXAMPLE)),
        },
        404: NOT_FOUND_RESPONSE,
        422: DOC_ID_422_RESPONSE,
    },
)
def get_document_card(
    doc_id: DocId, pool: Annotated[ConnectionPool, Depends(get_pool)]
) -> DocumentCard:
    card = read_card(pool, doc_id)
    if isinstance(card, Missing):
        raise _missing(card)
    return DocumentCard.from_stored(card)


DELETE_DESCRIPTION = """Remove a document's card. The document stays.

| Status | Meaning |
|---|---|
| `204` | Removed. |
| `401` | `X-API-Key` missing or wrong. |
| `404` | No document has this `doc_id`, or it has no card. |
| `422` | `doc_id` is malformed (FastAPI validation). |
"""


@router.delete(
    "/documents/{doc_id}/card",
    operation_id="delete_document_card",
    summary="Remove a document's card",
    description=DELETE_DESCRIPTION,
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Removed."},
        404: NOT_FOUND_RESPONSE,
        422: DOC_ID_422_RESPONSE,
    },
)
def delete_document_card(
    doc_id: DocId, pool: Annotated[ConnectionPool, Depends(get_pool)]
) -> Response:
    missing = remove_card(pool, doc_id)
    if missing is not None:
        raise _missing(missing)
    return Response(status_code=204)


TEMPLATE_DESCRIPTION = """The blank ficha template, as Markdown: AYO's Word template
(`Plantilla_Ficha_Documento`) converted by docling, the shape `PUT
/admin/documents/{doc_id}/card` reads. Fill in the `[…]` placeholders (a placeholder left
in place is listed in the card's `unfilled`), save it as `.md` and store it as a card.

| Status | Meaning |
|---|---|
| `200` | The template. |
| `401` | `X-API-Key` missing or wrong. |
"""
TEMPLATE_FILE_NAME = "Plantilla_Ficha_Documento.md"


@router.get(
    "/cards/template",
    operation_id="get_card_template",
    summary="Get the blank ficha template",
    description=TEMPLATE_DESCRIPTION,
    # Plain `Response`: no JSON 200 is documented, and the errors stay `application/json`.
    response_class=Response,
    responses={
        200: {
            "description": "The template, as a Markdown file to download.",
            "content": {
                MARKDOWN_MEDIA_TYPE: {
                    "schema": {"type": "string"},
                    "examples": {
                        "template": {
                            "summary": "The template (start)",
                            "value": "## Ficha de documento para la base de conocimiento del"
                            " copiloto\n\n...",
                        }
                    },
                }
            },
        },
    },
)
def get_card_template() -> Response:
    return Response(
        load_template(),
        media_type=MARKDOWN_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{TEMPLATE_FILE_NAME}"'},
    )
