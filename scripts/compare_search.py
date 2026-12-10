"""Compare vector, full-text, hybrid and reranked search on labelled queries (R4b-1a).

R6a added the reranked variants. An experiment, not a feature: reads only, changes nothing.

    uv run python scripts/compare_search.py eval/retrieval/queries.json --host HOST
    [--rerank-only] [--wide] [--no-rerank]

Each query is embedded once (BILLED: one Voyage query embedding per query, a few dozen
tokens each) and ranked several ways over one tenant's chunks:
- `vector`: today's exact cosine search (`repository.search_chunks`);
- `fts-<config>[+title]`: Postgres full-text search, the `tsvector` built in the query
  (no column, no index) from the heading and the text, plus the document title at the
  highest weight with `+title`; the query's words joined with OR, ranked by `ts_rank_cd`;
- `hybrid-<fts variant>`: `vector` and that full-text ranking merged by reciprocal rank
  fusion (k=60).
- `rerank…-vector`: the `vector` pool reranked by Voyage's `POST /rerank` (BILLED: query
  tokens times chunks plus the chunks' tokens, each rerank a few thousand), one variant per
  entry of `RERANKS` (`rerank-2.5` with and without `RERANK_INSTRUCTION`, `rerank-3`). The
  text reranked is the embedded one (heading path, a blank line, the chunk text); junk
  (`is_low_content`) is dropped before the call, which the selection would drop anyway.
- `--wide`: the best of those (most queries hit, then most expected chunks kept) also on
  a vector pool of `WIDE_POOL` and on the `hybrid-spanish+title` pool (`--pool` chunks).
`--rerank-only` skips the full-text and hybrid variants (`--wide` still builds its
hybrid pool); `--no-rerank` is the R4b-1a run. Rerank requests are paced with the
embedding settings (`EMBEDDING_REQUESTS_PER_MINUTE`, `EMBEDDING_TOKENS_PER_MINUTE`).
Each ranking takes a pool of `--pool` chunks and goes through the copilot's selection
(`select_chunks`: at most 2 per document, junk skipped, `--top-k` kept), so the comparison
is on what the model would see.

The queries file (git-ignored: it names the knowledge base's documents):

    {"tenant": "ayo", "queries": [{"id": "8d", "query": "pasos del método 8D",
      "expected": ["8D_Training_1613337276.md"]}]}

`expected` lists source keys, fixed before any run. A query is a hit for a variant when a
kept chunk comes from an expected document. A file from `scripts/label_queries.py` also
has `sections` (`source_key`, `heading`, `grade`): then an expected chunk is one from a
grade-2 section (the same document and heading), not any chunk of an expected document;
without `sections`, every chunk of an expected document counts, as before. The report
(titles, headings, scores, the reranks' latency and tokens; never chunk text) goes to
`eval/retrieval/` (git-ignored); the terminal gets the counts only.

Uses DATABASE_URL (`.env` or the shell). Local hosts are allowed; any other host only when
passed as `--host`, exactly. Only the host is printed.
"""

import argparse
import json
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import httpx2
from pgvector import Vector
from psycopg import Connection
from psycopg.rows import class_row

from ayo_copilot.config import LOCAL_HOSTS, Settings
from ayo_copilot.conversation.retrieval import is_low_content, pool_size, select_chunks
from ayo_copilot.db import repository
from ayo_copilot.db.pool import open_pool
from ayo_copilot.db.repository import SearchHit
from ayo_copilot.ingestion.embedding import (
    RETRYABLE_STATUS,
    Embedder,
    EmbeddingError,
    build_embedder,
    estimate_tokens,
    plan_batches,
)
from ayo_copilot.ingestion.rate_limit import RateLimiter
from ayo_copilot.ingestion.service import current_configs
from ayo_copilot.search import SearchResult

