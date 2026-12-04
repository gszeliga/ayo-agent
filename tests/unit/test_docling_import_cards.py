"""Matching fichas to documents (`docling_import/cards.py`): names, the map, the conflicts."""

import json
import unicodedata
from pathlib import Path

import httpx2
import pytest
from pydantic import SecretStr

from ayo_copilot.docling_import.cards import (
    CardMapError,
    Listed,
    Outcome,
    card_name,
    load_card_map,
    looks_like_ficha,
    match_cards,
    same_text_groups,
    unused_map_keys,
)
from ayo_copilot.docling_import.upload import UploadAbortedError, Uploader, UploadRejectedError

EN_DASH = chr(0x2013)  # some fichas are named "Ficha <en dash> ..."
DOCS = [
    Listed("upload-000000000001", "03 Control de sellado.md"),
    Listed("upload-000000000002", "Plantilla Plan de Acciones L4.md"),
    Listed("upload-000000000003", "Plantilla QK.md"),
    Listed("upload-000000000004", "Formacion_8D_1613337276.md"),
    Listed("upload-000000000005", "Calidad Autónoma 2012.md"),
]


@pytest.mark.parametrize(
    ("stem", "name"),
    [
        ("Ficha de documento_03 Control de sellado", "03 Control de sellado.md"),
        (f"Ficha {EN_DASH} 03 Control de sellado", "03 Control de sellado.md"),
        ("Ficha - Plantilla Plan de acciones L4", "Plantilla Plan de acciones L4.md"),
        ("ficha - Plantilla QK.pdf", "Plantilla QK.md"),  # case, and an extension left in
        ("Ficha - Informe 8D(1).xlsx", "Informe 8D(1).md"),
        ("Ficha_Sellado", "Sellado.md"),
        ("Procedimiento de sellado", None),  # no ficha prefix
        ("Ficha - ", None),  # nothing after it
    ],
)
def test_card_name_drops_the_prefix_and_a_left_extension(stem: str, name: str | None) -> None:
    assert card_name(stem) == name


def test_looks_like_ficha() -> None:
    assert looks_like_ficha(Path("FICHA de documento_OEE.docx"))
    assert not looks_like_ficha(Path("03 Control de sellado.pdf"))


def fichas(*stems: str) -> list[Path]:
    return [Path(f"/fichas/{stem}.md") for stem in stems]


def test_matches_by_name_ignoring_case_and_accent_encoding() -> None:
    decomposed = unicodedata.normalize("NFD", "Ficha de documento_Calidad Autónoma 2012")
    paths = fichas(
        "Ficha de documento_03 Control de sellado",
        "Ficha - Plantilla Plan de acciones L4",  # "acciones" vs "Acciones"
        "Ficha - Plantilla QK.pdf",
        decomposed,  # a macOS file name
    )

    matches = match_cards(paths, DOCS, {})

    assert [(m.outcome, m.document.doc_id if m.document else None, m.via) for m in matches] == [
        (Outcome.MATCHED, "upload-000000000001", "name"),
        (Outcome.MATCHED, "upload-000000000002", "name"),
        (Outcome.MATCHED, "upload-000000000003", "name"),
        (Outcome.MATCHED, "upload-000000000005", "name"),
    ]


def test_the_map_wins_and_null_skips() -> None:
    paths = fichas(f"Ficha {EN_DASH} 8D Training", "Ficha - Plantilla QK.pdf", "Ficha - Otra")
    card_map = {
        f"Ficha {EN_DASH} 8D Training": "Formacion_8D_1613337276.md",
        "ficha - plantilla qk.pdf": None,  # case ignored in keys too
    }

    matches = match_cards(paths, DOCS, card_map)

    assert matches[0].outcome is Outcome.MATCHED and matches[0].via == "map"
    assert matches[0].document == DOCS[3]
    assert matches[1].outcome is Outcome.SKIPPED_MAP
    assert matches[2].outcome is Outcome.UNMATCHED and matches[2].via == "Otra.md"


def test_unmatched_says_what_it_looked_for() -> None:
    [no_document, no_prefix, wrong_map] = match_cards(
        fichas("Ficha - Manual de prensas", "Resumen OEE", "Ficha - A"),
        DOCS,
        {"Ficha - A": "no-existe.md"},
    )

    assert (no_document.outcome, no_document.via) == (Outcome.UNMATCHED, "Manual de prensas.md")
    assert no_prefix.outcome is Outcome.UNMATCHED and "--card-map" in (no_prefix.via or "")
    assert (wrong_map.outcome, wrong_map.via) == (Outcome.UNMATCHED, "no-existe.md")


