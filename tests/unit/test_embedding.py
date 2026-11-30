import json
import logging
import math
from collections.abc import Callable

import httpx2
import pytest

from ayo_copilot.ingestion.embedding import (
    MAX_BACKOFF_SECONDS,
    QUERY_RETRY_BUDGET_SECONDS,
    Embedder,
    EmbeddingError,
    FakeEmbedder,
    VoyageEmbedder,
    build_embedder,
    estimate_tokens,
    plan_batches,
)
from ayo_copilot.ingestion.rate_limit import RateLimiter
from tests.unit.test_config import make_settings

API_KEY = "sk-secret-voyage-key"
SECRET_TEXT = "Contenido confidencial del cliente: presión de sellado 4,2 bar"

Handler = Callable[[httpx2.Request], httpx2.Response]


def vectors_response(request: httpx2.Request, dimensions: int = 4) -> httpx2.Response:
    """Answers like Voyage: one vector per input, with its index, in reverse order."""
    inputs = json.loads(request.content)["input"]
    data = [
        {"object": "embedding", "index": i, "embedding": [float(i)] * dimensions}
        for i in range(len(inputs))
    ]
    return httpx2.Response(
        200, json={"object": "list", "data": data[::-1], "model": "voyage-4", "usage": {}}
    )


def make_voyage(
    handler: Handler,
    *,
    batch_size: int = 128,
    batch_max_tokens: int | None = None,
    limiter: RateLimiter | None = None,
    max_retries: int = 3,
    dimensions: int = 4,
    sleeps: list[float] | None = None,
    clock: "FakeClock | None" = None,
    retry_budget_seconds: float = 60.0,
) -> VoyageEmbedder:
    client = httpx2.Client(
        transport=httpx2.MockTransport(handler), base_url="https://voyage.test/v1"
    )
    return VoyageEmbedder(
        api_key=API_KEY,
        model="voyage-4",
        dimensions=dimensions,
        batch_size=batch_size,
        batch_max_tokens=batch_max_tokens,
        limiter=limiter,
        max_retries=max_retries,
        client=client,
        retry_budget_seconds=retry_budget_seconds,
        sleep=clock.sleep if clock else (sleeps.append if sleeps is not None else lambda _: None),
        clock=clock.monotonic if clock else lambda: 0.0,
        wall_clock=clock.time if clock else lambda: WALL_START,
    )


WALL_START = 1_700_000_000.0


class FakeClock:
    """Time that moves only when the embedder sleeps; records every wait."""

    def __init__(self) -> None:
        self.elapsed = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.elapsed += seconds

    def monotonic(self) -> float:
        return self.elapsed

    def time(self) -> float:
        return WALL_START + self.elapsed


def rate_limited(retry_after: str | None = None) -> httpx2.Response:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return httpx2.Response(429, headers=headers, json={"detail": SECRET_TEXT})


def scripted(*failures: httpx2.Response) -> Handler:
    """Answers the failures in order, then vectors."""
    remaining = iter(failures)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return next(remaining, None) or vectors_response(request)

    return handler


# --- FakeEmbedder -------------------------------------------------------------


def test_fake_is_deterministic_and_has_the_configured_dimension() -> None:
    first = FakeEmbedder(dimensions=16).embed_documents(["uno", "dos"])
    second = FakeEmbedder(dimensions=16).embed_documents(["uno", "dos"])

    assert first == second
    assert [len(v) for v in first] == [16, 16]
    assert first[0] != first[1]


def test_fake_vectors_are_unit_length() -> None:
    (vector,) = FakeEmbedder(dimensions=1024).embed_documents(["Guía de inspección"])

    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0)


def test_fake_records_calls() -> None:
    fake = FakeEmbedder(dimensions=8)
    fake.embed_documents(["a", "b"])
    fake.embed_documents(["c"])

    assert fake.calls == [["a", "b"], ["c"]]


def test_fake_returns_empty_list_without_recording_a_call() -> None:
    fake = FakeEmbedder(dimensions=8)

    assert fake.embed_documents([]) == []
    assert fake.calls == []


def test_fake_query_matches_the_same_text_as_a_document_and_is_recorded_apart() -> None:
    fake = FakeEmbedder(dimensions=8)
    (as_document,) = FakeEmbedder(dimensions=8).embed_documents(["¿Cómo se sella?"])

    assert fake.embed_query("¿Cómo se sella?") == as_document
    assert (fake.query_calls, fake.calls) == (["¿Cómo se sella?"], [])


