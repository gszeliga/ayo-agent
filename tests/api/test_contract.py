"""Contract: every response each operation documents is triggered for real, and its body
validates against the schema documented for that status.

The schemas are made strict (`additionalProperties: false`) for the check, so a body
with an undocumented field fails too.
"""

import copy
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openapi_schema_validator import OAS31Validator
from psycopg_pool import ConnectionPool

from ayo_copilot.app import create_app
from ayo_copilot.config import Settings
from ayo_copilot.conversation.engine import TurnEngine
from ayo_copilot.dependencies import get_embedder, get_llm_provider
from ayo_copilot.ingestion.embedding import EmbeddingError, FakeEmbedder
from ayo_copilot.llm.errors import LLMUnavailableError
from ayo_copilot.llm.fake import FakeLLMProvider, text_response
from ayo_copilot.llm.types import LLMResponse

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).parents[1] / "fixtures" / "pro-014-control-sellado.md"
API_KEY = "test-admin-key"
MAX_UPLOAD_BYTES = 1000


class FailingEmbedder:
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingError("provider returned HTTP 503")

    def embed_query(self, text: str) -> list[float]:
        raise EmbeddingError("provider returned HTTP 503")


@pytest.fixture
def client(db_pool: ConnectionPool, migrated_database_url: str):
    settings = Settings(
        _env_file=None,
        database_url=migrated_database_url,
        # testcontainers may report a Docker host other than localhost.
        allow_remote_database=True,
        admin_api_key=API_KEY,
        embedding_provider="fake",
        max_upload_bytes=MAX_UPLOAD_BYTES,
        # No model key: a copilot message without an overridden provider is a 503.
        openrouter_api_key=None,
    )
    app = create_app(settings, docs_enabled=True)
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def strict_spec() -> dict[str, Any]:
    spec = copy.deepcopy(create_app(docs_enabled=True).openapi())
    for schema in spec["components"]["schemas"].values():
        if "properties" in schema:
            schema.setdefault("additionalProperties", False)
    return spec


UPLOAD = ("post", "/admin/documents")
LIST = ("get", "/admin/documents")
GET = ("get", "/admin/documents/{doc_id}")
CONTENT = ("get", "/admin/documents/{doc_id}/content")
CHUNKS = ("get", "/admin/documents/{doc_id}/chunks")
UPDATE = ("patch", "/admin/documents/{doc_id}")
REPROCESS = ("post", "/admin/documents/{doc_id}/reprocess")
DELETE = ("delete", "/admin/documents/{doc_id}")
TENANTS = ("get", "/admin/tenants")
SETTINGS = ("get", "/admin/settings")
BULK_DELETE = ("post", "/admin/documents/delete")
SERVICE_HEALTH = ("get", "/admin/health")
SEARCH = ("post", "/admin/search")
COPILOT_SEND = ("post", "/copilot/messages")
COPILOT_SESSION = ("get", "/copilot/sessions/{session_id}")
LIST_CASES = ("get", "/admin/cases")
GET_CASE = ("get", "/admin/cases/{case_id}")
CASE_TURNS = ("get", "/admin/cases/{case_id}/turns")
DELETE_CASE = ("delete", "/admin/cases/{case_id}")
CASE_SUMMARY = ("post", "/admin/cases/{case_id}/summary")
PUT_CARD = ("put", "/admin/documents/{doc_id}/card")
GET_CARD = ("get", "/admin/documents/{doc_id}/card")
DELETE_CARD = ("delete", "/admin/documents/{doc_id}/card")
CARD_TEMPLATE = ("get", "/admin/cards/template")
OPERATIONS = [
    UPLOAD,
    PUT_CARD,
    GET_CARD,
    DELETE_CARD,
    CARD_TEMPLATE,
    LIST,
    GET,
    CONTENT,
    CHUNKS,
    UPDATE,
    REPROCESS,
    DELETE,
    BULK_DELETE,
    TENANTS,
    SETTINGS,
    SERVICE_HEALTH,
    SEARCH,
    COPILOT_SEND,
    COPILOT_SESSION,
    LIST_CASES,
    GET_CASE,
    CASE_TURNS,
    DELETE_CASE,
    CASE_SUMMARY,
]


