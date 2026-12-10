"""Label the retrieval queries with a model, per section (RL1). Reads only, changes nothing.

    uv run python scripts/label_queries.py label QUERIES --model ID --host HOST [--dry-run]
        [--max-cost USD]
    uv run python scripts/label_queries.py merge QUERIES A.json B.json [--review FILE]

`label` (BILLED, one call per document, or per part of a long one): each document of the
queries' tenant is cut into sections (consecutive stored chunks under the same heading:
the same headings `compare_search.py` sees) and sent, with every query, to one model,
which grades each section per query: 2 answers it, 1 relevant but partial or background,
nothing otherwise, with a one-line reason. Blind: the model never sees a search result, a
report or the old labels. `--dry-run` counts the sections and tokens and estimates the
cost from OpenRouter's listing (free), with no model call. `--max-cost` stops the run
when the reported cost passes it (default 1 USD). The labels go to
`eval/retrieval/labels-<model>-<time>.json`.

`merge` (free): two labels files of the same documents (from two models) become a new
queries file, `queries-<time>.json` next to QUERIES, which is never overwritten. A section
both models graded is accepted at the lower grade; one graded by only one model is a
dispute. Disputes go to `review-<time>.md` (to read) and `review-<time>.json` (set each
`decision` to 0, 1 or 2); `--review FILE` applies a filled one. Undecided disputes are
left out and counted. In the new file, `expected` lists the documents with a grade-2
section (those with a grade-1 section when a query has none), and `sections` lists every
accepted section (`source_key`, `heading`, `grade`), which `compare_search.py` uses.

Everything written goes to `eval/retrieval/` (git-ignored: it names documents and the
reasons quote them). The terminal gets counts, `doc_id`s and costs only, never document
text, a query or a reason. Uses DATABASE_URL and OPENROUTER_API_KEY (`.env` or the shell);
a remote database only when passed as `--host`, exactly.
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from psycopg import Connection

from ayo_copilot.config import LOCAL_HOSTS, Settings
from ayo_copilot.db.pool import open_pool
from ayo_copilot.llm.build import build_llm_provider
from ayo_copilot.llm.check.catalog import catalog_client, fetch_catalog
from ayo_copilot.llm.errors import LLMError
from ayo_copilot.llm.provider import LLMProvider
from ayo_copilot.llm.types import Message, ToolSpec, Usage

OUT_DIR = Path(__file__).resolve().parent.parent / "eval" / "retrieval"
PROMPT_VERSION = "rl-1"
PART_CHARS = 300_000  # a document longer than this is sent in parts, at section bounds
CHARS_PER_TOKEN = 3.5  # Spanish Markdown, for the dry run's estimate only
OUTPUT_TOKENS_PER_CALL = 1_500  # the dry run's guess
MAX_TOKENS = 16_000
GRADES = (1, 2)
TOOL_NAME = "registrar_etiquetas"

SYSTEM = """Eres un experto en mejora continua y resolución de problemas en planta
(8D, 5 porqués, Ishikawa, A3, DMAIC, OEE, SMED, VSM...). Etiquetas un documento para
evaluar un buscador: para cada pregunta, qué secciones del documento la responden.

Notas por sección y pregunta:
- 2: la sección responde a la pregunta: alguien de planta podría actuar con lo que dice
  (explica el método, los pasos, el criterio o el ejemplo que se pide).
- 1: la sección es pertinente pero parcial: contexto, una mención, una definición sin
  el cómo, un ejemplo de otro tema que se parece.
- Nada: no tiene que ver, o solo comparte palabras.

