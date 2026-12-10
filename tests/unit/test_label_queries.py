"""`scripts/label_queries.py` (RL1) and the section labels in `scripts/compare_search.py`.
The model is the fake provider: no network, no cost."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import pytest

from ayo_copilot.db.repository import SearchHit
from ayo_copilot.llm.errors import LLMError
from ayo_copilot.llm.fake import FakeLLMProvider, text_response, tool_call, tool_calls_response
from ayo_copilot.llm.types import Usage
from ayo_copilot.search import SearchResult

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
QUERIES = {"5p": "cómo aplicar los 5 porqués", "8d": "pasos del 8D"}


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look the module up
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def lq() -> ModuleType:
    return load("label_queries")


@pytest.fixture(scope="module")
def cs() -> ModuleType:
    return load("compare_search")


def doc(lq: ModuleType, chunks: list[tuple[int, str | None, str]]) -> object:
    return lq.Document("metodo.md", "d1", "Método", lq.build_sections(chunks))


CHUNKS = [
    (0, "Índice", "1 ...... 3"),
    (1, "5 porqués", "Pregunta por qué cinco veces."),
    (2, "5 porqués", "Ejemplo: la máquina se paró."),
    (3, None, "Notas finales."),
    (4, "5 porqués", "Otra vez el mismo título."),
]


def test_sections_join_consecutive_chunks_under_one_heading(lq: ModuleType) -> None:
    sections = lq.build_sections(CHUNKS)

    assert [(s.number, s.heading, s.first, s.last) for s in sections] == [
        (1, "Índice", 0, 0),
        (2, "5 porqués", 1, 2),
        (3, "", 3, 3),
        (4, "5 porqués", 4, 4),
    ]
    assert sections[1].text == "Pregunta por qué cinco veces.\nEjemplo: la máquina se paró."


def test_long_documents_split_at_section_bounds(lq: ModuleType) -> None:
    sections = [lq.Section(i, f"h{i}", i, i, "x" * 40) for i in range(1, 6)]

    parts = lq.split_parts(sections, limit=100)

    assert [[s.number for s in p] for p in parts] == [[1, 2], [3, 4], [5]]
    assert lq.split_parts([lq.Section(1, "", 0, 0, "x" * 500)], limit=100) == [
        [lq.Section(1, "", 0, 0, "x" * 500)]
    ]


def test_the_prompt_numbers_sections_and_lists_the_queries(lq: ModuleType) -> None:
    d = doc(lq, CHUNKS)

    text = lq.render_user(d, d.sections, QUERIES)

    assert "- 5p: cómo aplicar los 5 porqués" in text
    assert "### [S2] 5 porqués\nPregunta por qué" in text
    assert "### [S3] (sin título)" in text
    assert "(4 de 4 secciones)" in text


def test_invalid_labels_are_dropped_and_counted(lq: ModuleType) -> None:
    d = doc(lq, CHUNKS)
    args = {
        "etiquetas": [
            {"pregunta": "5p", "seccion": 2, "nota": 2, "motivo": "explica el método"},
            {"pregunta": "5p", "seccion": 2, "nota": 1, "motivo": "repetida, más baja"},
            {"pregunta": "8d", "seccion": 4, "nota": 1, "motivo": " parcial "},
            {"pregunta": "otra", "seccion": 2, "nota": 2, "motivo": "pregunta inventada"},
            {"pregunta": "5p", "seccion": 9, "nota": 2, "motivo": "sección inventada"},
            {"pregunta": "5p", "seccion": 3, "nota": 3, "motivo": "nota fuera de rango"},
            {"pregunta": "5p", "seccion": True, "nota": 2, "motivo": "un booleano"},
            "no es un objeto",
        ]
    }

    labels, invalid = lq.parse_labels(args, d, d.sections, QUERIES)

    assert [(lb.query, lb.section, lb.grade, lb.reason) for lb in labels] == [
        ("5p", 2, 2, "explica el método"),
        ("8d", 4, 1, "parcial"),
    ]
    assert labels[0].heading == "5 porqués"
    assert invalid == 5
    assert lq.parse_labels({}, d, d.sections, QUERIES) == ([], 1)


def test_labelling_a_document_calls_the_model_once_per_part(lq: ModuleType) -> None:
    d = doc(lq, CHUNKS)
    label = {"pregunta": "5p", "seccion": 2, "nota": 2, "motivo": "m"}
    provider = FakeLLMProvider(
        [
            tool_calls_response(
                tool_call(lq.TOOL_NAME, {"etiquetas": [label]}),
                usage=Usage(prompt_tokens=100, completion_tokens=20, cost=0.01),
            )
        ]
    )
    totals = lq.Totals()

    labels = lq.label_document(provider, "some/model", d, QUERIES, totals)

    assert [(lb.query, lb.section) for lb in labels] == [("5p", 2)]
    assert (totals.calls, totals.prompt_tokens, totals.cost) == (1, 100, 0.01)
    call = provider.calls[0]
    assert call.model == "some/model"
    assert call.tool_choice == lq.TOOL_NAME
    assert "Índice" in call.messages[0].content


def test_a_reply_without_the_tool_counts_as_invalid(lq: ModuleType) -> None:
    d = doc(lq, CHUNKS)
    provider = FakeLLMProvider([text_response("no sé")])
    totals = lq.Totals()

    assert lq.label_document(provider, "m", d, QUERIES, totals) == []
    assert totals.invalid == 1


def run(model: str, labels: list[tuple[str, str, int, int]]) -> dict[str, object]:
    return {
        "model": model,
        "prompt_version": "rl-1",
        "structure": "s",
        "failures": [],
        "labels": [
            {
                "query": q,
                "source_key": k,
                "section": s,
                "heading": f"h{s}",
                "grade": g,
                "reason": f"{model} r",
            }
            for q, k, s, g in labels
        ],
    }


A = run("a/m", [("5p", "x.md", 1, 2), ("5p", "x.md", 2, 2), ("5p", "y.md", 1, 1)])
B = run("b/m", [("5p", "x.md", 1, 1), ("5p", "x.md", 2, 2), ("8d", "z.md", 3, 2)])


def test_both_models_agree_at_the_lower_grade_and_the_rest_is_disputed(
    lq: ModuleType,
) -> None:
    accepted, disputes, settled = lq.combine([A, B], {})

    assert accepted == {("5p", "x.md", 1): ("h1", 1), ("5p", "x.md", 2): ("h2", 2)}
    assert [(d.query, d.source_key, d.section, d.grades) for d in disputes] == [
        ("5p", "y.md", 1, {"a/m": 1}),
        ("8d", "z.md", 3, {"b/m": 2}),
    ]
    assert disputes[0].reasons == {"a/m": "a/m r"}
    assert settled == 0


def test_decisions_settle_disputes(lq: ModuleType) -> None:
    accepted, disputes, settled = lq.combine([A, B], {("5p", "y.md", 1): 0, ("8d", "z.md", 3): 2})

    assert ("5p", "y.md", 1) not in accepted
    assert accepted[("8d", "z.md", 3)] == ("h3", 2)
    assert (disputes, settled) == ([], 2)


def test_the_new_queries_file_lists_documents_and_sections(lq: ModuleType) -> None:
    old = {
        "tenant": "ayo",
        "queries": [
            {"id": "5p", "query": "q1", "expected": ["old.md"]},
            {"id": "8d", "query": "q2", "expected": ["old.md"]},
            {"id": "a3", "query": "q3", "expected": ["old.md"]},
        ],
    }
    accepted = {
        ("5p", "x.md", 2): ("h2", 2),
        ("5p", "y.md", 1): ("h1", 1),
        ("8d", "z.md", 3): ("h3", 1),
    }

    new, empty = lq.build_queries(old, accepted, "labelled by test")

    assert new["labelled"] == "labelled by test"
    q5, q8, qa = new["queries"]
    assert q5["expected"] == ["x.md"]  # grade-2 documents only
    assert q5["sections"] == [
        {"source_key": "x.md", "heading": "h2", "grade": 2},
        {"source_key": "y.md", "heading": "h1", "grade": 1},
    ]
    assert q8["expected"] == ["z.md"]  # no grade 2: the grade-1 documents
    assert qa["expected"] == [] and empty == ["a3"]


def test_the_review_round_trip(lq: ModuleType, tmp_path: Path) -> None:
    _, disputes, _ = lq.combine([A, B], {})
    sheet = lq.review_sheet(disputes, {"5p": "cómo aplicar", "8d": "pasos"})
    assert "## 5p: “cómo aplicar”" in sheet
    assert "y.md > [S1] h1" in sheet and "a/m: 1, a/m r" in sheet

    items = [d.__dict__ | {"decision": None} for d in disputes]
    items[0]["decision"] = 2
    path = tmp_path / "review.json"
    path.write_text(json.dumps(items), encoding="utf-8")
    assert lq.read_decisions(path) == {("5p", "y.md", 1): 2}

    items[1]["decision"] = 5
    path.write_text(json.dumps(items), encoding="utf-8")
    with pytest.raises(SystemExit):
        lq.read_decisions(path)


def test_merge_refuses_different_sections_or_failures(lq: ModuleType, tmp_path: Path) -> None:
    queries = tmp_path / "queries.json"
    queries.write_text(json.dumps({"tenant": "ayo", "queries": []}), encoding="utf-8")
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(A), encoding="utf-8")
    b.write_text(json.dumps(B | {"structure": "other"}), encoding="utf-8")
    with pytest.raises(SystemExit, match="different sections"):
        lq.main(["merge", str(queries), str(a), str(b)])

    b.write_text(json.dumps(B | {"failures": [{"doc_id": "d", "error": "x"}]}), "utf-8")
    with pytest.raises(SystemExit, match="failed documents"):
        lq.main(["merge", str(queries), str(a), str(b)])


def test_merge_writes_a_new_file_and_a_review(lq: ModuleType, tmp_path: Path) -> None:
    queries = tmp_path / "queries.json"
    old = {"tenant": "ayo", "queries": [{"id": "5p", "query": "q", "expected": ["old.md"]}]}
    queries.write_text(json.dumps(old), encoding="utf-8")
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(A), encoding="utf-8")
    b.write_text(json.dumps(B), encoding="utf-8")

    assert lq.main(["merge", str(queries), str(a), str(b)]) == 0

    assert json.loads(queries.read_text(encoding="utf-8")) == old  # never overwritten
    [new] = tmp_path.glob("queries-*.json")
    data = json.loads(new.read_text(encoding="utf-8"))
    assert data["queries"][0]["expected"] == ["x.md"]
    assert "by a/m and b/m" in data["labelled"] and "2 left out" in data["labelled"]
    assert len(list(tmp_path.glob("review-*.md"))) == 1
    assert len(json.loads(next(tmp_path.glob("review-*.json")).read_text("utf-8"))) == 2


def test_a_failed_call_is_an_llm_error(lq: ModuleType) -> None:
    class Failing:
        def complete(self, **_: object) -> object:
            raise LLMError("down")

    with pytest.raises(LLMError):
        lq.label_document(Failing(), "m", doc(lq, CHUNKS), QUERIES, lq.Totals())


def hit(doc_id: str, heading: str | None) -> SearchHit:
    return SearchHit(
        chunk_id=uuid4(),
        chunk_index=0,
        heading=heading,
        chunk_text="El método de los 5 porqués pregunta por qué hasta la causa raíz.",
        char_count=60,
        doc_id=doc_id,
        title=None,
        source_key=f"{doc_id}.md",
        tenant="ayo",
        embedder_outdated=False,
        distance=0.5,
    )


def test_compare_search_counts_chunks_by_labelled_section(cs: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "queries.json"
    path.write_text(
        json.dumps(
            {
                "tenant": "ayo",
                "queries": [
                    {
                        "id": "5p",
                        "query": "q",
                        "expected": ["x.md"],
                        "sections": [
                            {"source_key": "x.md", "heading": "Método", "grade": 2},
                            {"source_key": "x.md", "heading": "Índice", "grade": 1},
                            {"source_key": "y.md", "heading": "", "grade": 2},
                        ],
                    },
                    {"id": "old", "query": "q", "expected": ["x.md"]},
                ],
            }
        ),
        encoding="utf-8",
    )
    _, (labelled, old) = cs.load_queries(path)
    results = [
        SearchResult(rank=i, similarity=0.5, hit=h)
        for i, h in enumerate(
            [hit("x", "Método"), hit("x", "Índice"), hit("y", None), hit("z", "Método")],
            start=1,
        )
    ]

    kept = cs.kept(results, labelled, top_k=5)
    assert [(k.source_key, k.expected, k.relevant) for k in kept] == [
        ("x.md", True, True),
        ("x.md", True, False),  # grade 1 is not an expected chunk
        ("y.md", False, True),  # a grade-2 section of a document not in `expected`
        ("z.md", False, False),
    ]
    # Without sections, every chunk of an expected document counts, as before.
    assert [k.relevant for k in cs.kept(results, old, top_k=5)] == [True, True, False, False]