def documented_schema(
    spec: dict[str, Any],
    status: int,
    operation: tuple[str, str] = UPLOAD,
    media_type: str = "application/json",
) -> dict[str, Any]:
    method, path = operation
    response = spec["paths"][path][method]["responses"][str(status)]
    schema = response["content"][media_type]["schema"]
    # Root-relative `$ref`s resolve against the components carried along.
    return {**schema, "components": spec["components"]}


def post(client: TestClient, content: bytes, filename: str = "pro-014.md", **kwargs: Any):
    headers = kwargs.pop("headers", {"X-API-Key": API_KEY})
    data = kwargs.pop("data", {"tenant": "acme"})
    return client.post(
        "/admin/documents",
        files={"file": (filename, content, "text/markdown")},
        data=data,
        headers=headers,
    )


SMALL_DOC = "# Sellado\n\nComprobar la presión de la junta antes de cada turno.\n".encode()


def get(client: TestClient, url: str, headers: dict[str, str] | None = None, **params: Any):
    return client.get(
        url, params=params, headers={"X-API-Key": API_KEY} if headers is None else headers
    )


def get_uploaded(client: TestClient, suffix: str = ""):
    doc_id = post(client, SMALL_DOC).json()["doc_id"]
    return get(client, f"/admin/documents/{doc_id}{suffix}")


def patch(client: TestClient, url: str, body: Any, headers: dict[str, str] | None = None):
    return client.patch(
        url, json=body, headers={"X-API-Key": API_KEY} if headers is None else headers
    )


def rename_uploaded(client: TestClient):
    doc_id = post(client, SMALL_DOC).json()["doc_id"]
    return patch(client, f"/admin/documents/{doc_id}", {"title": "Sellado (rev. 2)"})


def reprocess_uploaded(client: TestClient, query: str = ""):
    doc_id = post(client, SMALL_DOC).json()["doc_id"]
    return client.post(
        f"/admin/documents/{doc_id}/reprocess{query}", headers={"X-API-Key": API_KEY}
    )


def reprocess(client: TestClient, url: str, headers: dict[str, str] | None = None):
    return client.post(url, headers={"X-API-Key": API_KEY} if headers is None else headers)


def delete(client: TestClient, url: str, headers: dict[str, str] | None = None):
    return client.delete(url, headers={"X-API-Key": API_KEY} if headers is None else headers)


def delete_uploaded(client: TestClient):
    doc_id = post(client, SMALL_DOC).json()["doc_id"]
    return delete(client, f"/admin/documents/{doc_id}")


UNKNOWN = "/admin/documents/upload-000000000000"


def bulk_delete(client: TestClient, body: Any, headers: dict[str, str] | None = None):
    return client.post(
        "/admin/documents/delete",
        json=body,
        headers={"X-API-Key": API_KEY} if headers is None else headers,
    )


def bulk_delete_uploaded(client: TestClient):
    doc_id = post(client, SMALL_DOC).json()["doc_id"]
    return bulk_delete(client, {"doc_ids": [doc_id, "upload-000000000000"]})


def search(client: TestClient, body: Any, headers: dict[str, str] | None = None):
    return client.post(
        "/admin/search", json=body, headers={"X-API-Key": API_KEY} if headers is None else headers
    )


def search_uploaded(client: TestClient, **body: Any):
    post(client, SMALL_DOC)
    return search(client, {"query": "presión de la junta", **body})


SESSION_ID = "3f1c2a9e-7b4d-4e8a-9c61-0d5b2f7a8e14"
COPILOT_MESSAGE = {"session_id": SESSION_ID, "tenant": "cliente-acme", "text": "Hay merma"}


class RaisingLLM:
    def complete(self, **kwargs: Any) -> LLMResponse:
        raise LLMUnavailableError("upstream said: over quota", status=503)


def with_llm(client: TestClient, *responses: LLMResponse) -> None:
    fake = FakeLLMProvider(responses)
    client.app.dependency_overrides[get_llm_provider] = lambda: fake


def copilot_send(client: TestClient, body: Any, headers: dict[str, str] | None = None):
    return client.post(
        "/copilot/messages",
        json=body,
        headers={"X-API-Key": API_KEY} if headers is None else headers,
    )