def test_both_implementations_satisfy_the_protocol() -> None:
    assert isinstance(FakeEmbedder(dimensions=8), Embedder)
    assert isinstance(make_voyage(vectors_response), Embedder)


# --- VoyageEmbedder: request shape and batching -------------------------------


def test_request_shape() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return vectors_response(request)

    make_voyage(handler).embed_documents(["uno", "dos"])

    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == "https://voyage.test/v1/embeddings"
    assert request.headers["authorization"] == f"Bearer {API_KEY}"
    assert json.loads(request.content) == {
        "input": ["uno", "dos"],
        "model": "voyage-4",
        "input_type": "document",
        "output_dimension": 4,
        "output_dtype": "float",
        "truncation": False,
    }


def test_vectors_are_returned_in_input_order() -> None:
    vectors = make_voyage(vectors_response).embed_documents(["a", "b", "c"])

    assert vectors == [[0.0] * 4, [1.0] * 4, [2.0] * 4]


def test_splits_inputs_into_batches() -> None:
    batches: list[list[str]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        batches.append(json.loads(request.content)["input"])
        return vectors_response(request)

    texts = [f"t{i}" for i in range(5)]
    vectors = make_voyage(handler, batch_size=2).embed_documents(texts)

    assert batches == [["t0", "t1"], ["t2", "t3"], ["t4"]]
    assert len(vectors) == 5
    # Indexes restart in each batch; the result is still in input order.
    assert vectors[2] == [0.0] * 4


def test_estimate_tokens_rounds_up_at_three_characters_per_token() -> None:
    assert [estimate_tokens(t) for t in ("", "abc", "abcd", "x" * 30)] == [0, 1, 2, 10]


def batches(texts: list[str], *, max_count: int, max_tokens: int | None) -> list[list[str]]:
    return [
        texts[b.start : b.stop]
        for b in plan_batches(texts, max_count=max_count, max_tokens=max_tokens)
    ]


def test_plan_batches_by_count_only() -> None:
    texts = ["x" * 300] * 5  # 100 estimated tokens each; no token cap

    assert [len(b) for b in batches(texts, max_count=2, max_tokens=None)] == [2, 2, 1]


def test_plan_batches_by_tokens() -> None:
    texts = ["x" * 300] * 5  # 100 estimated tokens each

    # 250 tokens: two texts (200) fit, a third (300) does not; exactly at the cap fits.
    assert [len(b) for b in batches(texts, max_count=128, max_tokens=250)] == [2, 2, 1]
    assert [len(b) for b in batches(texts, max_count=128, max_tokens=300)] == [3, 2]


def test_plan_batches_closes_at_whichever_limit_comes_first() -> None:
    texts = ["x" * 30] * 4 + ["x" * 600] * 2  # 10 tokens each, then 200 each

    assert [len(b) for b in batches(texts, max_count=3, max_tokens=250)] == [3, 2, 1]


def test_plan_batches_gives_a_text_over_the_cap_its_own_batch() -> None:
    texts = ["a" * 30, "b" * 3000, "c" * 30]  # 10, 1000, 10 tokens

    assert batches(texts, max_count=128, max_tokens=100) == [["a" * 30], ["b" * 3000], ["c" * 30]]


def test_plan_batches_of_nothing_is_empty() -> None:
    assert plan_batches([], max_count=128, max_tokens=100) == []


def test_splits_inputs_into_batches_by_estimated_tokens() -> None:
    sent: list[list[str]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content)["input"])
        return vectors_response(request)

    texts = [f"{i}" * 300 for i in range(5)]  # 100 estimated tokens each
    vectors = make_voyage(handler, batch_max_tokens=250).embed_documents(texts)

    assert [len(b) for b in sent] == [2, 2, 1]
    assert [t for b in sent for t in b] == texts
    # Indexes restart in each batch; the result is still in input order.
    assert vectors == [[0.0] * 4, [1.0] * 4, [0.0] * 4, [1.0] * 4, [0.0] * 4]


# --- Rate limiter (K10) ----------------------------------------------------------