RRF_K = 60
FTS_CONFIGS = ("spanish", "simple")
# Voyage's free tier (3 requests a minute) can still refuse after the client's own retries.
RATE_LIMIT_PAUSE_S = 65
RATE_LIMIT_TRIES = 3
OUT_DIR = Path(__file__).resolve().parent.parent / "eval" / "retrieval"
WIDE_POOL = 50
WIDE_HYBRID = "hybrid-spanish+title"
RERANK_TIMEOUT_S = 60.0
# Estimated tokens per rerank request: a bigger pool is split (each chunk is scored against
# the query on its own, so the scores do not change). Voyage's free tier refused a
# 50-chunk request (~10k estimated tokens) again and again, a minute apart; 20-chunk ones
# (~3.3k counted) passed.
RERANK_MAX_TOKENS = 4000
MAX_RERANK_DOCUMENTS = 1000  # Voyage's limit per request
# Voyage takes an instruction inside the query (prepended or appended; no field of its
# own). Documented for rerank-2.5 only, hence not sent to rerank-3.
RERANK_INSTRUCTION = (
    "Instrucción: prioriza los fragmentos que explican cómo aplicar el método o la "
    "herramienta de la consulta; no índices, listas de etiquetas ni tablas de números."
)


@dataclass(frozen=True)
class RerankConfig:
    """One rerank variant: its name in the report, Voyage's model, the instruction or not."""

    name: str
    model: str
    instruction: bool


RERANKS = (
    RerankConfig("rerank25", "rerank-2.5", instruction=False),
    RerankConfig("rerank25i", "rerank-2.5", instruction=True),
    RerankConfig("rerank3", "rerank-3", instruction=False),
)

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
    # (source_key, heading or "") of the grade-2 sections; None: labels per document only
    sections: frozenset[tuple[str, str]] | None = None

    def counts(self, source_key: str, heading: str | None) -> bool:
        """Whether a kept chunk counts as an expected chunk."""
        if self.sections is None:
            return source_key in self.expected
        return (source_key, heading or "") in self.sections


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
    expected: bool  # from an expected document (a query hit)
    relevant: bool  # an expected chunk: from a grade-2 section, or an expected document


class RerankError(RuntimeError):
    """A rerank request failed for good (safe message: no query, no chunk text)."""


@dataclass(frozen=True)
class RerankCall:
    """One rerank: a score per document, in the documents' order; Voyage's token count."""

    scores: list[float]
    tokens: int
    seconds: float


@dataclass
class RerankStats:
    """Per variant: each call's latency and tokens, for the report."""

    seconds: list[float] = field(default_factory=list)
    tokens: int = 0

    def add(self, call: RerankCall) -> None:
        self.seconds.append(call.seconds)
        self.tokens += call.tokens


def rerank_query(query: str, *, instruction: bool) -> str:
    return f"{RERANK_INSTRUCTION}\nConsulta: {query}" if instruction else query


def rerank_text(hit: SearchHit) -> str:
    """The text that was embedded (`ingestion.service.embedding_text`)."""
    return f"{hit.heading}\n\n{hit.chunk_text}" if hit.heading else hit.chunk_text