def copilot_sent(client: TestClient, **body: Any):
    """A first message of the session, answered by a scripted model."""
    with_llm(client, text_response("¿En qué línea pasa?"))
    return copilot_send(client, {**COPILOT_MESSAGE, **body})


def copilot_closed(client: TestClient):
    copilot_sent(client)
    with client.app_state["pool"].connection() as conn:
        conn.execute("update problems set state = 'closed', closed_at = now()")
    return copilot_send(client, COPILOT_MESSAGE)


def copilot_failing(client: TestClient):
    client.app.dependency_overrides[get_llm_provider] = RaisingLLM
    return copilot_send(client, COPILOT_MESSAGE)


CASE_ID = "8d2e4b71-5c3a-4f09-a6e2-1b7c9d0e3f52"


def summary_post(client: TestClient, case_id: str):
    return client.post(f"/admin/cases/{case_id}/summary", headers={"X-API-Key": API_KEY})


def generate(client: TestClient, response: LLMResponse | str | None):
    """A case with one turn, then its summary: `response` scripts the model, None makes it
    fail and "no-key" leaves the unconfigured provider."""
    case_id = copilot_sent(client).json()["case_id"]
    if response is None:
        client.app.dependency_overrides[get_llm_provider] = RaisingLLM
    elif isinstance(response, LLMResponse):
        with_llm(client, response)
    else:
        client.app.dependency_overrides.pop(get_llm_provider)
    return summary_post(client, case_id)


def summary_of_empty_case(client: TestClient):
    with client.app_state["pool"].connection() as conn:
        row = conn.execute(
            "insert into problems (tenant) values ('cliente-acme') returning id"
        ).fetchone()
    assert row is not None
    return summary_post(client, str(row[0]))


def summarised(client: TestClient) -> str:
    """A case with a stored AI summary; returns its id."""
    case_id = copilot_sent(client).json()["case_id"]
    with client.app_state["pool"].connection() as conn:
        conn.execute(
            "insert into case_summaries (problem_id, content, source_version, model,"
            " prompts_version) values (%s, 'Merma en la línea 2.', 0, 'm', 'summary-1')",
            (case_id,),
        )
    return case_id


def case_detail(client: TestClient, case_id: str, suffix: str = "", headers=None, **params: Any):
    return get(client, f"/admin/cases/{case_id}{suffix}", headers=headers, **params)


def delete_case(client: TestClient, case_id: str, headers=None):
    return client.delete(
        f"/admin/cases/{case_id}", headers={"X-API-Key": API_KEY} if headers is None else headers
    )


def session(client: TestClient, session_id: str = SESSION_ID, headers=None):
    return get(client, f"/copilot/sessions/{session_id}", headers=headers)


# The smallest ficha on the template (rows left out are empty fields): under MAX_UPLOAD_BYTES.
SMALL_FICHA = (
    "## Ficha de documento\n\n### 1. Datos básicos\n\n| Título del documento | Sellado |\n\n"
    "### 2. Clasificación (etiquetas para el RAG)\n\n| Tema principal | Sellado de bolsas |\n\n"
    "### 3. Qué contiene\n\nCómo comprobar el sellado.\n\n"
    "### 4. Por qué es importante (visión de consultor experto)\n\n"
    "### 5. Cómo debe usarlo el chatbot\n\n### 6. Límites y precauciones\n\n### 7. Revisión\n"
).encode()


def put_card(
    client: TestClient,
    url: str,
    content: bytes = SMALL_FICHA,
    filename: str = "Ficha - pro-014.md",
    headers: dict[str, str] | None = None,
):
    return client.put(
        url,
        files={"file": (filename, content, "text/markdown")},
        headers={"X-API-Key": API_KEY} if headers is None else headers,
    )


def card_url(client: TestClient) -> str:
    """The card URL of a freshly uploaded document."""
    return f"/admin/documents/{post(client, SMALL_DOC).json()['doc_id']}/card"


def with_card(client: TestClient) -> str:
    url = card_url(client)
    put_card(client, url)
    return url