def make_limiter(
    clock: FakeClock, *, requests: int | None = None, tokens: int | None = None
) -> RateLimiter:
    return RateLimiter(
        requests_per_minute=requests,
        tokens_per_minute=tokens,
        clock=clock.monotonic,
        sleep=clock.sleep,
    )


def with_usage(total_tokens: object) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        response = vectors_response(request)
        body = response.json()
        body["usage"] = {"total_tokens": total_tokens}
        return httpx2.Response(200, json=body)

    return handler


def test_document_batches_wait_for_their_slot() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock, tokens=250)
    texts = ["x" * 300] * 3  # 100 estimated tokens each
    voyage = make_voyage(vectors_response, batch_max_tokens=200, limiter=limiter, clock=clock)

    vectors = voyage.embed_documents(texts)

    # Two requests: 200 tokens, then 100 (200 + 100 > 250): it waits a whole window.
    assert len(vectors) == 3
    assert clock.sleeps == [60.0]


def test_the_wait_for_a_slot_does_not_use_up_the_retry_budget() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock, requests=1)
    limiter.acquire(1)  # the window is full for 60 s
    voyage = make_voyage(
        scripted(rate_limited("5")), limiter=limiter, clock=clock, retry_budget_seconds=10.0
    )

    vectors = voyage.embed_documents(["a"])

    # 60 s for the slot, then the retry 5 s later: within the 10 s budget from the first try.
    assert len(vectors) == 1
    assert clock.sleeps == [60.0, 5.0]


def test_retries_are_counted_but_do_not_wait_for_a_slot() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock, requests=2)
    voyage = make_voyage(scripted(rate_limited("1")), limiter=limiter, clock=clock)

    voyage.embed_documents(["a"])

    # The first try and its retry both count: a new batch now waits for the first to leave.
    assert clock.sleeps == [1.0]
    voyage.embed_documents(["b"])
    assert clock.sleeps == [1.0, 59.0]


def test_queries_and_the_probe_never_wait_but_count() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock, requests=1)
    voyage = make_voyage(vectors_response, limiter=limiter, clock=clock)
    voyage.embed_documents(["a"])

    voyage.embed_query("¿presión de sellado?")
    voyage.probe(timeout_seconds=5.0)

    assert clock.sleeps == []
    voyage.embed_documents(["b"])
    assert clock.sleeps == [60.0]


def test_voyages_token_count_replaces_the_estimate() -> None:
    clock = FakeClock()
    limiter = make_limiter(clock, tokens=250)
    voyage = make_voyage(with_usage(50), limiter=limiter, clock=clock)

    voyage.embed_documents(["x" * 600])  # 200 estimated, 50 counted by Voyage
    voyage.embed_documents(["x" * 600])

    assert clock.sleeps == []


@pytest.mark.parametrize("total_tokens", [None, "50", -1, True])
def test_a_missing_or_odd_token_count_keeps_the_estimate(total_tokens: object) -> None:
    clock = FakeClock()
    limiter = make_limiter(clock, tokens=250)
    voyage = make_voyage(with_usage(total_tokens), limiter=limiter, clock=clock)

    voyage.embed_documents(["x" * 600])
    voyage.embed_documents(["x" * 600])

    assert clock.sleeps == [60.0]


def test_build_embedder_adds_a_limiter_only_when_a_limit_is_set() -> None:
    plain = build_embedder(make_settings(embedding_provider="voyage", voyage_api_key=API_KEY))
    paced = build_embedder(
        make_settings(
            embedding_provider="voyage",
            voyage_api_key=API_KEY,
            embedding_requests_per_minute=3,
            embedding_tokens_per_minute=9000,
        )
    )

    assert isinstance(plain, VoyageEmbedder) and plain.limiter is None
    assert isinstance(paced, VoyageEmbedder) and paced.limiter is not None
    assert (paced.limiter.requests_per_minute, paced.limiter.tokens_per_minute) == (3, 9000)
    plain.close()
    paced.close()


def test_build_embedder_passes_the_token_cap() -> None:
    settings = make_settings(
        embedding_provider="voyage", voyage_api_key=API_KEY, embedding_batch_max_tokens=8000
    )

    embedder = build_embedder(settings)

    assert isinstance(embedder, VoyageEmbedder)
    assert embedder.batch_max_tokens == 8000
    embedder.close()


def test_empty_input_makes_no_request() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("no request expected")

    assert make_voyage(handler).embed_documents([]) == []


