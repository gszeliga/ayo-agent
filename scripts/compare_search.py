"""Compare vector, full-text and hybrid search on labelled queries (R4b-1a): an experiment,
not a feature. Reads only; changes nothing.

    uv run python scripts/compare_search.py eval/retrieval/queries.json --host HOST

Each query is embedded once (BILLED: one Voyage query embedding per query, a few dozen
tokens each) and ranked several ways over one tenant's chunks:
- `vector`: today's exact cosine search (`repository.search_chunks`);
- `fts-<config>[+title]`: Postgres full-text search, the `tsvector` built in the query
  (no column, no index) from the heading and the text, plus the document title at the
  highest weight with `+title`; the query's words joined with OR, ranked by `ts_rank_cd`;
- `hybrid-<fts variant>`: `vector` and that full-text ranking merged by reciprocal rank
  fusion (k=60).
Each ranking takes a pool of `--pool` chunks and goes through the copilot's selection
(`select_chunks`: at most 2 per document, junk skipped, `--top-k` kept), so the comparison
is on what the model would see.

The queries file (git-ignored: it names the knowledge base's documents):

    {"tenant": "ayo", "queries": [{"id": "8d", "query": "pasos del método 8D",
      "expected": ["8D_Training_1613337276.md"]}]}

`expected` lists source keys, fixed before any run. A query is a hit for a variant when a
kept chunk comes from an expected document. The report (titles, headings, scores; never
chunk text) goes to `eval/retrieval/` (git-ignored); the terminal gets the counts only.

Uses DATABASE_URL (`.env` or the shell). Local hosts are allowed; any other host only when
passed as `--host`, exactly. Only the host is printed.
"""

import argparse
import json
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from pgvector import Vector
from psycopg import Connection
from psycopg.rows import class_row

from ayo_copilot.config import LOCAL_HOSTS, Settings
from ayo_copilot.conversation.retrieval import pool_size, select_chunks
from ayo_copilot.db import repository
from ayo_copilot.db.pool import open_pool
from ayo_copilot.db.repository import SearchHit
from ayo_copilot.ingestion.embedding import Embedder, EmbeddingError, build_embedder
from ayo_copilot.ingestion.service import current_configs
from ayo_copilot.search import SearchResult

RRF_K = 60
FTS_CONFIGS = ("spanish", "simple")
# Voyage's free tier (3 requests a minute) can still refuse after the client's own retries.
RATE_LIMIT_PAUSE_S = 65
RATE_LIMIT_TRIES = 3
OUT_DIR = Path(__file__).resolve().parent.parent / "eval" / "retrieval"

# The title (and the file name: some titles differ from it) at weight A, the heading at B,
# the text at D. Underscores and the `.md` suffix of file names become spaces.
_TITLE_VECTOR = (
    "setweight(to_tsvector(%(cfg)s::regconfig, regexp_replace("
    "coalesce(d.title, '') || ' ' || d.source_key, '_|\\.md', ' ', 'g')), 'A') || "
)
_BODY_VECTOR = (
    "setweight(to_tsvector(%(cfg)s::regconfig, coalesce(c.heading, '')), 'B') || "
    "to_tsvector(%(cfg)s::regconfig, c.chunk_text)"
)
# plainto_tsquery ANDs every word (a ten-word query would rarely match); its lexemes, ORed.
# Cast, not to_tsquery: the lexemes are already normalized and must not be stemmed twice.
_FTS_SQL = """
with q as (
  select replace(plainto_tsquery(%(cfg)s::regconfig, %(query)s)::text, ' & ', ' | ')::tsquery
    as q
), scored as materialized (
  select c.id, ts_rank_cd({vector}, q.q) as score
  from chunks c join documents d on d.id = c.document_id, q
  where d.tenant = %(tenant)s and d.embedder_config = %(embedder)s
    and {vector} @@ q.q
), best as (
  select id, score from scored order by score desc, id limit %(limit)s
)
select c.id as chunk_id, c.chunk_index, c.heading, c.chunk_text,
  char_length(c.chunk_text) as char_count, d.doc_id, d.title, d.source_key, d.tenant,
  false as embedder_outdated, c.embedding <=> %(embedding)s as distance, b.score
from best b join chunks c on c.id = b.id join documents d on d.id = c.document_id
order by b.score desc, b.id
"""