# name -> (operation, expected status, how to trigger it)
CASES = {
    "card put 201 created": (PUT_CARD, 201, lambda c: put_card(c, card_url(c))),
    "card put 200 replaced": (PUT_CARD, 200, lambda c: put_card(c, with_card(c))),
    "card put 401 no key": (PUT_CARD, 401, lambda c: put_card(c, f"{UNKNOWN}/card", headers={})),
    "card put 404": (PUT_CARD, 404, lambda c: put_card(c, f"{UNKNOWN}/card")),
    "card put 413 too large": (
        PUT_CARD,
        413,
        lambda c: put_card(c, f"{UNKNOWN}/card", SMALL_FICHA + b"a" * MAX_UPLOAD_BYTES),
    ),
    "card put 422 invalid card": (
        PUT_CARD,
        422,
        lambda c: put_card(c, card_url(c), SMALL_FICHA.replace("### 7. Revisión".encode(), b"")),
    ),
    "card put 422 extension": (
        PUT_CARD,
        422,
        lambda c: put_card(c, f"{UNKNOWN}/card", filename="Ficha.docx"),
    ),
    "card put 422 not UTF-8": (
        PUT_CARD,
        422,
        lambda c: put_card(c, f"{UNKNOWN}/card", "## Ficha de documento ñ".encode("latin-1")),
    ),
    "card put 422 no file": (
        PUT_CARD,
        422,
        lambda c: c.put(f"{UNKNOWN}/card", headers={"X-API-Key": API_KEY}),
    ),
    "card put 422 malformed id": (
        PUT_CARD,
        422,
        lambda c: put_card(c, "/admin/documents/pro-014.md/card"),
    ),
    "card get 200": (GET_CARD, 200, lambda c: get(c, with_card(c))),
    "card get 401 no key": (GET_CARD, 401, lambda c: get(c, f"{UNKNOWN}/card", headers={})),
    "card get 404 document": (GET_CARD, 404, lambda c: get(c, f"{UNKNOWN}/card")),
    "card get 404 card": (GET_CARD, 404, lambda c: get(c, card_url(c))),
    "card get 422 malformed id": (GET_CARD, 422, lambda c: get(c, "/admin/documents/x.md/card")),
    "card delete 204": (DELETE_CARD, 204, lambda c: delete(c, with_card(c))),
    "card delete 401 no key": (
        DELETE_CARD,
        401,
        lambda c: delete(c, f"{UNKNOWN}/card", headers={}),
    ),
    "card delete 404 document": (DELETE_CARD, 404, lambda c: delete(c, f"{UNKNOWN}/card")),
    "card delete 404 card": (DELETE_CARD, 404, lambda c: delete(c, card_url(c))),
    "card delete 422 malformed id": (
        DELETE_CARD,
        422,
        lambda c: delete(c, "/admin/documents/x.md/card"),
    ),
    "card template 200": (CARD_TEMPLATE, 200, lambda c: get(c, "/admin/cards/template")),
    "card template 401 no key": (
        CARD_TEMPLATE,
        401,
        lambda c: get(c, "/admin/cards/template", headers={}),
    ),
    "upload 201 indexed": (UPLOAD, 201, lambda c: post(c, SMALL_DOC)),
    "upload 200 up_to_date": (UPLOAD, 200, lambda c: (post(c, SMALL_DOC), post(c, SMALL_DOC))[1]),
    "upload 401 no key": (UPLOAD, 401, lambda c: post(c, SMALL_DOC, headers={})),
    "upload 413 too large": (
        UPLOAD,
        413,
        lambda c: post(c, b"# T\n\n" + b"a" * (MAX_UPLOAD_BYTES + 1)),
    ),
    "upload 422 FastAPI missing field": (UPLOAD, 422, lambda c: post(c, SMALL_DOC, data={})),
    "upload 422 FastAPI pattern": (
        UPLOAD,
        422,
        lambda c: post(c, SMALL_DOC, data={"tenant": "Acme Corp"}),
    ),
    "upload 422 ours not UTF-8": (UPLOAD, 422, lambda c: post(c, "# Señal\n".encode("latin-1"))),
    "upload 422 ours extension": (UPLOAD, 422, lambda c: post(c, SMALL_DOC, filename="notas.txt")),
    "list 200 empty": (LIST, 200, lambda c: get(c, "/admin/documents")),
    "list 200 items": (LIST, 200, lambda c: (post(c, SMALL_DOC), get(c, "/admin/documents"))[1]),
    "list 401 no key": (LIST, 401, lambda c: get(c, "/admin/documents", headers={})),
    "list 422 sort": (LIST, 422, lambda c: get(c, "/admin/documents", sort="size")),
    "list 422 limit": (LIST, 422, lambda c: get(c, "/admin/documents", limit=500)),
    "list 422 status": (LIST, 422, lambda c: get(c, "/admin/documents", status="stale")),
    "list 422 has_card": (LIST, 422, lambda c: get(c, "/admin/documents", has_card="maybe")),
    "get 200": (GET, 200, get_uploaded),
    "get 401 no key": (
        GET,
        401,
        lambda c: get(c, "/admin/documents/upload-000000000000", headers={}),
    ),
    "get 404": (GET, 404, lambda c: get(c, "/admin/documents/upload-000000000000")),
    "get 422 malformed id": (GET, 422, lambda c: get(c, "/admin/documents/pro-014.md")),
    "content 200": (CONTENT, 200, lambda c: get_uploaded(c, "/content")),
    "content 401 no key": (
        CONTENT,
        401,
        lambda c: get(c, "/admin/documents/upload-000000000000/content", headers={}),
    ),
    "content 404": (CONTENT, 404, lambda c: get(c, "/admin/documents/upload-000000000000/content")),
    "content 422 malformed id": (
        CONTENT,
        422,
        lambda c: get(c, "/admin/documents/pro-014.md/content"),
    ),
    "chunks 200": (CHUNKS, 200, lambda c: get_uploaded(c, "/chunks")),
    "chunks 200 with embedding": (
        CHUNKS,
        200,
        lambda c: get_uploaded(c, "/chunks?include_embedding=true"),
    ),
    "chunks 401 no key": (
        CHUNKS,
        401,
        lambda c: get(c, "/admin/documents/upload-000000000000/chunks", headers={}),
    ),
    "chunks 404": (CHUNKS, 404, lambda c: get(c, "/admin/documents/upload-000000000000/chunks")),
    "chunks 422 limit": (
        CHUNKS,
        422,
        lambda c: get(c, "/admin/documents/upload-000000000000/chunks", limit=201),
    ),
    "update 200": (UPDATE, 200, rename_uploaded),
    "update 401 no key": (UPDATE, 401, lambda c: patch(c, UNKNOWN, {"title": "x"}, headers={})),
    "update 404": (UPDATE, 404, lambda c: patch(c, UNKNOWN, {"title": "x"})),
    "update 422 empty title": (UPDATE, 422, lambda c: patch(c, UNKNOWN, {"title": " "})),
    "update 422 extra field": (
        UPDATE,
        422,
        lambda c: patch(c, UNKNOWN, {"title": "x", "tenant": "beta"}),
    ),
    "update 422 malformed id": (
        UPDATE,
        422,
        lambda c: patch(c, "/admin/documents/pro-014.md", {"title": "x"}),
    ),
    "reprocess 200 up_to_date": (REPROCESS, 200, reprocess_uploaded),
    "reprocess 200 indexed": (REPROCESS, 200, lambda c: reprocess_uploaded(c, "?force=true")),
    "reprocess 401 no key": (
        REPROCESS,
        401,
        lambda c: reprocess(c, f"{UNKNOWN}/reprocess", headers={}),
    ),
    "reprocess 404": (REPROCESS, 404, lambda c: reprocess(c, f"{UNKNOWN}/reprocess")),
    "reprocess 422 force": (
        REPROCESS,
        422,
        lambda c: reprocess(c, f"{UNKNOWN}/reprocess?force=maybe"),
    ),
    "delete 204": (DELETE, 204, delete_uploaded),
    "delete 401 no key": (DELETE, 401, lambda c: delete(c, UNKNOWN, headers={})),
    "delete 404": (DELETE, 404, lambda c: delete(c, UNKNOWN)),
    "delete 422 malformed id": (DELETE, 422, lambda c: delete(c, "/admin/documents/pro-014.md")),
    "bulk delete 200": (BULK_DELETE, 200, bulk_delete_uploaded),
    "bulk delete 401 no key": (
        BULK_DELETE,
        401,
        lambda c: bulk_delete(c, {"doc_ids": ["upload-000000000000"]}, headers={}),
    ),
    "bulk delete 422 duplicates": (
        BULK_DELETE,
        422,
        lambda c: bulk_delete(c, {"doc_ids": ["upload-000000000000"] * 2}),
    ),
    "bulk delete 422 malformed id": (
        BULK_DELETE,
        422,
        lambda c: bulk_delete(c, {"doc_ids": ["pro-014.md"]}),
    ),
    "service health 200": (SERVICE_HEALTH, 200, lambda c: get(c, "/admin/health")),
    "service health 401 no key": (
        SERVICE_HEALTH,
        401,
        lambda c: get(c, "/admin/health", headers={}),
    ),
    "service health 422 refresh": (
        SERVICE_HEALTH,
        422,
        lambda c: get(c, "/admin/health", refresh="maybe"),
    ),
    "tenants 200 empty": (TENANTS, 200, lambda c: get(c, "/admin/tenants")),
    "tenants 200 items": (
        TENANTS,
        200,
        lambda c: (post(c, SMALL_DOC), get(c, "/admin/tenants"))[1],
    ),
    "tenants 401 no key": (TENANTS, 401, lambda c: get(c, "/admin/tenants", headers={})),
    "settings 200": (
        SETTINGS,
        200,
        lambda c: (post(c, SMALL_DOC), get(c, "/admin/settings"))[1],
    ),
    "settings 401 no key": (SETTINGS, 401, lambda c: get(c, "/admin/settings", headers={})),
    "search 200 results": (SEARCH, 200, search_uploaded),
    "search 200 debug": (SEARCH, 200, lambda c: search_uploaded(c, debug=True)),
    "search 200 empty": (SEARCH, 200, lambda c: search(c, {"query": "¿Qué es OEE?"})),
    "search 401 no key": (SEARCH, 401, lambda c: search(c, {"query": "q"}, headers={})),
    "search 422 blank query": (SEARCH, 422, lambda c: search(c, {"query": " "})),
    "search 422 empty tenants": (SEARCH, 422, lambda c: search(c, {"query": "q", "tenants": []})),
    "copilot send 200": (COPILOT_SEND, 200, copilot_sent),
    "copilot send 401 no key": (
        COPILOT_SEND,
        401,
        lambda c: copilot_send(c, COPILOT_MESSAGE, headers={}),
    ),
    "copilot send 409 closed": (COPILOT_SEND, 409, copilot_closed),
    "copilot send 422 blank": (
        COPILOT_SEND,
        422,
        lambda c: copilot_send(c, {**COPILOT_MESSAGE, "text": " "}),
    ),
    "copilot send 422 too long": (
        COPILOT_SEND,
        422,
        lambda c: copilot_send(c, {**COPILOT_MESSAGE, "text": "a" * 4001}),
    ),
    "copilot send 422 tenant mismatch": (
        COPILOT_SEND,
        422,
        lambda c: (copilot_sent(c), copilot_send(c, {**COPILOT_MESSAGE, "tenant": "otro"}))[1],
    ),
    "copilot send 502 model failed": (COPILOT_SEND, 502, copilot_failing),
    "copilot send 503 no model key": (
        COPILOT_SEND,
        503,
        lambda c: copilot_send(c, COPILOT_MESSAGE),
    ),
    "copilot session 200": (COPILOT_SESSION, 200, lambda c: (copilot_sent(c), session(c))[1]),
    "copilot session 401 no key": (COPILOT_SESSION, 401, lambda c: session(c, headers={})),
    "copilot session 404": (COPILOT_SESSION, 404, lambda c: session(c)),
    "copilot session 422 malformed id": (
        COPILOT_SESSION,
        422,
        lambda c: session(c, "session-1"),
    ),
    "cases list 200 empty": (LIST_CASES, 200, lambda c: get(c, "/admin/cases")),
    "cases list 200 items": (
        LIST_CASES,
        200,
        lambda c: (copilot_sent(c), get(c, "/admin/cases"))[1],
    ),
    "cases list 200 closed": (
        LIST_CASES,
        200,
        lambda c: (copilot_closed(c), get(c, "/admin/cases", closed=True))[1],
    ),
    "cases list 401 no key": (LIST_CASES, 401, lambda c: get(c, "/admin/cases", headers={})),
    "cases list 422 phase": (LIST_CASES, 422, lambda c: get(c, "/admin/cases", phase="done")),
    "cases list 422 limit": (LIST_CASES, 422, lambda c: get(c, "/admin/cases", limit=500)),
    "case get 200": (GET_CASE, 200, lambda c: case_detail(c, copilot_sent(c).json()["case_id"])),
    "case get 200 closed": (
        GET_CASE,
        200,
        lambda c: (copilot_closed(c), case_detail(c, session(c).json()["case_id"]))[1],
    ),
    "case get 200 summary": (GET_CASE, 200, lambda c: case_detail(c, summarised(c))),
    "case get 401 no key": (GET_CASE, 401, lambda c: case_detail(c, CASE_ID, headers={})),
    "case get 404": (GET_CASE, 404, lambda c: case_detail(c, CASE_ID)),
    "case get 422 malformed id": (GET_CASE, 422, lambda c: case_detail(c, "case-1")),
    "case turns 200": (
        CASE_TURNS,
        200,
        lambda c: case_detail(c, copilot_sent(c).json()["case_id"], "/turns"),
    ),
    "case turns 200 empty": (
        CASE_TURNS,
        200,
        lambda c: case_detail(c, copilot_sent(c).json()["case_id"], "/turns", offset=5),
    ),
    "case turns 401 no key": (
        CASE_TURNS,
        401,
        lambda c: case_detail(c, CASE_ID, "/turns", headers={}),
    ),
    "case turns 404": (CASE_TURNS, 404, lambda c: case_detail(c, CASE_ID, "/turns")),
    "case turns 422 malformed id": (CASE_TURNS, 422, lambda c: case_detail(c, "case-1", "/turns")),
    "case delete 204": (
        DELETE_CASE,
        204,
        lambda c: delete_case(c, copilot_sent(c).json()["case_id"]),
    ),
    "case delete 401 no key": (DELETE_CASE, 401, lambda c: delete_case(c, CASE_ID, headers={})),
    "case delete 404": (DELETE_CASE, 404, lambda c: delete_case(c, CASE_ID)),
    "case delete 422 malformed id": (DELETE_CASE, 422, lambda c: delete_case(c, "case-1")),
    "case summary 200": (CASE_SUMMARY, 200, lambda c: generate(c, text_response("Resumen."))),
    "case summary 401 no key": (
        CASE_SUMMARY,
        401,
        lambda c: c.post(f"/admin/cases/{CASE_ID}/summary"),
    ),
    "case summary 404": (CASE_SUMMARY, 404, lambda c: summary_post(c, CASE_ID)),
    "case summary 409 empty": (CASE_SUMMARY, 409, summary_of_empty_case),
    "case summary 422 malformed id": (CASE_SUMMARY, 422, lambda c: summary_post(c, "case-1")),
    "case summary 502 model failed": (CASE_SUMMARY, 502, lambda c: generate(c, None)),
    "case summary 502 truncated": (
        CASE_SUMMARY,
        502,
        lambda c: generate(c, text_response("", finish_reason="length")),
    ),
    "case summary 503 no model key": (CASE_SUMMARY, 503, lambda c: generate(c, "no-key")),
    "case turns 422 limit": (
        CASE_TURNS,
        422,
        lambda c: case_detail(c, CASE_ID, "/turns", limit=500),
    ),
}
# Triggered by dedicated tests below.
EXTRA_TRIGGERED = {UPLOAD: {502}, REPROCESS: {409, 502}, SEARCH: {502}}


