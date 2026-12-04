"""The card endpoints' behaviour; their shapes are checked in `test_contract.py`."""

import pytest
from fastapi.testclient import TestClient

from tests.api.test_contract import (
    SMALL_DOC,
    SMALL_FICHA,
    UNKNOWN,
    card_url,
    client,  # noqa: F401  (fixture)
    delete,
    get,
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