@dataclass(frozen=True)
class TextHit(SearchHit):
    score: float


@dataclass(frozen=True)
class Query:
    id: str
    query: str
    expected: frozenset[str]


@dataclass(frozen=True)
class Kept:
    """One chunk the selection kept: rank, document, heading, the variant's score, the
    vector similarity (for every variant, to see whether the vector agrees)."""

    rank: int
    source_key: str
    title: str | None
    heading: str | None
    score: float
    similarity: float
    expected: bool


def embed(embedder: Embedder, text: str) -> list[float]:
    for attempt in range(1, RATE_LIMIT_TRIES + 1):
        try:
            return embedder.embed_query(text)
        except EmbeddingError as error:
            if attempt == RATE_LIMIT_TRIES:
                raise
            print(f"{error}: waiting {RATE_LIMIT_PAUSE_S} s")
            time.sleep(RATE_LIMIT_PAUSE_S)
    raise AssertionError("unreachable")


def check_host(url: str, allowed: str | None) -> str:
    host = urlsplit(url).hostname or "(socket)"
    if host not in LOCAL_HOSTS and host != allowed:
        sys.exit(f"Refusing a remote database ({host}): pass --host {host} to allow it.")
    return host


def load_queries(path: Path) -> tuple[str, list[Query]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    queries = [
        Query(id=q["id"], query=q["query"], expected=frozenset(q["expected"]))
        for q in data["queries"]
    ]
    return data["tenant"], queries


def fts_hits(
    conn: Connection,
    *,
    query: str,
    embedding: Sequence[float],
    cfg: str,
    title: bool,
    tenant: str,
    embedder_config: str,
    limit: int,
) -> list[TextHit]:
    vector = (_TITLE_VECTOR if title else "") + _BODY_VECTOR
    sql = _FTS_SQL.format(vector=vector)
    params = {
        "cfg": cfg,
        "query": query,
        "tenant": tenant,
        "embedder": embedder_config,
        "limit": limit,
        "embedding": Vector(list(embedding)),
    }
    with conn.cursor(row_factory=class_row(TextHit)) as cur:
        return cur.execute(sql, params).fetchall()  # type: ignore[arg-type]


def as_results(hits: Sequence[SearchHit], scores: Sequence[float]) -> list[SearchResult]:
    return [
        SearchResult(rank=i, similarity=score, hit=hit)
        for i, (hit, score) in enumerate(zip(hits, scores, strict=True), start=1)
    ]


def fuse(*rankings: Sequence[SearchHit]) -> list[SearchResult]:
    """Reciprocal rank fusion: each ranking adds 1 / (k + rank) to a chunk's score."""
    scores: dict[UUID, float] = {}
    hits: dict[UUID, SearchHit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1 / (RRF_K + rank)
            hits.setdefault(hit.chunk_id, hit)
    order = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], str(chunk_id)))
    return as_results([hits[c] for c in order], [scores[c] for c in order])


def kept(results: Sequence[SearchResult], query: Query, *, top_k: int) -> list[Kept]:
    selected = select_chunks(results, top_k=top_k, max_per_document=2)
    return [
        Kept(
            rank=r.rank,
            source_key=r.hit.source_key,
            title=r.hit.title,
            heading=r.hit.heading,
            score=r.similarity,
            similarity=1 - r.hit.distance,
            expected=r.hit.source_key in query.expected,
        )
        for r in selected
    ]


def run_query(
    conn: Connection,
    query: Query,
    embedding: Sequence[float],
    *,
    tenant: str,
    embedder_config: str,
    pool: int,
    top_k: int,
) -> dict[str, list[Kept]]:
    vector_hits = repository.search_chunks(
        conn,
        embedding=embedding,
        embedder_config=embedder_config,
        limit=pool,
        tenants=[tenant],
    )
    variants = {
        "vector": kept(
            as_results(vector_hits, [1 - h.distance for h in vector_hits]), query, top_k=top_k
        )
    }
    for cfg in FTS_CONFIGS:
        for title in (False, True):
            name = f"fts-{cfg}{'+title' if title else ''}"
            text = fts_hits(
                conn,
                query=query.query,
                embedding=embedding,
                cfg=cfg,
                title=title,
                tenant=tenant,
                embedder_config=embedder_config,
                limit=pool,
            )
            variants[name] = kept(as_results(text, [h.score for h in text]), query, top_k=top_k)
            variants[f"hybrid-{name[4:]}"] = kept(fuse(vector_hits, text), query, top_k=top_k)
    return variants