@pytest.mark.parametrize("case", CASES)
def test_response_matches_its_documented_schema(
    client: TestClient, strict_spec: dict[str, Any], case: str
) -> None:
    operation, status, trigger = CASES[case]

    response = trigger(client)

    assert response.status_code == status, response.text
    method, path = operation
    if "content" not in strict_spec["paths"][path][method]["responses"][str(status)]:
        # Documented without a body: there must be none.
        assert response.content == b""
        assert "content-type" not in response.headers
        return
    # The body must come in a media type documented for this status.
    media_type = response.headers["content-type"]
    body = response.json() if media_type == "application/json" else response.text
    schema = documented_schema(strict_spec, status, operation, media_type)
    OAS31Validator(schema).validate(body)


def test_provider_failure_matches_its_documented_schema(
    client: TestClient, strict_spec: dict[str, Any]
) -> None:
    client.app.dependency_overrides[get_embedder] = FailingEmbedder

    response = post(client, SMALL_DOC)

    assert response.status_code == 502
    OAS31Validator(documented_schema(strict_spec, 502)).validate(response.json())


@pytest.mark.parametrize("operation", OPERATIONS, ids=lambda op: " ".join(op))
def test_every_documented_status_is_triggered(
    strict_spec: dict[str, Any], operation: tuple[str, str]
) -> None:
    method, path = operation
    documented = {int(s) for s in strict_spec["paths"][path][method]["responses"]}
    triggered = {status for op, status, _ in CASES.values() if op == operation}

    assert triggered | EXTRA_TRIGGERED.get(operation, set()) == documented