Sé estricto: un índice, una portada, una lista de nombres o una tabla sin explicación
no responden a nada. La mayoría de las secciones no responderán a ninguna pregunta: no
las incluyas. Usa solo los identificadores de pregunta y de sección que se te dan.
Devuelve todas las etiquetas en una sola llamada a la herramienta, cada una con un
motivo breve (una frase)."""

LABEL_TOOL = ToolSpec(
    name=TOOL_NAME,
    description="Registra las secciones que responden a cada pregunta (2) o son pertinentes (1).",
    parameters={
        "type": "object",
        "properties": {
            "etiquetas": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "pregunta": {"type": "string", "description": "id de la pregunta"},
                        "seccion": {"type": "integer", "description": "número de sección"},
                        "nota": {"type": "integer", "enum": list(GRADES)},
                        "motivo": {"type": "string", "description": "una frase"},
                    },
                    "required": ["pregunta", "seccion", "nota", "motivo"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["etiquetas"],
        "additionalProperties": False,
    },
)


@dataclass(frozen=True)
class Section:
    """Consecutive chunks under one heading: number (1-based in its document), heading
    (`""` for none), first and last `chunk_index`, the chunks' text joined."""

    number: int
    heading: str
    first: int
    last: int
    text: str


@dataclass(frozen=True)
class Document:
    source_key: str
    doc_id: str
    title: str
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Label:
    query: str
    source_key: str
    section: int
    heading: str
    grade: int
    reason: str


def build_sections(chunks: Iterable[tuple[int, str | None, str]]) -> tuple[Section, ...]:
    """Chunks (index, heading, text) in order -> sections of consecutive equal headings."""
    sections: list[Section] = []
    for index, heading, text in chunks:
        head = heading or ""
        last = sections[-1] if sections else None
        if last is not None and last.heading == head:
            sections[-1] = Section(last.number, head, last.first, index, f"{last.text}\n{text}")
        else:
            sections.append(Section(len(sections) + 1, head, index, index, text))
    return tuple(sections)


def split_parts(sections: Sequence[Section], limit: int = PART_CHARS) -> list[list[Section]]:
    """Sections grouped into parts of at most `limit` characters (a longer section alone)."""
    parts: list[list[Section]] = []
    size = 0
    for section in sections:
        if parts and size + len(section.text) <= limit:
            parts[-1].append(section)
            size += len(section.text)
        else:
            parts.append([section])
            size = len(section.text)
    return parts


def render_user(doc: Document, sections: Sequence[Section], queries: Mapping[str, str]) -> str:
    lines = ["Preguntas:"]
    lines += [f"- {qid}: {text}" for qid, text in queries.items()]
    total = len(doc.sections)
    lines += ["", f"Documento: «{doc.title}» ({len(sections)} de {total} secciones)", ""]
    for s in sections:
        lines += [f"### [S{s.number}] {s.heading or '(sin título)'}", s.text.strip(), ""]
    return "\n".join(lines)


def parse_labels(
    arguments: Mapping[str, Any] | None,
    doc: Document,
    sections: Sequence[Section],
    query_ids: Iterable[str],
) -> tuple[list[Label], int]:
    """The tool's labels, checked: unknown queries or sections, bad grades and malformed
    items are dropped and counted; a repeated (query, section) keeps its highest grade."""
    known_queries = set(query_ids)
    by_number = {s.number: s for s in sections}
    items = (arguments or {}).get("etiquetas")
    if not isinstance(items, list):
        return [], 1
    best: dict[tuple[str, int], Label] = {}
    invalid = 0
    for item in items:
        if not isinstance(item, dict):
            invalid += 1
            continue
        query, number, grade = item.get("pregunta"), item.get("seccion"), item.get("nota")
        reason = item.get("motivo")
        if (
            query not in known_queries
            or isinstance(number, bool)
            or number not in by_number
            or isinstance(grade, bool)
            or grade not in GRADES
        ):
            invalid += 1
            continue
        section = by_number[number]
        label = Label(
            query, doc.source_key, number, section.heading, grade, str(reason or "").strip()
        )
        key = (query, number)
        if key not in best or best[key].grade < grade:
            best[key] = label
    return sorted(best.values(), key=lambda lb: (lb.query, lb.section)), invalid


@dataclass
class Totals:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost: float = 0.0
    invalid: int = 0

    def add(self, usage: Usage) -> None:
        self.calls += 1
        self.prompt_tokens += usage.prompt_tokens or 0
        self.completion_tokens += usage.completion_tokens or 0
        self.cost += usage.cost or 0.0