class Reranker:
    """Voyage's `POST /rerank`, paced by a `RateLimiter`; documents split into requests of
    at most `max_request_tokens` estimated tokens (the query counted with each document); a
    retryable failure (429, 5xx, no answer) waits `RATE_LIMIT_PAUSE_S` and tries again, up
    to `RATE_LIMIT_TRIES` times."""

    def __init__(
        self,
        *,
        api_key: str,
        limiter: RateLimiter | None = None,
        base_url: str = "https://api.voyageai.com/v1",
        client: httpx2.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        max_request_tokens: int | None = RERANK_MAX_TOKENS,
    ) -> None:
        self.max_request_tokens = max_request_tokens
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client or httpx2.Client(base_url=base_url, timeout=RERANK_TIMEOUT_S)
        self._limiter = limiter
        self._sleep = sleep
        self._clock = clock

    def close(self) -> None:
        self._client.close()

    def rerank(self, query: str, documents: Sequence[str], *, model: str) -> RerankCall:
        """Scores in the documents' order; tokens and seconds summed over the requests."""
        batches = plan_batches(
            [f"{query}\n{d}" for d in documents],
            max_count=MAX_RERANK_DOCUMENTS,
            max_tokens=self.max_request_tokens,
        )
        calls = [self._request(query, [documents[i] for i in b], model=model) for b in batches]
        return RerankCall(
            scores=[score for call in calls for score in call.scores],
            tokens=sum(call.tokens for call in calls),
            seconds=sum(call.seconds for call in calls),
        )

    def _request(self, query: str, documents: Sequence[str], *, model: str) -> RerankCall:
        if not documents:
            return RerankCall(scores=[], tokens=0, seconds=0.0)
        estimate = estimate_tokens(query) * len(documents) + sum(map(estimate_tokens, documents))
        payload = {"query": query, "documents": list(documents), "model": model}
        for attempt in range(1, RATE_LIMIT_TRIES + 1):
            booking = self._limiter.acquire(estimate) if self._limiter else None
            start = self._clock()
            try:
                response = self._client.post("/rerank", json=payload, headers=self._headers)
            except httpx2.TransportError as exc:
                failure = f"unreachable ({type(exc).__name__})"
            else:
                seconds = self._clock() - start
                if response.status_code == 200:
                    call = self._parse(response, count=len(documents), seconds=seconds)
                    if booking is not None and self._limiter is not None:
                        self._limiter.settle(booking, call.tokens)
                    return call
                if response.status_code not in RETRYABLE_STATUS:
                    raise RerankError(f"Rerank refused: HTTP {response.status_code}")
                failure = f"HTTP {response.status_code}"
            if attempt == RATE_LIMIT_TRIES:
                raise RerankError(f"Rerank failed: {failure}")
            print(f"Rerank {failure}: waiting {RATE_LIMIT_PAUSE_S} s")
            self._sleep(RATE_LIMIT_PAUSE_S)
        raise AssertionError("unreachable")

    @staticmethod
    def _parse(response: httpx2.Response, *, count: int, seconds: float) -> RerankCall:
        try:
            body = response.json()
            scores: list[float | None] = [None] * count
            for item in body["data"]:
                index = item["index"]
                if (
                    not isinstance(index, int)
                    or not 0 <= index < count
                    or scores[index] is not None
                ):
                    raise ValueError("bad index")
                scores[index] = float(item["relevance_score"])
            tokens = int(body["usage"]["total_tokens"])
        except (ValueError, KeyError, TypeError) as exc:
            raise RerankError("Rerank returned a malformed response") from exc
        if any(score is None for score in scores):
            raise RerankError("Rerank left documents out")
        return RerankCall(
            scores=[s for s in scores if s is not None], tokens=tokens, seconds=seconds
        )


def rerank_pool(
    reranker: Reranker,
    query: Query,
    pool: Sequence[SearchHit],
    config: RerankConfig,
    stats: RerankStats,
) -> list[SearchResult]:
    """`pool` without junk, ordered by the reranker's score (ties: the pool's order)."""
    hits = [h for h in pool if not is_low_content(h.chunk_text)]
    call = reranker.rerank(
        rerank_query(query.query, instruction=config.instruction),
        [rerank_text(h) for h in hits],
        model=config.model,
    )
    stats.add(call)
    order = sorted(range(len(hits)), key=lambda i: (-call.scores[i], i))
    return as_results([hits[i] for i in order], [call.scores[i] for i in order])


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
        Query(
            id=q["id"],
            query=q["query"],
            expected=frozenset(q["expected"]),
            sections=(
                frozenset(
                    (s["source_key"], s["heading"] or "") for s in q["sections"] if s["grade"] == 2
                )
                if "sections" in q
                else None
            ),
        )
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
            relevant=query.counts(r.hit.source_key, r.hit.heading),
        )
        for r in selected
    ]


@dataclass(frozen=True)
class Pools:
    """The pools kept for `--wide`'s second pass."""

    vector_wide: list[SearchHit]
    hybrid: list[SearchHit]


def run_query(
    conn: Connection,
    query: Query,
    embedding: Sequence[float],
    *,
    tenant: str,
    embedder_config: str,
    pool: int,
    top_k: int,
    text_variants: bool = True,
    reranker: Reranker | None = None,
    stats: dict[str, RerankStats] | None = None,
    wide: bool = False,
) -> tuple[dict[str, list[Kept]], Pools]:
    found = repository.search_chunks(
        conn,
        embedding=embedding,
        embedder_config=embedder_config,
        limit=max(pool, WIDE_POOL) if wide else pool,
        tenants=[tenant],
    )
    vector_hits = found[:pool]
    variants = {
        "vector": kept(
            as_results(vector_hits, [1 - h.distance for h in vector_hits]), query, top_k=top_k
        )
    }
    hybrid: list[SearchHit] = []
    for cfg in FTS_CONFIGS:
        for title in (False, True):
            name = f"fts-{cfg}{'+title' if title else ''}"
            fused_name = f"hybrid-{name[4:]}"
            if not text_variants and not (wide and fused_name == WIDE_HYBRID):
                continue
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
            fused = fuse(vector_hits, text)
            if fused_name == WIDE_HYBRID:
                hybrid = [r.hit for r in fused[:pool]]
            if text_variants:
                variants[name] = kept(as_results(text, [h.score for h in text]), query, top_k=top_k)
                variants[fused_name] = kept(fused, query, top_k=top_k)
    if reranker is not None and stats is not None:
        for config in RERANKS:
            name = f"{config.name}-vector"
            stats.setdefault(name, RerankStats())
            ranked = rerank_pool(reranker, query, vector_hits, config, stats[name])
            variants[name] = kept(ranked, query, top_k=top_k)
    return variants, Pools(vector_wide=list(found), hybrid=hybrid)