def test_query_is_sent_as_one_input_of_type_query() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return vectors_response(request)

    vector = make_voyage(handler).embed_query("¿Qué hago si el sellado falla?")

    (request,) = requests
    assert vector == [0.0] * 4
    assert json.loads(request.content) == {
        "input": ["¿Qué hago si el sellado falla?"],
        "model": "voyage-4",
        "input_type": "query",
        "output_dimension": 4,
        "output_dtype": "float",
        "truncation": False,
    }


def test_query_retries_like_documents_and_maps_failures() -> None:
    responses = iter([httpx2.Response(503)])
    sleeps: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        return next(responses, None) or vectors_response(request)

    assert make_voyage(handler, sleeps=sleeps).embed_query("a") == [0.0] * 4
    assert len(sleeps) == 1

    def failing(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(401, json={"detail": SECRET_TEXT})

    with pytest.raises(EmbeddingError, match="HTTP 401") as raised:
        make_voyage(failing).embed_query(SECRET_TEXT)
    assert SECRET_TEXT not in str(raised.value)


def test_query_rejects_a_malformed_answer() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"data": []})

    with pytest.raises(EmbeddingError, match="malformed"):
        make_voyage(handler).embed_query("a")


# --- VoyageEmbedder: retries ---------------------------------------------------


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retries_rate_limits_and_server_errors(status: int) -> None:
    responses = iter([httpx2.Response(status, json={"detail": "busy"})] * 2)
    sleeps: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        return next(responses, None) or vectors_response(request)

    vectors = make_voyage(handler, sleeps=sleeps).embed_documents(["a"])

    assert vectors == [[0.0] * 4]
    assert len(sleeps) == 2
    assert all(s > 0 for s in sleeps)


def test_retries_timeouts_and_connection_errors() -> None:
    errors = iter([httpx2.ReadTimeout("slow"), httpx2.ConnectError("refused")])

    def handler(request: httpx2.Request) -> httpx2.Response:
        error = next(errors, None)
        if error is not None:
            raise error
        return vectors_response(request)

    assert make_voyage(handler).embed_documents(["a"]) == [[0.0] * 4]


def test_backoff_grows_exponentially() -> None:
    sleeps: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503)

    with pytest.raises(EmbeddingError):
        make_voyage(handler, max_retries=3, sleeps=sleeps).embed_documents(["a"])

    # Full jitter: each wait is at most 1, 2, 4 seconds.
    assert len(sleeps) == 3
    assert [s <= cap for s, cap in zip(sleeps, [1, 2, 4], strict=True)] == [True] * 3


def test_gives_up_after_max_retries() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return httpx2.Response(429)

    with pytest.raises(EmbeddingError, match="429"):
        make_voyage(handler, max_retries=2).embed_documents(["a"])

    assert calls == 3


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_does_not_retry_client_errors(status: int) -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return httpx2.Response(status, json={"detail": "bad"})

    with pytest.raises(EmbeddingError, match=str(status)):
        make_voyage(handler).embed_documents(["a"])

    assert calls == 1


# --- VoyageEmbedder: malformed responses ---------------------------------------


@pytest.mark.parametrize(
    ("body", "texts"),
    [
        ({"data": []}, ["a"]),
        ({"data": [{"index": 0, "embedding": [1.0, 2.0]}]}, ["a"]),
        (
            {"data": [{"index": 0, "embedding": [1.0] * 4}, {"index": 0, "embedding": [1.0] * 4}]},
            ["a", "b"],
        ),
        ({"data": [{"index": 0, "embedding": "nope"}]}, ["a"]),
        ({"unexpected": True}, ["a"]),
    ],
    ids=["missing-vector", "wrong-dimension", "duplicate-index", "not-a-list", "no-data"],
)
def test_rejects_malformed_responses(body: dict[str, object], texts: list[str]) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=body)

    with pytest.raises(EmbeddingError):
        make_voyage(handler).embed_documents(texts)


def test_rejects_non_json_response() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, text="<html>gateway</html>")

    with pytest.raises(EmbeddingError):
        make_voyage(handler).embed_documents(["a"])


# --- VoyageEmbedder: no leaks --------------------------------------------------