def test_every_protected_operation_has_contract_cases(strict_spec: dict[str, Any]) -> None:
    documented = {
        (method, path)
        for path, item in strict_spec["paths"].items()
        if path.startswith(("/admin", "/copilot"))
        for method in item
    }

    assert documented == set(OPERATIONS)


def test_strict_schemas_reject_undocumented_fields(strict_spec: dict[str, Any]) -> None:
    # The check above would be toothless if extra fields were allowed.
    body = {"detail": [{"type": "x", "loc": [], "msg": "m", "surprise": 1}]}

    assert not OAS31Validator(documented_schema(strict_spec, 422)).is_valid(body)


def test_reprocess_provider_failure_matches_its_documented_schema(
    client: TestClient, strict_spec: dict[str, Any]
) -> None:
    doc_id = post(client, SMALL_DOC).json()["doc_id"]
    client.app.dependency_overrides[get_embedder] = FailingEmbedder

    response = reprocess(client, f"/admin/documents/{doc_id}/reprocess?force=true")

    assert response.status_code == 502
    OAS31Validator(documented_schema(strict_spec, 502, REPROCESS)).validate(response.json())


def test_reprocess_conflict_matches_its_documented_schema(
    client: TestClient, strict_spec: dict[str, Any], db_pool: ConnectionPool
) -> None:
    doc_id = post(client, SMALL_DOC).json()["doc_id"]

    class ReplacingEmbedder(FakeEmbedder):
        """Simulates a newer upload landing while the reprocess embeds."""

        def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
            with db_pool.connection() as conn:
                conn.execute("update documents set content_hash = 'newer'")
            return super().embed_documents(texts)

    client.app.dependency_overrides[get_embedder] = lambda: ReplacingEmbedder(dimensions=1024)

    response = reprocess(client, f"/admin/documents/{doc_id}/reprocess?force=true")

    assert response.status_code == 409, response.text
    OAS31Validator(documented_schema(strict_spec, 409, REPROCESS)).validate(response.json())