def label_document(
    provider: LLMProvider,
    model: str,
    doc: Document,
    queries: Mapping[str, str],
    totals: Totals,
) -> list[Label]:
    """One call per part; raises LLMError on a failed call."""
    labels: list[Label] = []
    for part in split_parts(doc.sections):
        response = provider.complete(
            system=SYSTEM,
            messages=[Message(role="user", content=render_user(doc, part, queries))],
            tools=[LABEL_TOOL],
            tool_choice=TOOL_NAME,
            model=model,
            max_tokens=MAX_TOKENS,
        )
        totals.add(response.usage)
        calls = [c for c in response.tool_calls if c.name == TOOL_NAME]
        if not calls:
            totals.invalid += 1
            continue
        for call in calls:
            found, invalid = parse_labels(call.arguments, doc, part, queries)
            labels += found
            totals.invalid += invalid
    return labels


def structure(documents: Sequence[Document]) -> str:
    """A fingerprint of the documents' sections: two labels files merge only when equal."""
    shape = [[d.source_key, [[s.heading, s.first, s.last] for s in d.sections]] for d in documents]
    return hashlib.sha256(json.dumps(shape, ensure_ascii=False).encode()).hexdigest()[:16]


def load_documents(conn: Connection, tenant: str) -> list[Document]:
    rows = conn.execute(
        "select d.source_key, d.doc_id, coalesce(d.title, d.source_key), c.chunk_index,"
        " c.heading, c.chunk_text from documents d join chunks c on c.document_id = d.id"
        " where d.tenant = %s order by d.source_key, c.chunk_index",
        [tenant],
    ).fetchall()
    grouped: dict[str, tuple[str, str, list[tuple[int, str | None, str]]]] = {}
    for source_key, doc_id, title, index, heading, text in rows:
        grouped.setdefault(source_key, (doc_id, title, []))[2].append((index, heading, text))
    return [
        Document(key, doc_id, title, build_sections(chunks))
        for key, (doc_id, title, chunks) in grouped.items()
    ]


def load_query_file(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("queries"), list) or not data.get("tenant"):
        sys.exit(f"{path}: not a queries file (tenant and queries expected).")
    return data


def check_host(url: str, allowed: str | None) -> str:
    host = urlsplit(url).hostname or "(socket)"
    if host not in LOCAL_HOSTS and host != allowed:
        sys.exit(f"Refusing a remote database ({host}): pass --host {host} to allow it.")
    return host


def model_slug(model: str) -> str:
    return model.replace("/", "_").replace(":", "_")


# --- merge -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Dispute:
    query: str
    source_key: str
    section: int
    heading: str
    grades: dict[str, int]
    reasons: dict[str, str]


def combine(
    runs: Sequence[Mapping[str, Any]], decisions: Mapping[tuple[str, str, int], int]
) -> tuple[dict[tuple[str, str, int], tuple[str, int]], list[Dispute], int]:
    """Two runs' labels -> accepted {(query, source_key, section): (heading, grade)},
    the open disputes, and how many disputes the decisions settled."""
    if len(runs) != 2:
        raise ValueError("merge takes exactly two labels files")
    names = [r["model"] for r in runs]
    graded: list[dict[tuple[str, str, int], dict[str, Any]]] = [
        {(lb["query"], lb["source_key"], lb["section"]): lb for lb in r["labels"]} for r in runs
    ]
    accepted: dict[tuple[str, str, int], tuple[str, int]] = {}
    disputes: list[Dispute] = []
    settled = 0
    for key in sorted(set(graded[0]) | set(graded[1])):
        a, b = graded[0].get(key), graded[1].get(key)
        heading = (a or b or {}).get("heading", "")
        if a is not None and b is not None:
            accepted[key] = (heading, min(a["grade"], b["grade"]))
            continue
        if key in decisions:
            settled += 1
            if decisions[key] in GRADES:
                accepted[key] = (heading, decisions[key])
            continue
        grades = {n: lb["grade"] for n, lb in zip(names, (a, b), strict=True) if lb is not None}
        reasons = {n: lb["reason"] for n, lb in zip(names, (a, b), strict=True) if lb is not None}
        disputes.append(Dispute(key[0], key[1], key[2], heading, grades, reasons))
    return accepted, disputes, settled


