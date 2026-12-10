"""The rerank part of `scripts/compare_search.py` (R6a). Every request goes to an
`httpx2.MockTransport` playing Voyage's `POST /rerank`: no network, no cost."""

import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import httpx2
import pytest

from ayo_copilot.db.repository import SearchHit

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "compare_search.py"
PROSE = "El método de los 5 porqués pregunta por qué hasta llegar a la causa raíz del fallo."
JUNK = "1 ...... 3\n2 ...... 7\n3 ...... 12"


@pytest.fixture(scope="module")
def cs() -> ModuleType:
    spec = importlib.util.spec_from_file_location("compare_search", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["compare_search"] = module  # dataclasses look the module up
    spec.loader.exec_module(module)
    return module


def hit(
    text: str = PROSE, *, heading: str | None = "Análisis > 5 porqués", doc: str = "d1"
) -> SearchHit:
    return SearchHit(
        chunk_id=uuid4(),
        chunk_index=0,
        heading=heading,
        chunk_text=text,
        char_count=len(text),
        doc_id=doc,
        title=None,
        source_key=f"{doc}.md",
        tenant="ayo",
        embedder_outdated=False,
        distance=0.5,
    )


def answer(scores: dict[int, float], tokens: int = 120) -> httpx2.Response:
    data = [{"index": i, "relevance_score": s} for i, s in scores.items()]
    return httpx2.Response(
        200, json={"object": "list", "data": data, "usage": {"total_tokens": tokens}}
    )


class Api:
    """Plays one response per request (the last repeats) and records the requests."""

    def __init__(self, *responses: httpx2.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]

    def body(self, n: int = 0) -> dict[str, object]:
        return json.loads(self.requests[n].content)


class FakeLimiter:
    def __init__(self) -> None:
        self.acquired: list[int] = []
        self.settled: list[int] = []

    def acquire(self, tokens: int) -> object:
        self.acquired.append(tokens)
        return object()

    def settle(self, booking: object, tokens: int) -> None:
        self.settled.append(tokens)


def make(cs: ModuleType, api: Callable[[httpx2.Request], httpx2.Response], **kwargs: object):
    sleeps: list[float] = []
    client = httpx2.Client(transport=httpx2.MockTransport(api), base_url="https://voyage.test/v1")
    reranker = cs.Reranker(api_key="test-key", client=client, sleep=sleeps.append, **kwargs)
    return reranker, sleeps


def test_request_and_scores_in_the_documents_order(cs: ModuleType) -> None:
    api = Api(answer({1: 0.9, 0: 0.2}, tokens=57))
    reranker, sleeps = make(cs, api)

    call = reranker.rerank("cómo aplicar los 5 porqués", ["uno", "dos"], model="rerank-2.5")

    assert call.scores == [0.2, 0.9]
    assert call.tokens == 57
    request = api.requests[0]
    assert request.url.path == "/v1/rerank"
    assert request.headers["authorization"] == "Bearer test-key"
    assert api.body() == {
        "query": "cómo aplicar los 5 porqués",
        "documents": ["uno", "dos"],
        "model": "rerank-2.5",
    }
    assert sleeps == []


def test_no_documents_no_call(cs: ModuleType) -> None:
    api = Api(answer({}))
    reranker, _ = make(cs, api)

    assert reranker.rerank("q", [], model="rerank-3").scores == []
    assert api.requests == []


def test_rate_limited_then_answered(cs: ModuleType) -> None:
    api = Api(httpx2.Response(429), answer({0: 0.5}))
    reranker, sleeps = make(cs, api)

    assert reranker.rerank("q", ["uno"], model="rerank-3").scores == [0.5]
    assert sleeps == [cs.RATE_LIMIT_PAUSE_S]
    assert len(api.requests) == 2


def test_gives_up_after_the_tries(cs: ModuleType) -> None:
    api = Api(httpx2.Response(503))
    reranker, sleeps = make(cs, api)

    with pytest.raises(cs.RerankError, match="HTTP 503"):
        reranker.rerank("q", ["uno"], model="rerank-3")
    assert len(api.requests) == cs.RATE_LIMIT_TRIES
    assert len(sleeps) == cs.RATE_LIMIT_TRIES - 1


def test_refusal_is_not_retried(cs: ModuleType) -> None:
    api = Api(httpx2.Response(400, json={"detail": "bad model"}))
    reranker, sleeps = make(cs, api)

    with pytest.raises(cs.RerankError, match="HTTP 400"):
        reranker.rerank("secret query", ["secret chunk"], model="nope")
    assert sleeps == []


@pytest.mark.parametrize(
    "body",
    [
        {"data": [{"index": 0, "relevance_score": 0.1}, {"index": 0, "relevance_score": 0.2}]},
        {"data": [{"index": 5, "relevance_score": 0.1}], "usage": {"total_tokens": 1}},
        {"data": [{"index": 0, "relevance_score": 0.1}], "usage": {"total_tokens": 1}},
        {"data": "nope"},
    ],
    ids=["duplicate", "out-of-range", "missing", "malformed"],
)
def test_bad_answers(cs: ModuleType, body: dict[str, object]) -> None:
    api = Api(httpx2.Response(200, json=body))
    reranker, _ = make(cs, api)

    with pytest.raises(cs.RerankError) as error:
        reranker.rerank("secret query", ["uno", "dos"], model="rerank-3")
    assert "secret" not in str(error.value)


def test_paced_by_the_limiter_and_settled_with_voyages_count(cs: ModuleType) -> None:
    limiter = FakeLimiter()
    api = Api(answer({0: 0.5, 1: 0.4}, tokens=42))
    reranker, _ = make(cs, api, limiter=limiter)

    reranker.rerank("abcdef", ["abc", "abcdef"], model="rerank-3")

    # The estimate: query tokens (2) times documents (2) plus the documents' (1 + 2).
    assert limiter.acquired == [7]
    assert limiter.settled == [42]


def test_query_with_and_without_the_instruction(cs: ModuleType) -> None:
    assert cs.rerank_query("pasos del 8D", instruction=False) == "pasos del 8D"
    with_instruction = cs.rerank_query("pasos del 8D", instruction=True)
    assert with_instruction.startswith(cs.RERANK_INSTRUCTION)
    assert with_instruction.endswith("Consulta: pasos del 8D")


def test_rerank_text_is_the_embedded_text(cs: ModuleType) -> None:
    assert cs.rerank_text(hit(heading="A > B")) == f"A > B\n\n{PROSE}"
    assert cs.rerank_text(hit(heading=None)) == PROSE


def test_rerank_pool_drops_junk_and_orders_by_score(cs: ModuleType) -> None:
    first, junk, second, third = hit(doc="a"), hit(JUNK, doc="b"), hit(doc="c"), hit(doc="d")
    api = Api(answer({0: 0.1, 1: 0.8, 2: 0.1}, tokens=30))
    reranker, _ = make(cs, api)
    stats = cs.RerankStats()
    query = cs.Query(id="q", query="5 porqués", expected=frozenset())
    config = cs.RerankConfig("rerank25i", "rerank-2.5", instruction=True)

    results = cs.rerank_pool(reranker, query, [first, junk, second, third], config, stats)

    assert len(api.body()["documents"]) == 3  # the junk chunk is not sent
    assert api.body()["query"] == cs.rerank_query("5 porqués", instruction=True)
    # By score; the tie keeps the pool's order.
    assert [r.hit for r in results] == [second, first, third]
    assert [r.rank for r in results] == [1, 2, 3]
    assert results[0].similarity == 0.8
    assert stats.tokens == 30 and len(stats.seconds) == 1


def test_best_rerank_by_hits_then_kept_chunks(cs: ModuleType) -> None:
    def kept(expected: int) -> list[object]:
        return [cs.Kept(1, "x.md", None, None, 0.5, 0.5, True, True)] * expected

    names = [f"{c.name}-vector" for c in cs.RERANKS]
    runs = {
        "q1": {names[0]: kept(1), names[1]: kept(2), names[2]: kept(2)},
        "q2": {names[0]: kept(1), names[1]: kept(0), names[2]: kept(1)},
    }
    # names[0] and names[2] hit both queries; names[2] keeps more expected chunks.
    assert cs.best_rerank(runs) == cs.RERANKS[2]
    runs["q1"][names[2]] = kept(1)
    assert cs.best_rerank(runs) == cs.RERANKS[0]  # a tie: the first in RERANKS


class StubReranker:
    """Scores the documents in reverse order: the last document first."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int, str]] = []

    def rerank(self, query: str, documents: list[str], *, model: str) -> object:
        self.calls.append((query, len(documents), model))
        scores = [float(i) for i in range(len(documents))]
        return sys.modules["compare_search"].RerankCall(scores=scores, tokens=10, seconds=0.1)


@pytest.mark.parametrize("wide", [False, True])
def test_run_query_rerank_only(cs: ModuleType, monkeypatch: pytest.MonkeyPatch, wide: bool) -> None:
    found = [hit(doc=f"d{i}") for i in range(60)]
    limits: list[int] = []

    def search_chunks(conn: object, *, limit: int, **kwargs: object) -> list[SearchHit]:
        limits.append(limit)
        return found[:limit]

    fts_calls: list[tuple[str, bool]] = []

    def fts_hits(conn: object, *, cfg: str, title: bool, **kwargs: object) -> list[object]:
        fts_calls.append((cfg, title))
        return [cs.TextHit(**vars(found[30]), score=1.0)]

    monkeypatch.setattr(cs.repository, "search_chunks", search_chunks)
    monkeypatch.setattr(cs, "fts_hits", fts_hits)
    reranker = StubReranker()
    stats: dict[str, object] = {}
    query = cs.Query(id="q", query="5 porqués", expected=frozenset({"d19.md"}))

    variants, pools = cs.run_query(
        None,
        query,
        [0.0],
        tenant="ayo",
        embedder_config="voyage/voyage-4/1024",
        pool=20,
        top_k=5,
        text_variants=False,
        reranker=reranker,
        stats=stats,
        wide=wide,
    )

    assert list(variants) == ["vector"] + [f"{c.name}-vector" for c in cs.RERANKS]
    assert limits == [cs.WIDE_POOL if wide else 20]
    assert [c[1] for c in reranker.calls] == [20, 20, 20]
    assert [c[2] for c in reranker.calls] == [c.model for c in cs.RERANKS]
    # The stub puts the pool's last chunk (d19, expected) first.
    assert variants["rerank3-vector"][0].source_key == "d19.md"
    assert variants["rerank3-vector"][0].expected
    assert set(stats) == {f"{c.name}-vector" for c in cs.RERANKS}
    if wide:
        assert fts_calls == [("spanish", True)]  # only the hybrid --wide reranks
        assert len(pools.vector_wide) == cs.WIDE_POOL
        # Fused by RRF: the full-text hit (rank 1, outside the vector pool) is in it.
        assert found[30].chunk_id in {h.chunk_id for h in pools.hybrid}
        assert len(pools.hybrid) == 20
    else:
        assert fts_calls == []
        assert pools.hybrid == []


def test_a_big_pool_is_split_and_scores_keep_the_documents_order(cs: ModuleType) -> None:
    def api(request: httpx2.Request) -> httpx2.Response:
        documents = json.loads(request.content)["documents"]
        # Each document's score is its own number: the split must not move it.
        return answer({i: float(d) for i, d in enumerate(documents)}, tokens=len(documents))

    seen: list[int] = []

    def recording(request: httpx2.Request) -> httpx2.Response:
        seen.append(len(json.loads(request.content)["documents"]))
        return api(request)

    reranker, _ = make(cs, recording, max_request_tokens=10)
    documents = [str(i) * 9 for i in range(1, 8)]  # (query + doc) ~4 estimated tokens each

    call = reranker.rerank("q", documents, model="rerank-2.5")

    assert seen == [2, 2, 2, 1]
    assert call.scores == [float(d) for d in documents]
    assert call.tokens == 7


def test_a_failed_wide_pass_leaves_the_first_pass_whole(cs: ModuleType) -> None:
    class Failing:
        def rerank(self, query: str, documents: list[str], *, model: str) -> object:
            raise cs.RerankError("Rerank failed: HTTP 429")

    query = cs.Query(id="q", query="5 porqués", expected=frozenset())
    names = [f"{c.name}-vector" for c in cs.RERANKS]
    runs = {"q": {"vector": [], **{n: [] for n in names}}}
    stats = {n: cs.RerankStats() for n in names}
    pools = {"q": cs.Pools(vector_wide=[hit()], hybrid=[hit()])}

    with pytest.raises(cs.RerankError):
        cs.wide_pass(Failing(), [query], runs, pools, stats, top_k=5)

    assert set(runs["q"]) == {"vector", *names}
    assert set(stats) == set(names)