def wide_pass(
    reranker: Reranker,
    queries: Sequence[Query],
    runs: dict[str, dict[str, list[Kept]]],
    pools: dict[str, Pools],
    stats: dict[str, RerankStats],
    *,
    top_k: int,
) -> None:
    """`--wide`: the best rerank on the wide vector pool and on the hybrid pool. A variant
    joins `runs` and `stats` only once every query has it, so a failure leaves no half."""
    best = best_rerank(runs)
    print(f"Wide pass with {best.name} ({best.model}).")
    for pool_name, pick in (
        (f"vector{WIDE_POOL}", lambda p: p.vector_wide),
        ("hybrid", lambda p: p.hybrid),
    ):
        name = f"{best.name}-{pool_name}"
        stat = RerankStats()
        ranked = {
            q.id: kept(rerank_pool(reranker, q, pick(pools[q.id]), best, stat), q, top_k=top_k)
            for q in queries
        }
        for query_id, chunks in ranked.items():
            runs[query_id][name] = chunks
        stats[name] = stat
        print(f"  {name} (rerank tokens so far: {sum(s.tokens for s in stats.values())})")


def hits_and_kept(runs: dict[str, dict[str, list[Kept]]], name: str) -> tuple[int, int]:
    """Queries hit and expected chunks kept by one variant."""
    hit = sum(any(k.expected for k in variants[name]) for variants in runs.values())
    good = sum(k.relevant for variants in runs.values() for k in variants[name])
    return hit, good


def best_rerank(runs: dict[str, dict[str, list[Kept]]]) -> RerankConfig:
    """The rerank variant with the most queries hit, then the most expected chunks kept
    (ties: `RERANKS`' order)."""
    scored = [(hits_and_kept(runs, f"{c.name}-vector"), -i, c) for i, c in enumerate(RERANKS)]
    return max(scored, key=lambda item: (item[0], item[1]))[2]