def build_queries(
    old: Mapping[str, Any],
    accepted: Mapping[tuple[str, str, int], tuple[str, int]],
    labelled: str,
) -> tuple[dict[str, Any], list[str]]:
    """The new queries file and the ids of queries left with no expected document."""
    queries = []
    empty = []
    for q in old["queries"]:
        mine = sorted(
            (key[1], heading, grade)
            for key, (heading, grade) in accepted.items()
            if key[0] == q["id"]
        )
        strong = sorted({doc for doc, _, grade in mine if grade == 2})
        expected = strong or sorted({doc for doc, _, _ in mine})
        if not expected:
            empty.append(q["id"])
        sections = [{"source_key": d, "heading": h, "grade": g} for d, h, g in mine]
        queries.append(
            {"id": q["id"], "query": q["query"], "expected": expected, "sections": sections}
        )
    return {"tenant": old["tenant"], "labelled": labelled, "queries": queries}, empty


def review_sheet(disputes: Sequence[Dispute], queries: Mapping[str, str]) -> str:
    lines = [
        "# Labels to review",
        "",
        "One model graded these sections, the other did not. Set each `decision` in the",
        "matching JSON file to 0 (not relevant), 1 (partial) or 2 (answers it), then run",
        "`merge … --review` with it.",
        "",
    ]
    current = None
    for i, d in enumerate(disputes, start=1):
        if d.query != current:
            current = d.query
            lines += [f"## {d.query}: “{queries.get(d.query, '')}”", ""]
        lines.append(f"{i}. {d.source_key} > [S{d.section}] {d.heading or '(no heading)'}")
        for model, grade in d.grades.items():
            lines.append(f"   - {model}: {grade}, {d.reasons.get(model, '')}")
    return "\n".join(lines) + "\n"


def read_decisions(path: Path) -> dict[tuple[str, str, int], int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[tuple[str, str, int], int] = {}
    for item in data:
        decision = item.get("decision")
        if decision is None:
            continue
        if isinstance(decision, bool) or decision not in (0, *GRADES):
            sys.exit(f"{path}: decision must be 0, 1, 2 or null (got {decision!r}).")
        out[(item["query"], item["source_key"], item["section"])] = decision
    return out


# --- commands --------------------------------------------------------------------------


def cmd_label(args: argparse.Namespace) -> int:
    settings = Settings()
    old = load_query_file(args.queries)
    tenant = old["tenant"]
    queries = {q["id"]: q["query"] for q in old["queries"]}
    url = settings.database_url.get_secret_value()
    print(f"Database host: {check_host(url, args.host)}")
    db = open_pool(url)
    try:
        with db.connection() as conn:
            conn.execute("set session characteristics as transaction read only")
            documents = load_documents(conn, tenant)
    finally:
        db.close()
    sections = sum(len(d.sections) for d in documents)
    parts = sum(len(split_parts(d.sections)) for d in documents)
    chars = sum(
        len(render_user(d, p, queries)) + len(SYSTEM)
        for d in documents
        for p in split_parts(d.sections)
    )
    tokens_in = int(chars / CHARS_PER_TOKEN)
    print(
        f"Tenant {tenant}: {len(documents)} documents, {sections} sections, {parts} calls,"
        f" ~{tokens_in:,} input tokens, {len(queries)} queries."
    )
    if args.dry_run:
        with catalog_client(settings.openrouter_base_url) as client:
            info = fetch_catalog(client).get(args.model)
        if info is None or info.prompt_price is None or info.completion_price is None:
            print(f"{args.model}: no price in OpenRouter's listing.")
        else:
            cost = tokens_in * info.prompt_price + parts * OUTPUT_TOKENS_PER_CALL * (
                info.completion_price
            )
            print(f"{args.model}: ~${cost:.3f} (output guessed at {OUTPUT_TOKENS_PER_CALL}/call).")
        return 0

    if settings.openrouter_api_key is None:
        sys.exit("OPENROUTER_API_KEY is not set (environment or .env).")
    provider = build_llm_provider(settings)
    totals = Totals()
    labels: list[Label] = []
    failures: list[dict[str, str]] = []
    print(f"Labelling with {args.model} (billed, cap ${args.max_cost:.2f}).")
    for i, doc in enumerate(documents, start=1):
        if totals.cost > args.max_cost:
            failures.append({"doc_id": doc.doc_id, "error": "max_cost"})
            continue
        try:
            found = label_document(provider, args.model, doc, queries, totals)
        except LLMError as error:
            failures.append({"doc_id": doc.doc_id, "error": type(error).__name__})
            print(f"  [{i}/{len(documents)}] {doc.doc_id}: failed ({type(error).__name__})")
            continue
        labels += found
        print(
            f"  [{i}/{len(documents)}] {doc.doc_id}: {len(doc.sections)} sections,"
            f" {len(found)} labels (${totals.cost:.4f} so far)"
        )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"labels-{model_slug(args.model)}-{datetime.now():%Y%m%d-%H%M%S}.json"
    out = {
        "model": args.model,
        "prompt_version": PROMPT_VERSION,
        "created": datetime.now().isoformat(timespec="seconds"),
        "tenant": tenant,
        "queries_file": args.queries.name,
        "structure": structure(documents),
        "usage": {
            "calls": totals.calls,
            "prompt_tokens": totals.prompt_tokens,
            "completion_tokens": totals.completion_tokens,
            "cost": round(totals.cost, 6),
            "invalid_labels": totals.invalid,
        },
        "failures": failures,
        "labels": [lb.__dict__ for lb in labels],
    }
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        f"{len(labels)} labels, {totals.invalid} invalid dropped, {len(failures)} documents"
        f" failed; {totals.calls} calls, ${totals.cost:.4f}. Labels: {path}"
    )
    return 1 if failures else 0