def report(
    path: Path, queries: Sequence[Query], runs: dict[str, dict[str, list[Kept]]], meta: str
) -> None:
    names = list(next(iter(runs.values())))
    lines = [f"# Search comparison, {datetime.now():%Y-%m-%d %H:%M}", "", meta, "", "## Summary"]
    lines += ["", "| Variant | Queries hit | Expected chunks kept |", "|---|---|---|"]
    for name in names:
        hit = sum(any(k.expected for k in runs[q.id][name]) for q in queries)
        good = sum(k.expected for q in queries for k in runs[q.id][name])
        lines.append(f"| {name} | {hit}/{len(queries)} | {good} |")
    lines += ["", "| Query | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for q in queries:
        cells = []
        for name in names:
            first = next((k.rank for k in runs[q.id][name] if k.expected), None)
            cells.append(f"{first}" if first else "-")
        lines.append(f"| {q.id} | " + " | ".join(cells) + " |")
    lines += ["", "(rank of the first expected chunk, `-`: none in the kept chunks)", ""]
    for q in queries:
        lines += [f"## {q.id}: “{q.query}”", "", "Expected: " + ", ".join(sorted(q.expected))]
        for name in names:
            lines += ["", f"**{name}**", ""]
            if not runs[q.id][name]:
                lines.append("(nothing)")
            for k in runs[q.id][name]:
                mark = "✔" if k.expected else " "
                lines.append(
                    f"{k.rank}. {mark} {k.source_key} > {k.heading or '(no heading)'}"
                    f" — score {k.score:.4f}, similarity {k.similarity:.3f}"
                )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("queries", type=Path, help="the labelled queries (JSON)")
    parser.add_argument("--host", help="allow this remote database host (the dev branch!)")
    parser.add_argument("--top-k", type=int, default=5, help="chunks kept per query")
    parser.add_argument("--pool", type=int, help="chunks per ranking (default: the copilot's)")
    args = parser.parse_args()

    settings = Settings()
    url = settings.database_url.get_secret_value()
    print(f"Database host: {check_host(url, args.host)}")
    tenant, queries = load_queries(args.queries)
    pool = args.pool or pool_size(args.top_k)
    _, embedder_config = current_configs(settings)

    db = open_pool(url)
    embedder = build_embedder(settings)
    try:
        with db.connection() as conn:
            conn.execute("set session characteristics as transaction read only")
            keys = {
                r[0]
                for r in conn.execute(
                    "select source_key from documents where tenant = %s", [tenant]
                )
            }
            unknown = sorted(k for q in queries for k in q.expected if k not in keys)
            if unknown:
                sys.exit(f"Expected documents not in tenant {tenant}: {unknown}")
            print(f"Embedding {len(queries)} queries with {settings.embedding_model} (billed).")
            runs = {}
            for q in queries:
                embedding = embed(embedder, q.query)
                print(f"  {q.id}")
                runs[q.id] = run_query(
                    conn,
                    q,
                    embedding,
                    tenant=tenant,
                    embedder_config=embedder_config,
                    pool=pool,
                    top_k=args.top_k,
                )
    finally:
        db.close()
        close = getattr(embedder, "close", None)
        if close is not None:
            close()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"compare-{datetime.now():%Y%m%d-%H%M%S}.md"
    meta = (
        f"Tenant `{tenant}`, {embedder_config}, pool {pool}, top {args.top_k},"
        f" at most 2 per document, RRF k={RRF_K}."
    )
    report(path, queries, runs, meta)
    names = list(next(iter(runs.values())))
    for name in names:
        hit = sum(any(k.expected for k in runs[q.id][name]) for q in queries)
        good = sum(k.expected for q in queries for k in runs[q.id][name])
        print(f"{name:24} hit {hit:2}/{len(queries)}  expected chunks {good}")
    print(f"Report: {path}")


if __name__ == "__main__":
    main()