def test_search_provider_failure_matches_its_documented_schema(
    client: TestClient, strict_spec: dict[str, Any]
) -> None:
    client.app.dependency_overrides[get_embedder] = FailingEmbedder

    response = search(client, {"query": "presión de la junta"})

    assert response.status_code == 502
    OAS31Validator(documented_schema(strict_spec, 502, SEARCH)).validate(response.json())


def test_fake_embedder_is_used(client: TestClient) -> None:
    # Guards the fixture: no case above may reach a real provider.
    assert isinstance(client.app_state["embedder"].inner, FakeEmbedder)


def test_copilot_conflict_matches_its_documented_schema(
    client: TestClient, strict_spec: dict[str, Any], db_pool: ConnectionPool
) -> None:
    copilot_sent(client)
    state = client.app_state

    class OtherTurnFirst:
        """Commits another turn of the same session before answering."""

        def complete(self, **kwargs: Any) -> LLMResponse:
            with db_pool.connection() as conn:
                (problem_id,) = conn.execute("select id from problems").fetchone()
            other = FakeLLMProvider([text_response("Respuesta del otro")])
            TurnEngine(
                db_pool, other, state["embedder"], state["settings"], state["prompts"]
            ).handle_turn(problem_id, "Mensaje del otro")
            return text_response("Mi respuesta")

    client.app.dependency_overrides[get_llm_provider] = OtherTurnFirst

    response = copilot_send(client, COPILOT_MESSAGE)

    assert response.status_code == 409, response.text
    assert response.json()["detail"][0]["type"] == "case_changed"
    OAS31Validator(documented_schema(strict_spec, 409, COPILOT_SEND)).validate(response.json())
