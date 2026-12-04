"""The card endpoints' behaviour; their shapes are checked in `test_contract.py`."""

import pytest
from fastapi.testclient import TestClient

from ayo_copilot.cards.template import load_template
from tests.api.test_contract import (
    SMALL_DOC,
    SMALL_FICHA,
    UNKNOWN,
    card_url,
    client,  # noqa: F401  (fixture)
    delete,
    get,
    patch,
    put_card,
)

pytestmark = pytest.mark.integration


def error(response) -> tuple[int, str, list[str]]:
    (detail,) = response.json()["detail"]
    return response.status_code, detail["type"], detail["loc"]


def test_put_returns_the_card_read_from_the_ficha(client: TestClient) -> None:  # noqa: F811
    url = card_url(client)

    created = put_card(client, url)
    fetched = get(client, url)

    assert created.status_code == 201
    assert created.json() == fetched.json()
    body = fetched.json()
    assert body["source_key"] == "Ficha - pro-014.md"
    assert body["fields"]["title"] == "Sellado"
    assert body["fields"]["topic"] == "Sellado de bolsas"
    assert body["fields"]["summary"] == "Cómo comprobar el sellado."
    assert body["fields"]["tags"] == []
    assert body["markdown"] == SMALL_FICHA.decode()


def test_errors_say_what_is_wrong(client: TestClient) -> None:  # noqa: F811
    url = card_url(client)
    off_template = SMALL_FICHA.replace("### 7. Revisión".encode(), b"")

    assert error(put_card(client, url, off_template)) == (422, "invalid_card", ["body", "file"])
    assert "missing section '7. Revisión'" in put_card(client, url, off_template).text
    assert error(put_card(client, url, filename="Ficha.docx"))[1] == "file_extension"
    assert error(put_card(client, url, b"## Ficha \xf1"))[1] == "file_encoding"
    assert error(put_card(client, url, b" \n"))[1] == "file_empty"
    assert error(put_card(client, f"{UNKNOWN}/card")) == (
        404,
        "document_not_found",
        ["path", "doc_id"],
    )
    assert error(get(client, url)) == (404, "card_not_found", ["path", "doc_id"])
    assert error(get(client, f"{UNKNOWN}/card"))[1] == "document_not_found"
    assert error(delete(client, url))[1] == "card_not_found"


def test_deleting_the_document_deletes_its_card(client: TestClient) -> None:  # noqa: F811
    url = card_url(client)
    put_card(client, url)

    assert delete(client, url.removesuffix("/card")).status_code == 204
    assert error(get(client, url))[1] == "document_not_found"


def test_uploading_the_document_again_keeps_its_card(client: TestClient) -> None:  # noqa: F811
    url = card_url(client)
    put_card(client, url)

    client.post(
        "/admin/documents",
        files={"file": ("pro-014.md", SMALL_DOC + b"\nOtra frase del procedimiento.\n")},
        data={"tenant": "acme"},
        headers={"X-API-Key": "test-admin-key"},
    )

    assert get(client, url).status_code == 200


def test_documents_say_whether_they_have_a_card(client: TestClient) -> None:  # noqa: F811
    url = card_url(client)
    doc_url = url.removesuffix("/card")
    other = client.post(
        "/admin/documents",
        files={"file": ("otro.md", b"# Otro\n\nUn procedimiento sin ficha, de momento.\n")},
        data={"tenant": "acme"},
        headers={"X-API-Key": "test-admin-key"},
    ).json()["doc_id"]

    put_card(client, url)

    assert get(client, doc_url).json()["has_card"] is True
    assert patch(client, doc_url, {"title": "Sellado (rev. 2)"}).json()["has_card"] is True
    assert get(client, f"/admin/documents/{other}").json()["has_card"] is False
    listing = {d["doc_id"]: d["has_card"] for d in get(client, "/admin/documents").json()["items"]}
    assert listing == {doc_url.rsplit("/", 1)[1]: True, other: False}

    def only(has_card: str) -> list[str]:
        page = get(client, "/admin/documents", has_card=has_card).json()
        assert page["total"] == len(page["items"])
        return [d["doc_id"] for d in page["items"]]

    assert only("true") == [doc_url.rsplit("/", 1)[1]]
    assert only("false") == [other]
    delete(client, url)
    assert only("true") == []


def test_the_template_is_the_blank_ficha_as_a_download(client: TestClient) -> None:  # noqa: F811
    response = get(client, "/admin/cards/template")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert response.headers["content-disposition"] == (
        'attachment; filename="Plantilla_Ficha_Documento.md"'
    )
    assert response.text == load_template()
