"""`docling-import-files --cards`: fichas converted, matched and stored as cards.

Every request goes to an `httpx2.MockTransport` playing the API: no network, no cost.
"""

import io
import json
import re
from pathlib import Path
from urllib.parse import parse_qs

import httpx2
from pydantic import SecretStr

from ayo_copilot.docling_import.cli import main
from ayo_copilot.docling_import.upload import Uploader
from ayo_copilot.ingestion.signatures import make_doc_id
from tests.unit.test_docling_import_upload import API, KEY, FakeConverter, form_fields, touch

EN_DASH = chr(0x2013)  # some fichas are named "Ficha <en dash> ..."
FICHA = "## Ficha de documento\n\nContenido de la ficha\n"


class FakeApi:
    """The admin API, enough for a run: upload, list (paged), store a card."""

    def __init__(
        self, documents: tuple[str, ...] | list[str] = (), card_errors: dict | None = None
    ) -> None:
        self.documents = {make_doc_id("ayo", key): key for key in documents}
        self.cards: dict[str, str] = {}
        self.card_errors = card_errors or {}
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        request.read()
        self.requests.append(request)
        path = request.url.path
        if request.method == "POST" and path == "/admin/documents":
            key = form_fields(request)["source_key"]
            doc_id = make_doc_id("ayo", key)
            self.documents[doc_id] = key
            return httpx2.Response(201, json={"doc_id": doc_id, "status": "indexed"})
        if request.method == "GET" and path == "/admin/documents":
            query = parse_qs(request.url.query.decode())
            limit, offset = int(query["limit"][0]), int(query["offset"][0])
            items = [{"doc_id": d, "source_key": k} for d, k in sorted(self.documents.items())]
            return httpx2.Response(
                200, json={"items": items[offset : offset + limit], "total": len(items)}
            )
        match = re.fullmatch(r"/admin/documents/([^/]+)/card", path)
        if request.method == "PUT" and match:
            doc_id = match.group(1)
            name = form_fields(request)["filename"]
            if name in self.card_errors:
                status, error_type, msg = self.card_errors[name]
                return httpx2.Response(
                    status, json={"detail": [{"type": error_type, "loc": [], "msg": msg}]}
                )
            if doc_id not in self.documents:
                return httpx2.Response(
                    404,
                    json={"detail": [{"type": "document_not_found", "loc": [], "msg": "no"}]},
                )
            created = doc_id not in self.cards
            self.cards[doc_id] = name
            return httpx2.Response(201 if created else 200, json={"doc_id": doc_id})
        return httpx2.Response(404, json={"detail": [{"type": "not_found", "loc": [], "msg": ""}]})

    def card_puts(self) -> list[str]:
        return [r.url.path for r in self.requests if r.method == "PUT"]


def run(*argv: str, api: FakeApi, api_key: str | None = KEY) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()

    def make_uploader(url: str, key: SecretStr, *, read_timeout: float) -> Uploader:
        client = httpx2.Client(transport=httpx2.MockTransport(api), base_url=url)
        return Uploader(url, key, read_timeout=read_timeout, client=client)

    code = main(
        [*argv, "--api-url", API],
        make_converter=FakeConverter,
        find_office=lambda _: None,
        make_uploader=make_uploader,
        load_api_key=lambda: SecretStr(api_key) if api_key else None,
        stdout=out,
        stderr=err,
    )
    return code, out.getvalue(), err.getvalue()


def card_line(out: str, label: str, name: str) -> str:
    [line] = [x for x in out.splitlines() if x.startswith(label) and name in x]
    return line


def fichas_folder(tmp_path: Path, *names: str, text: str = FICHA) -> Path:
    folder = tmp_path / "Fichas"
    for name in names:
        touch(folder / name, text if name.endswith(".md") else "x")
    return folder


def test_cards_only_matches_by_name_and_stores_each(tmp_path: Path) -> None:
    folder = tmp_path / "Fichas"
    touch(folder / "Ficha de documento_03 Sellado.md", FICHA)
    touch(folder / f"Ficha {EN_DASH} Plantilla QK.pdf.md", FICHA + "otra\n")
    api = FakeApi(["03 Sellado.md", "Plantilla QK.md"])

    code, out, err = run("--cards", str(folder), "--tenant", "ayo", api=api)

    assert code == 0 and err == ""
    sellado = make_doc_id("ayo", "03 Sellado.md")
    assert card_line(out, "card created", "03 Sellado") == (
        f"card created {folder / 'Ficha de documento_03 Sellado.md'} -> 03 Sellado.md ({sellado})"
    )
    assert api.cards == {
        sellado: "Ficha de documento_03 Sellado.md",
        make_doc_id("ayo", "Plantilla QK.md"): f"Ficha {EN_DASH} Plantilla QK.pdf.md",
    }
    assert "2 fichas: 2 as is; cards: 2 created" in out
    assert "no failures" in out
    put = next(r for r in api.requests if r.method == "PUT")
    assert put.headers["x-api-key"] == KEY
    assert form_fields(put)["file"] == FICHA