def cmd_merge(args: argparse.Namespace) -> int:
    old = load_query_file(args.queries)
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in args.labels]
    if runs[0]["structure"] != runs[1]["structure"]:
        sys.exit("The two labels files were made from different sections: label again.")
    if runs[0]["model"] == runs[1]["model"]:
        sys.exit("The two labels files come from the same model.")
    if any(r["failures"] for r in runs):
        sys.exit("A labels file has failed documents: label again before merging.")
    decisions = read_decisions(args.review) if args.review else {}
    accepted, disputes, settled = combine(runs, decisions)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    labelled = (
        f"{datetime.now():%Y-%m-%d}, by {runs[0]['model']} and {runs[1]['model']}"
        f" (prompt {runs[0]['prompt_version']}), blind; agreed sections at the lower grade,"
        f" {settled} disputes decided by a person, {len(disputes)} left out"
    )
    new, empty = build_queries(old, accepted, labelled)
    out = args.queries.parent / f"queries-{stamp}.json"
    out.write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")
    texts = {q["id"]: q["query"] for q in old["queries"]}
    if disputes:
        (args.queries.parent / f"review-{stamp}.md").write_text(
            review_sheet(disputes, texts), encoding="utf-8"
        )
        items = [d.__dict__ | {"decision": None} for d in disputes]
        (args.queries.parent / f"review-{stamp}.json").write_text(
            json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    agreed = len(accepted) - sum(1 for k in accepted if k in decisions)
    print(
        f"{agreed} sections agreed, {settled} disputes decided, {len(disputes)} open"
        f" (review-{stamp}.*), {len(empty)} queries without a document: {empty}."
    )
    print(f"Queries: {out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    label = sub.add_parser("label", help="label every section with one model (billed)")
    label.add_argument("queries", type=Path)
    label.add_argument("--model", required=True)
    label.add_argument("--host", help="allow this remote database host (the dev branch!)")
    label.add_argument("--dry-run", action="store_true", help="count and estimate, no call")
    label.add_argument("--max-cost", type=float, default=1.0, help="stop past this USD")
    merge = sub.add_parser("merge", help="two labels files -> a new queries file (free)")
    merge.add_argument("queries", type=Path)
    merge.add_argument("labels", type=Path, nargs=2)
    merge.add_argument("--review", type=Path, help="a review JSON with decisions filled")
    args = parser.parse_args(argv)
    return cmd_label(args) if args.command == "label" else cmd_merge(args)


if __name__ == "__main__":
    sys.exit(main())