def test_two_fichas_for_one_document_both_fail() -> None:
    paths = fichas("Ficha - Plantilla QK", "Ficha de documento_Plantilla QK.pdf")

    matches = match_cards(paths, DOCS, {})

    assert [m.outcome for m in matches] == [Outcome.SHARED, Outcome.SHARED]
    assert matches[0].others == (paths[1],) and matches[1].others == (paths[0],)


def test_fichas_with_the_same_text_are_both_skipped_unless_the_map_skips_one() -> None:
    paths = fichas("Ficha - Plantilla QK", "Ficha - 03 Control de sellado")
    texts = {paths[0]: "## Ficha de documento\n", paths[1]: "## Ficha de documento\n"}
    groups = same_text_groups(texts)

    both = match_cards(paths, DOCS, {}, groups)
    one = match_cards(paths, DOCS, {"Ficha - Plantilla QK": None}, groups)

    assert groups == [tuple(sorted(paths))]
    assert [m.outcome for m in both] == [Outcome.SKIPPED_SAME_TEXT] * 2
    assert both[0].others == (paths[1],)
    # Skipping one of the pair through the map resolves it: the other is matched.
    assert [m.outcome for m in one] == [Outcome.SKIPPED_MAP, Outcome.MATCHED]
    assert one[1].document == DOCS[0]


def test_same_text_groups_ignores_different_texts() -> None:
    assert same_text_groups({Path("a.md"): "uno", Path("b.md"): "dos"}) == []


def test_unused_map_keys_names_typos() -> None:
    card_map = {"Ficha - Plantilla QK": None, "Ficha - Plantila QK": None}

    assert unused_map_keys(card_map, fichas("Ficha - Plantilla QK")) == ["Ficha - Plantila QK"]


def test_load_card_map(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    path.write_text(json.dumps({"Ficha - A": "a.md", "Ficha - B": None}), encoding="utf-8")

    assert load_card_map(path) == {"Ficha - A": "a.md", "Ficha - B": None}


@pytest.mark.parametrize(
    ("text", "message"),
    [("{", "not valid JSON"), ('["a.md"]', "must be a JSON object"), ('{"a": 1}', "or to null")],
)
def test_a_bad_card_map_is_refused(tmp_path: Path, text: str, message: str) -> None:
    path = tmp_path / "map.json"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(CardMapError, match=message):
        load_card_map(path)


def test_a_missing_card_map_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CardMapError, match="cannot read"):
        load_card_map(tmp_path / "missing.json")


# --- The uploader's card requests ----------------------------------------------------------


def uploader(handler) -> Uploader:
    client = httpx2.Client(transport=httpx2.MockTransport(handler), base_url="http://api.test")
    return Uploader("http://api.test", SecretStr("k"), client=client)


def test_list_documents_reads_every_page() -> None:
    seen: list[str] = []

    def pages(request: httpx2.Request) -> httpx2.Response:
        seen.append(str(request.url.params))
        offset = int(request.url.params["offset"])
        items = [{"doc_id": f"upload-{i:012d}", "source_key": f"{i}.md"} for i in range(150)]
        return httpx2.Response(200, json={"items": items[offset : offset + 100], "total": 150})

    listed = uploader(pages).list_documents("ayo")

    assert len(listed) == 150 and listed[149] == Listed("upload-000000000149", "149.md")
    assert seen == ["tenant=ayo&limit=100&offset=0", "tenant=ayo&limit=100&offset=100"]


def detail(status: int, error_type: str):
    return lambda request: httpx2.Response(
        status, json={"detail": [{"type": error_type, "loc": [], "msg": "m"}]}
    )


def test_put_card_statuses(tmp_path: Path) -> None:
    ficha = tmp_path / "Ficha - A.md"
    ficha.write_text("## Ficha de documento\n", encoding="utf-8")

    created = uploader(lambda r: httpx2.Response(201, json={"doc_id": "upload-1"}))
    stored = uploader(lambda r: httpx2.Response(200, json={"doc_id": "upload-1"}))
    assert created.put_card(ficha, "upload-1").status == "created"
    assert stored.put_card(ficha, "upload-1").status == "stored"
    for status, error_type, raised in [
        (422, "invalid_card", UploadRejectedError),
        (404, "document_not_found", UploadRejectedError),  # this ficha's document
        (413, "file_too_large", UploadRejectedError),
        (404, "not_found", UploadAbortedError),  # no card endpoint: an older server
        (401, "invalid_api_key", UploadAbortedError),
    ]:
        with pytest.raises(raised, match=f"{status} {error_type}"):
            uploader(detail(status, error_type)).put_card(ficha, "upload-1")


def test_an_unreachable_api_aborts(tmp_path: Path) -> None:
    def down(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused")

    with pytest.raises(UploadAbortedError, match="cannot reach the API"):
        uploader(down).list_documents("ayo")