def test_a_second_run_replaces_the_cards(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md")
    api = FakeApi(["Sellado.md"])

    run("--cards", str(folder), "--tenant", "ayo", api=api)
    code, out, _ = run("--cards", str(folder), "--tenant", "ayo", api=api)

    assert code == 0
    assert "card stored" in out and "cards: 1 stored" in out


def test_documents_first_then_their_cards(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    touch(docs / "Sellado.pdf")
    folder = fichas_folder(tmp_path, "Ficha - Sellado.docx")
    api = FakeApi()

    code, out, _ = run(str(docs), "--cards", str(folder), "--tenant", "ayo", api=api)

    assert code == 0
    methods = [(r.method, r.url.path) for r in api.requests]
    assert methods[0] == ("POST", "/admin/documents")
    assert methods[-1] == ("PUT", f"/admin/documents/{make_doc_id('ayo', 'Sellado.md')}/card")
    assert (folder / "Ficha - Sellado.md").is_file()  # converted next to its source
    assert "1 document: 1 converted; uploaded: 1 indexed" in out
    assert "1 ficha: 1 converted; cards: 1 created" in out


def test_the_cards_folder_is_never_scanned_as_documents(tmp_path: Path) -> None:
    touch(tmp_path / "Sellado.md", "# Sellado\n")
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md")
    api = FakeApi()

    code, out, _ = run(str(tmp_path), "-r", "--cards", str(folder), "--tenant", "ayo", api=api)

    assert code == 0
    uploads = [form_fields(r)["source_key"] for r in api.requests if r.method == "POST"]
    assert uploads == ["Sellado.md"]
    assert "warning" not in out


def test_a_ficha_uploaded_as_a_document_gets_a_warning(tmp_path: Path) -> None:
    touch(tmp_path / "Ficha - Sellado.md", FICHA)

    code, out, _ = run(str(tmp_path), "--tenant", "ayo", api=FakeApi())

    assert code == 0
    assert f"warning     {tmp_path / 'Ficha - Sellado.md'} looks like a ficha" in out


def test_the_map_matches_and_skips(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, f"Ficha {EN_DASH} 8D Training.md", "Ficha - Formulario A3.md")
    (folder / "Ficha - Formulario A3.md").write_text(FICHA + "A3\n", encoding="utf-8")
    card_map = tmp_path / "card-map.json"
    card_map.write_text(
        json.dumps(
            {
                f"Ficha {EN_DASH} 8D Training": "8D_Training_1613.md",
                "Ficha - Formulario A3": None,
                "Ficha - Antigua": None,
            }
        ),
        encoding="utf-8",
    )
    api = FakeApi(["8D_Training_1613.md", "Formulario A3.md"])

    code, out, _ = run(
        "--cards", str(folder), "--card-map", str(card_map), "--tenant", "ayo", api=api
    )

    assert code == 0
    assert api.cards == {
        make_doc_id("ayo", "8D_Training_1613.md"): f"Ficha {EN_DASH} 8D Training.md"
    }
    assert "(null in --card-map)" in card_line(out, "card skipped", "Formulario A3")
    assert "warning     --card-map names no ficha of this run: 'Ficha - Antigua'" in out
    assert "cards: 1 created, 1 skipped" in out


def test_identical_fichas_are_both_skipped(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Informe 8D.md", "Ficha - Formulario A3.md")
    api = FakeApi(["Informe 8D.md", "Formulario A3.md"])

    code, out, _ = run("--cards", str(folder), "--tenant", "ayo", api=api)

    assert code == 0 and api.cards == {}
    line = card_line(out, "card skipped", "Informe 8D.md (")
    assert "same text as Ficha - Formulario A3.md" in line
    assert "cards: 2 skipped" in out


def test_unmatched_and_refused_fichas_fail_alone(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md", "Ficha - Prensas.md")
    (folder / "Ficha - Torno.md").write_text(FICHA + "torno\n", encoding="utf-8")
    (folder / "Ficha - Prensas.md").write_text(FICHA + "prensas\n", encoding="utf-8")
    api = FakeApi(
        ["Sellado.md", "Torno.md"],
        card_errors={"Ficha - Torno.md": (422, "invalid_card", "missing section '7. Revisión'")},
    )

    code, out, _ = run("--cards", str(folder), "--tenant", "ayo", api=api)

    assert code == 1
    assert "no document named 'Prensas.md' in tenant ayo" in card_line(
        out, "card failed", "Prensas"
    )
    assert "422 invalid_card: missing section '7. Revisión'" in card_line(
        out, "card failed", "Torno"
    )
    assert "cards: 1 created, 2 failed" in out
    report = out[out.index("FAILED") :]
    assert "card      " in report and "Prensas" in report and "Torno" in report


def test_a_wrong_key_stops_the_cards(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md")

    def refuse(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            401, json={"detail": [{"type": "invalid_api_key", "loc": [], "msg": "no"}]}
        )

    code, out, err = run("--cards", str(folder), "--tenant", "ayo", api=refuse)  # type: ignore[arg-type]

    assert code == 2
    assert "cannot list the documents (401 invalid_api_key: no)" in err
    assert "cards: 1 not attempted" in out


def test_dry_run_shows_the_matches_and_sends_nothing_but_the_list(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    touch(docs / "Torno.md", "# Torno\n")
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md", "Ficha - Torno.md", "Ficha - X.md")
    (folder / "Ficha - Torno.md").write_text(FICHA + "torno\n", encoding="utf-8")
    (folder / "Ficha - X.md").write_text(FICHA + "x\n", encoding="utf-8")
    api = FakeApi(["Sellado.md"])

    code, out, _ = run(str(docs), "--cards", str(folder), "--tenant", "ayo", "--dry-run", api=api)

    assert code == 0
    assert [r.method for r in api.requests] == ["GET"]
    assert "-> Sellado.md" in card_line(out, "would store", "Sellado")
    assert "-> Torno.md" in card_line(out, "would store", "Torno")  # uploaded by this run
    assert "no document named 'X.md'" in card_line(out, "no match", "Ficha - X")


def test_dry_run_without_a_key_shows_the_names_looked_for(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Sellado.pdf.md")

    code, out, _ = run(
        "--cards", str(folder), "--tenant", "ayo", "--dry-run", api=FakeApi(), api_key=None
    )

    assert code == 0
    assert "ADMIN_API_KEY is not set" in out
    assert card_line(out, "would match", "Sellado").endswith("-> Sellado.md")


def test_out_puts_converted_fichas_in_a_folder_of_their_own(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    touch(docs / "Sellado.docx")
    folder = fichas_folder(tmp_path, "Sellado.docx")  # same file name as the document
    out_dir = tmp_path / "md"

    code, _, _ = run(
        str(docs), "--cards", str(folder), "--out", str(out_dir), "--no-upload", api=FakeApi()
    )

    assert code == 0
    assert (out_dir / "Sellado.md").is_file()
    assert (out_dir / "Fichas" / "Sellado.md").is_file()


def test_card_map_needs_cards_and_a_path_or_cards_is_needed(tmp_path: Path, capsys) -> None:
    for argv in (["--tenant", "ayo"], [str(tmp_path), "--card-map", "m.json", "--tenant", "ayo"]):
        try:
            run(*argv, api=FakeApi())
        except SystemExit as exit_:
            assert exit_.code == 2
    err = capsys.readouterr().err
    assert "give PATH, --cards DIR, or both" in err
    assert "--card-map needs --cards" in err


def test_a_bad_card_map_stops_before_anything_is_sent(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md")
    card_map = tmp_path / "map.json"
    card_map.write_text("[]", encoding="utf-8")
    api = FakeApi(["Sellado.md"])

    code, _, err = run(
        "--cards", str(folder), "--card-map", str(card_map), "--tenant", "ayo", api=api
    )

    assert code == 2 and api.requests == []
    assert "must be a JSON object" in err


def test_no_ficha_content_is_printed(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Sellado.md")

    _, out, err = run("--cards", str(folder), "--tenant", "ayo", api=FakeApi(["Sellado.md"]))

    assert "Contenido de la ficha" not in out + err
    assert KEY not in out + err


def test_skipping_one_identical_ficha_in_the_map_stores_the_other(tmp_path: Path) -> None:
    folder = fichas_folder(tmp_path, "Ficha - Informe 8D.md", "Ficha - Formulario A3.md")
    card_map = tmp_path / "card-map.json"
    card_map.write_text(json.dumps({"Ficha - Formulario A3": None}), encoding="utf-8")
    api = FakeApi(["Informe 8D.md", "Formulario A3.md"])

    code, out, _ = run(
        "--cards", str(folder), "--card-map", str(card_map), "--tenant", "ayo", api=api
    )

    assert code == 0
    assert api.cards == {make_doc_id("ayo", "Informe 8D.md"): "Ficha - Informe 8D.md"}
    assert "cards: 1 created, 1 skipped" in out