@pytest.mark.parametrize(
    "failure",
    [
        lambda r: httpx2.Response(400, json={"detail": f"bad input: {SECRET_TEXT} {API_KEY}"}),
        lambda r: httpx2.Response(503, text=SECRET_TEXT),
        lambda r: httpx2.Response(200, json={"data": [], "echo": SECRET_TEXT}),
    ],
    ids=["client-error", "server-error", "malformed"],
)
def test_errors_leak_neither_key_nor_content(failure: Handler) -> None:
    with pytest.raises(EmbeddingError) as excinfo:
        make_voyage(failure, max_retries=1).embed_documents([SECRET_TEXT])

    error = excinfo.value
    for text in (str(error), repr(error)):
        assert API_KEY not in text
        assert SECRET_TEXT not in text
    # No chained exception would be printed in a traceback.
    assert error.__cause__ is None
    assert error.__context__ is None or error.__suppress_context__


def test_transport_error_leaks_nothing() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError(f"refused {API_KEY}")

    with pytest.raises(EmbeddingError) as excinfo:
        make_voyage(handler, max_retries=0).embed_documents([SECRET_TEXT])

    assert API_KEY not in str(excinfo.value)
    assert excinfo.value.__suppress_context__


def test_waits_for_retry_after_in_seconds() -> None:
    clock = FakeClock()

    vectors = make_voyage(scripted(rate_limited("7")), clock=clock).embed_documents(["a"])

    assert vectors == [[0.0] * 4]
    assert clock.sleeps == [7.0]


def test_waits_for_retry_after_as_an_http_date() -> None:
    clock = FakeClock()
    # WALL_START is 2023-11-14 22:13:20 UTC: 12 seconds later.
    handler = scripted(rate_limited("Tue, 14 Nov 2023 22:13:32 GMT"))

    make_voyage(handler, clock=clock).embed_documents(["a"])

    assert clock.sleeps == [12.0]


def test_unreadable_retry_after_falls_back_to_backoff() -> None:
    clock = FakeClock()

    make_voyage(scripted(rate_limited("soon")), clock=clock).embed_documents(["a"])

    assert len(clock.sleeps) == 1
    assert 0 < clock.sleeps[0] <= 1


def test_backoff_is_capped() -> None:
    clock = FakeClock()

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503)

    with pytest.raises(EmbeddingError):
        make_voyage(
            handler, max_retries=8, clock=clock, retry_budget_seconds=1000.0
        ).embed_documents(["a"])

    assert len(clock.sleeps) == 8
    assert max(clock.sleeps) <= MAX_BACKOFF_SECONDS


def test_gives_up_when_the_next_wait_would_end_past_the_budget() -> None:
    clock = FakeClock()
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return rate_limited("40")

    with pytest.raises(EmbeddingError, match=r"^Embedding provider returned HTTP 429, after 2 "):
        make_voyage(handler, max_retries=6, clock=clock).embed_documents(["a"])

    # 40 s fits in the 60 s budget; a second 40 s wait would end at 80 s.
    assert (calls, clock.sleeps) == (2, [40.0])


def test_a_retry_after_longer_than_the_budget_fails_at_once() -> None:
    clock = FakeClock()

    with pytest.raises(EmbeddingError, match=r"^Embedding provider returned HTTP 429$"):
        make_voyage(scripted(rate_limited("120")), clock=clock).embed_documents(["a"])

    assert clock.sleeps == []


def test_queries_have_a_shorter_budget_than_documents() -> None:
    wait = str(QUERY_RETRY_BUDGET_SECONDS + 5)
    clock = FakeClock()

    with pytest.raises(EmbeddingError, match="HTTP 429"):
        make_voyage(scripted(rate_limited(wait)), clock=clock).embed_query("a")
    assert clock.sleeps == []

    make_voyage(scripted(rate_limited(wait)), clock=clock).embed_documents(["a"])
    assert clock.sleeps == [float(wait)]


def test_each_retry_logs_one_warning_without_key_or_content(
    caplog: pytest.LogCaptureFixture,
) -> None:
    handler = scripted(rate_limited("3"), httpx2.Response(503))

    with caplog.at_level(logging.DEBUG, logger="ayo_copilot.ingestion.embedding"):
        make_voyage(handler, clock=FakeClock()).embed_documents([SECRET_TEXT])

    records = [r for r in caplog.records if r.name == "ayo_copilot.ingestion.embedding"]
    assert [r.levelno for r in records] == [logging.WARNING] * 2
    first, second = (r.getMessage() for r in records)
    assert (
        first == "Embedding request failed (returned HTTP 429); retry 1 of 3 in 3.0 s (Retry-After)"
    )
    assert second.startswith("Embedding request failed (returned HTTP 503); retry 2 of 3 in ")
    for message in (first, second):
        assert SECRET_TEXT not in message and API_KEY not in message


