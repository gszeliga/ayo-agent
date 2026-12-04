"""Uploading one Markdown file to `POST /admin/documents`, and what the API answered; for
`--cards`, listing the tenant's documents and storing a ficha as a document's card.

A per-file refusal (413, 422, 502, ...) is an `UploadRejectedError`: the run goes on. A
failure every later file would share (a wrong key, a wrong URL, the API unreachable) is an
`UploadAbortedError`: the run stops. Messages hold the API's error `type` and `msg`, which
carry no document content; the key is never part of one.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx2
from pydantic import SecretStr

from ayo_copilot.docling_import.cards import Listed

UPLOAD_PATH = "/admin/documents"
LIST_PAGE_SIZE = 100
# The server chunks and embeds during the request: a large document takes a while, and
# longer when the server paces its embedding requests (Voyage's free tier: minutes).
READ_TIMEOUT_SECONDS = 600.0
CONNECT_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class Uploaded:
    status: Literal["indexed", "up_to_date"]
    doc_id: str
    chunk_count: int | None = None


@dataclass(frozen=True)
class CardStored:
    """`created`: the document had no card; `stored`: it replaced one (or was the same)."""

    status: Literal["created", "stored"]
    doc_id: str


class UploadRejectedError(Exception):
    """The API refused this file; later files may still go through."""


class UploadAbortedError(Exception):
    """No later upload can succeed either: stop the run."""


def api_origin(api_url: str) -> str:
    """`scheme://host[:port]` of the API, for display (never credentials or a path)."""
    parts = urlsplit(api_url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not an http(s) URL: {api_url!r}")
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{parts.hostname}{port}"


class Uploader:
    def __init__(
        self,
        api_url: str,
        api_key: SecretStr,
        *,
        read_timeout: float = READ_TIMEOUT_SECONDS,
        client: httpx2.Client | None = None,
    ) -> None:
        self.read_timeout = read_timeout
        self._client = client or httpx2.Client(
            base_url=api_url,
            timeout=httpx2.Timeout(read_timeout, connect=CONNECT_TIMEOUT_SECONDS),
        )
        self._key = api_key

    def upload(self, markdown: Path, *, tenant: str, source_key: str, force: bool) -> Uploaded:
        content = markdown.read_bytes()
        try:
            response = self._client.post(
                UPLOAD_PATH,
                headers={"X-API-Key": self._key.get_secret_value()},
                files={"file": (markdown.name, content, "text/markdown")},
                data={
                    "tenant": tenant,
                    "source_key": source_key,
                    "force": "true" if force else "false",
                },
            )
        except httpx2.ReadTimeout:
            # The API took the file but did not answer in time: it may still be indexing it.
            raise UploadRejectedError(
                f"no answer within {self.read_timeout:g} s (ReadTimeout): the server may still"
                " be indexing it; a rerun shows `unchanged` if it did"
            ) from None
        except httpx2.TransportError as error:
            raise UploadAbortedError(f"cannot reach the API ({type(error).__name__})") from None

        if response.status_code in (200, 201):
            body = response.json()
            return Uploaded(body["status"], body["doc_id"], body.get("chunk_count"))
        reason = _api_error(response)
        if response.status_code == 401:
            raise UploadAbortedError(f"the API refused the key ({reason})")
        if response.status_code in (404, 405):
            raise UploadAbortedError(f"no upload endpoint at this URL ({reason})")
        raise UploadRejectedError(reason)

    def list_documents(self, tenant: str) -> list[Listed]:
        """Every document of `tenant` (id and name), page by page. Any failure stops the run:
        cards cannot be matched without the list."""
        listed: list[Listed] = []
        while True:
            response = self._send(
                "GET",
                UPLOAD_PATH,
                params={"tenant": tenant, "limit": LIST_PAGE_SIZE, "offset": len(listed)},
            )
            if response.status_code != 200:
                raise UploadAbortedError(f"cannot list the documents ({_api_error(response)})")
            body = response.json()
            page = [Listed(item["doc_id"], item["source_key"]) for item in body["items"]]
            listed += page
            if not page or len(listed) >= body["total"]:
                return listed

    def put_card(self, markdown: Path, doc_id: str) -> CardStored:
        """Store the ficha as the document's card. A refusal of this ficha (not on the
        template, no such document, too large) is rejected; a key or URL problem aborts."""
        content = markdown.read_bytes()
        response = self._send(
            "PUT",
            f"{UPLOAD_PATH}/{doc_id}/card",
            files={"file": (markdown.name, content, "text/markdown")},
        )
        if response.status_code in (200, 201):
            status = "created" if response.status_code == 201 else "stored"
            return CardStored(status, response.json()["doc_id"])
        reason = _api_error(response)
        if response.status_code == 401:
            raise UploadAbortedError(f"the API refused the key ({reason})")
        if response.status_code in (404, 405) and _error_type(response) != "document_not_found":
            raise UploadAbortedError(f"no card endpoint at this URL ({reason})")
        raise UploadRejectedError(reason)

    def _send(self, method: str, url: str, **kwargs: object) -> httpx2.Response:
        try:
            return self._client.request(
                method,
                url,
                headers={"X-API-Key": self._key.get_secret_value()},
                **kwargs,  # type: ignore[arg-type]
            )
        except httpx2.ReadTimeout:
            raise UploadRejectedError(
                f"no answer within {self.read_timeout:g} s (ReadTimeout)"
            ) from None
        except httpx2.TransportError as error:
            raise UploadAbortedError(f"cannot reach the API ({type(error).__name__})") from None

    def close(self) -> None:
        self._client.close()


def _error_type(response: httpx2.Response) -> str | None:
    try:
        return response.json()["detail"][0]["type"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def _api_error(response: httpx2.Response) -> str:
    """`<status> <type>: <msg>` from the API's error body, else the status alone."""
    try:
        first = response.json()["detail"][0]
        return f"{response.status_code} {first['type']}: {first['msg']}"
    except (ValueError, KeyError, IndexError, TypeError):
        return f"HTTP {response.status_code}"