def report(
    path: Path,
    queries: Sequence[Query],
    runs: dict[str, dict[str, list[Kept]]],
    meta: str,
    stats: dict[str, RerankStats] | None = None,
) -> None:
    names = list(next(iter(runs.values())))
    lines = [f"# Search comparison, {datetime.now():%Y-%m-%d %H:%M}", "", meta, "", "## Summary"]
    lines += ["", "| Variant | Queries hit | Expected chunks kept |", "|---|---|---|"]
    for name in names:
        hit, good = hits_and_kept(runs, name)
        lines.append(f"| {name} | {hit}/{len(queries)} | {good} |")
    if stats:
        lines += [
            "",
            "| Rerank variant | Calls | Median s | Max s | Tokens |",
            "|---|---|---|---|---|",
        ]
        for name, stat in stats.items():
            median = statistics.median(stat.seconds) if stat.seconds else 0.0
            longest = max(stat.seconds, default=0.0)
            lines.append(
                f"| {name} | {len(stat.seconds)} | {median:.2f} | {longest:.2f} | {stat.tokens} |"
            )
        lines += ["", f"Instruction (`…i` variants): «{RERANK_INSTRUCTION}»"]
    lines += ["", "| Query | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for q in queries:
        cells = []
        for name in names:
            first = next((k.rank for k in runs[q.id][name] if k.relevant), None)
            cells.append(f"{first}" if first else "-")
        lines.append(f"| {q.id} | " + " | ".join(cells) + " |")
    lines += ["", "(rank of the first expected chunk, `-`: none in the kept chunks;"]
    lines += ["✔ an expected chunk, · another chunk of an expected document)", ""]
    for q in queries:
        lines += [f"## {q.id}: “{q.query}”", "", "Expected: " + ", ".join(sorted(q.expected))]
        for name in names:
            lines += ["", f"**{name}**", ""]
            if not runs[q.id][name]:
                lines.append("(nothing)")
            for k in runs[q.id][name]:
                mark = "✔" if k.relevant else "·" if k.expected else " "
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
    parser.add_argument(
        "--rerank-only", action="store_true", help="skip the full-text and hybrid variants"
    )
    parser.add_argument(
        "--wide", action="store_true", help=f"the best rerank also on {WIDE_POOL} and hybrid"
    )
    parser.add_argument("--no-rerank", action="store_true", help="no rerank call (R4b-1a)")
    args = parser.parse_args()
    if args.no_rerank and (args.rerank_only or args.wide):
        sys.exit("--no-rerank excludes --rerank-only and --wide.")

    settings = Settings()
    url = settings.database_url.get_secret_value()
    print(f"Database host: {check_host(url, args.host)}")
    tenant, queries = load_queries(args.queries)
    pool = args.pool or pool_size(args.top_k)
    _, embedder_config = current_configs(settings)

    reranker = None
    if not args.no_rerank:
        if settings.voyage_api_key is None:
            sys.exit("Reranking needs VOYAGE_API_KEY (or pass --no-rerank).")
        limiter = (
            RateLimiter(
                requests_per_minute=settings.embedding_requests_per_minute,
                tokens_per_minute=settings.embedding_tokens_per_minute,
            )
            if settings.embedding_requests_per_minute or settings.embedding_tokens_per_minute
            else None
        )
        reranker = Reranker(
            api_key=settings.voyage_api_key.get_secret_value(),
            limiter=limiter,
            base_url=settings.voyage_base_url,
        )
    stats: dict[str, RerankStats] = {}
    runs: dict[str, dict[str, list[Kept]]] = {}
    pools: dict[str, Pools] = {}
    failure: str | None = None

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
            named = {k for q in queries for k in q.expected} | {
                key for q in queries for key, _ in (q.sections or ())
            }
            unknown = sorted(k for k in named if k not in keys)
            if unknown:
                sys.exit(f"Expected documents not in tenant {tenant}: {unknown}")
            print(f"Embedding {len(queries)} queries with {settings.embedding_model} (billed).")
            if reranker is not None:
                print(f"Reranking with {', '.join(sorted({c.model for c in RERANKS}))} (billed).")
            for q in queries:
                embedding = embed(embedder, q.query)
                runs[q.id], pools[q.id] = run_query(
                    conn,
                    q,
                    embedding,
                    tenant=tenant,
                    embedder_config=embedder_config,
                    pool=pool,
                    top_k=args.top_k,
                    text_variants=not args.rerank_only,
                    reranker=reranker,
                    stats=stats,
                    wide=args.wide,
                )
                tokens = sum(s.tokens for s in stats.values())
                print(f"  {q.id}" + (f" (rerank tokens so far: {tokens})" if reranker else ""))
        if reranker is not None and args.wide:
            wide_pass(reranker, queries, runs, pools, stats, top_k=args.top_k)
    except (RerankError, EmbeddingError) as error:
        # Keep what is done: the report covers the queries and variants completed.
        failure = str(error)
        print(f"Stopped: {failure}. Writing the report of what is done.")
    finally:
        db.close()
        close = getattr(embedder, "close", None)
        if close is not None:
            close()
        if reranker is not None:
            reranker.close()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"compare-{datetime.now():%Y%m%d-%H%M%S}.md"
    meta = (
        f"Tenant `{tenant}`, {embedder_config}, pool {pool}, top {args.top_k},"
        f" at most 2 per document, RRF k={RRF_K}."
    )
    done = [q for q in queries if q.id in runs]
    if failure is not None:
        meta += f" **Incomplete**: {len(done)} of {len(queries)} queries; stopped by: {failure}."
    if not done:
        sys.exit(f"Nothing to report: {failure}")
    report(path, done, runs, meta, stats)
    names = list(next(iter(runs.values())))
    for name in names:
        hit, good = hits_and_kept(runs, name)
        print(f"{name:24} hit {hit:2}/{len(done)}  expected chunks {good}")
    print(f"Report: {path}")
    if failure is not None:
        sys.exit(1)


if __name__ == "__main__":
    main()