def test_transport_errors_log_only_the_exception_type(caplog: pytest.LogCaptureFixture) -> None:
    errors = iter([httpx2.ConnectError(f"refused {SECRET_TEXT}")])

    def handler(request: httpx2.Request) -> httpx2.Response:
        error = next(errors, None)
        if error is not None:
            raise error
        return vectors_response(request)

    with caplog.at_level(logging.WARNING, logger="ayo_copilot.ingestion.embedding"):
        make_voyage(handler, clock=FakeClock()).embed_documents(["a"])

    (record,) = [r for r in caplog.records if r.name == "ayo_copilot.ingestion.embedding"]
    assert record.getMessage().startswith("Embedding request failed (unreachable (ConnectError))")
    assert SECRET_TEXT not in record.getMessage()


# --- build_embedder ------------------------------------------------------------


def test_build_fake_embedder() -> None:
    embedder = build_embedder(make_settings(embedding_provider="fake", embedding_dimensions=32))

    assert isinstance(embedder, FakeEmbedder)
    assert len(embedder.embed_documents(["x"])[0]) == 32


def test_build_voyage_embedder_uses_settings() -> None:
    embedder = build_embedder(
        make_settings(
            embedding_model="voyage-4-lite",
            embedding_dimensions=512,
            embedding_batch_size=64,
            embedding_timeout_seconds=12.5,
            embedding_max_retries=4,
            embedding_retry_budget_seconds=45.0,
            voyage_base_url="https://voyage.test/v1",
        )
    )

    assert isinstance(embedder, VoyageEmbedder)
    assert embedder.model == "voyage-4-lite"
    assert embedder.dimensions == 512
    assert embedder.batch_size == 64
    assert embedder.timeout_seconds == 12.5
    assert (embedder.max_retries, embedder.retry_budget_seconds) == (4, 45.0)
    embedder.close()


# --- probe ----------------------------------------------------------------------


def test_probe_sends_one_request_for_one_word_with_its_own_timeout() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return vectors_response(request)

    make_voyage(handler).probe(timeout_seconds=5.0)

    (request,) = requests
    assert json.loads(request.content)["input"] == ["ping"]
    assert request.extensions["timeout"] == {
        "connect": 5.0,
        "read": 5.0,
        "write": 5.0,
        "pool": 5.0,
    }


def test_probe_fails_at_once_without_retrying() -> None:
    calls: list[httpx2.Request] = []
    sleeps: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(503, json={"detail": SECRET_TEXT})

    with pytest.raises(EmbeddingError) as raised:
        make_voyage(handler, max_retries=3, sleeps=sleeps).probe(timeout_seconds=5.0)

    assert (len(calls), sleeps) == (1, [])
    assert str(raised.value) == "Embedding provider returned HTTP 503"


def test_probe_reports_a_timeout_without_the_exception_text() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout(f"slow {API_KEY}")

    with pytest.raises(EmbeddingError) as raised:
        make_voyage(handler).probe(timeout_seconds=5.0)

    assert str(raised.value) == "Embedding provider unreachable (ReadTimeout)"


def test_probe_rejects_a_malformed_answer() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return vectors_response(request, dimensions=3)

    with pytest.raises(EmbeddingError, match="malformed"):
        make_voyage(handler, dimensions=4).probe(timeout_seconds=5.0)


def test_normal_calls_keep_the_client_timeout() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return vectors_response(request)

    client = httpx2.Client(
        transport=httpx2.MockTransport(handler), base_url="https://voyage.test/v1", timeout=30.0
    )
    embedder = VoyageEmbedder(
        api_key=API_KEY, model="voyage-4", dimensions=4, batch_size=8, max_retries=0, client=client
    )
    embedder.embed_documents(["a"])

    assert requests[0].extensions["timeout"]["read"] == 30.0


def test_fake_probe_always_succeeds() -> None:
    FakeEmbedder(dimensions=4).probe(timeout_seconds=0.001)
