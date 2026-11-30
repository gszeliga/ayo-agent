import hashlib
import logging
import math
import random
import struct
import time
from collections.abc import Callable, Sequence
from typing import Protocol, runtime_checkable

import httpx2

from ayo_copilot.config import Settings
from ayo_copilot.ingestion.rate_limit import Booking, RateLimiter
from ayo_copilot.retry_after import parse_retry_after

# Voyage answers these with "retry after a brief wait"; other 4xx need a fixed request.
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
# Backoff without Retry-After: full jitter, up to 1, 2, 4, ... seconds, never above this.
MAX_BACKOFF_SECONDS = 30.0
# A query waits for someone (search, a copilot turn): it gives up sooner than an upload.
QUERY_RETRY_BUDGET_SECONDS = 10.0
# What `probe` embeds: one short word, so a health check costs about one token.
PROBE_TEXT = "ping"
# Characters per token for `estimate_tokens`. Spanish and English Markdown run nearer 4
# with Voyage's tokenizer; 3 overestimates, so a capped batch stays under the cap.
CHARS_PER_TOKEN = 3

logger = logging.getLogger(__name__)


def estimate_tokens(text: str) -> int:
    """A cautious token count without the provider's tokenizer (`CHARS_PER_TOKEN`)."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def plan_batches(texts: Sequence[str], *, max_count: int, max_tokens: int | None) -> list[range]:
    """Split `texts`, in order, into consecutive batches of at most `max_count` texts and,
    when `max_tokens` is set, at most `max_tokens` estimated tokens. A text that alone
    exceeds `max_tokens` gets a batch of its own rather than failing."""
    batches: list[range] = []
    start, tokens = 0, 0
    for index, text in enumerate(texts):
        cost = estimate_tokens(text) if max_tokens is not None else 0
        full = index - start == max_count or (
            max_tokens is not None and index > start and tokens + cost > max_tokens
        )
        if full:
            batches.append(range(start, index))
            start, tokens = index, 0
        tokens += cost
    if start < len(texts):
        batches.append(range(start, len(texts)))
    return batches


class EmbeddingError(Exception):
    """The provider could not embed the texts. The message never holds the key or the texts."""


@runtime_checkable
class Embedder(Protocol):
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]:
        """One search query, embedded for comparison with the documents' vectors. Providers
        with asymmetric models embed it differently from a document (Voyage: `input_type`)."""
        ...


class FakeEmbedder:
    """Deterministic unit vectors derived from a hash of each text. No network; for tests."""

    def __init__(self, *, dimensions: int) -> None:
        self.dimensions = dimensions
        self.calls: list[list[str]] = []
        self.query_calls: list[str] = []

    def probe(self, *, timeout_seconds: float) -> None:
        """Always answers: there is no provider to reach."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        self.calls.append(list(texts))
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """The same vector as the text embedded as a document, so a test can find a chunk by
        its own text; recorded in `query_calls`, not `calls`."""
        self.query_calls.append(text)
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        # Expand the text's hash into enough bytes, two per component, mapped to [-1, 1].
        seed = text.encode()
        raw = b"".join(
            hashlib.sha256(seed + i.to_bytes(4, "big")).digest()
            for i in range(math.ceil(self.dimensions * 2 / 32))
        )
        values = [
            v / 32767.5 - 1
            for v in struct.unpack(f">{self.dimensions}H", raw[: self.dimensions * 2])
        ]
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]


class VoyageEmbedder:
    """Thin client for Voyage's `POST /embeddings`, with batching, retries and an optional
    rate limiter (`limiter`: document batches wait for a slot; queries, the probe and
    retries are counted but never wait)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimensions: int,
        batch_size: int,
        max_retries: int,
        batch_max_tokens: int | None = None,
        limiter: RateLimiter | None = None,
        timeout_seconds: float = 30.0,
        retry_budget_seconds: float = 60.0,
        base_url: str = "https://api.voyageai.com/v1",
        client: httpx2.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        """`clock` measures the retry budget, `sleep` waits between attempts, `wall_clock`
        (Unix time) reads `Retry-After` dates; all injectable for tests."""
        self.model = model
        self.dimensions = dimensions
        self.batch_size = batch_size
        self.batch_max_tokens = batch_max_tokens
        self.limiter = limiter
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self.retry_budget_seconds = retry_budget_seconds
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client or httpx2.Client(base_url=base_url, timeout=timeout_seconds)
        self._sleep = sleep
        self._clock = clock
        self._wall_clock = wall_clock

    def close(self) -> None:
        self._client.close()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """One request per batch (`plan_batches`: `batch_size` texts, `batch_max_tokens`
        estimated tokens), sent one after another; vectors in input order."""
        vectors: list[list[float]] = []
        for batch in plan_batches(
            texts, max_count=self.batch_size, max_tokens=self.batch_max_tokens
        ):
            vectors.extend(self._embed_batch(texts[batch.start : batch.stop]))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """Sent with `input_type: "query"`: Voyage prepends its own retrieval prompt, so there
        is no prefix to configure here. Same retries and errors as `embed_documents`, within
        a shorter budget (`QUERY_RETRY_BUDGET_SECONDS`)."""
        payload = self._payload([text], input_type="query")
        response = self._post_with_retries(
            payload,
            tokens=estimate_tokens(text),
            max_retries=self.max_retries,
            budget_seconds=min(self.retry_budget_seconds, QUERY_RETRY_BUDGET_SECONDS),
        )
        (vector,) = self._parse(response, expected=1)
        return vector

    def probe(self, *, timeout_seconds: float) -> None:
        """Whether the provider embeds right now: one request for one short word, with its
        own timeout and no retries. Raises EmbeddingError, as `embed_documents` does."""
        payload = self._payload([PROBE_TEXT])
        response = self._post_with_retries(
            payload,
            tokens=estimate_tokens(PROBE_TEXT),
            max_retries=0,
            budget_seconds=0.0,
            timeout=timeout_seconds,
        )
        self._parse(response, expected=1)

    def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        response = self._post_with_retries(
            self._payload(texts),
            tokens=sum(map(estimate_tokens, texts)),
            max_retries=self.max_retries,
            budget_seconds=self.retry_budget_seconds,
            paced=True,
        )
        return self._parse(response, expected=len(texts))

    def _payload(self, texts: Sequence[str], *, input_type: str = "document") -> dict[str, object]:
        return {
            "input": list(texts),
            "model": self.model,
            "input_type": input_type,
            "output_dimension": self.dimensions,
            "output_dtype": "float",
            # A chunk longer than the context is a chunker bug; fail instead of embedding a prefix.
            "truncation": False,
        }

    def _post_with_retries(
        self,
        payload: dict[str, object],
        *,
        tokens: int,
        max_retries: int,
        budget_seconds: float,
        timeout: float | None = None,
        paced: bool = False,
    ) -> httpx2.Response:
        """Retries 429, 5xx and transport errors: after `Retry-After` when the answer has
        one, else with backoff; never past `max_retries` or a wait ending past the budget.
        `timeout` None means the client's (in httpx2, None itself would mean none).

        With a limiter, every attempt counts `tokens` (an estimate, replaced by Voyage's
        `usage` on success); a `paced` request's first attempt waits for its slot, and the
        budget starts after that wait."""
        request_timeout = httpx2.USE_CLIENT_DEFAULT if timeout is None else timeout
        started = self._clock()
        for attempt in range(max_retries + 1):
            retry_after: float | None = None
            booking = self._book(tokens, wait=paced and attempt == 0)
            if attempt == 0:
                started = self._clock()
            try:
                response = self._client.post(
                    "/embeddings", json=payload, headers=self._headers, timeout=request_timeout
                )
            except httpx2.TransportError as exc:
                # The exception text is dropped: it can quote the request.
                failure, retryable = f"unreachable ({type(exc).__name__})", True
            else:
                if response.status_code == 200:
                    self._settle(booking, response)
                    return response
                # The response body is dropped: a 4xx `detail` can echo the input.
                failure = f"returned HTTP {response.status_code}"
                retryable = response.status_code in RETRYABLE_STATUS
                retry_after = parse_retry_after(
                    response.headers.get("retry-after"), now=self._wall_clock()
                )
            delay = self._retry_delay(attempt, retry_after) if retryable else None
            if (
                delay is None
                or attempt == max_retries
                or self._clock() - started + delay >= budget_seconds
            ):
                attempts = f", after {attempt + 1} attempts" if attempt else ""
                raise EmbeddingError(f"Embedding provider {failure}{attempts}") from None
            # Metadata only: the failure is a status or an exception type.
            logger.warning(
                "Embedding request failed (%s); retry %d of %d in %.1f s%s",
                failure,
                attempt + 1,
                max_retries,
                delay,
                " (Retry-After)" if retry_after is not None else "",
            )
            self._sleep(delay)
        raise AssertionError("unreachable")

    def _book(self, tokens: int, *, wait: bool) -> Booking | None:
        if self.limiter is None:
            return None
        return self.limiter.acquire(tokens) if wait else self.limiter.record(tokens)

    def _settle(self, booking: Booking | None, response: httpx2.Response) -> None:
        """Count Voyage's `usage.total_tokens` instead of the estimate, when it sent one."""
        if booking is None or self.limiter is None:
            return
        try:
            used = response.json()["usage"]["total_tokens"]
        except (ValueError, KeyError, TypeError):
            return
        if isinstance(used, int) and not isinstance(used, bool) and used >= 0:
            self.limiter.settle(booking, used)

    @staticmethod
    def _retry_delay(attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return retry_after
        # Full jitter: up to 1, 2, 4, ... seconds, capped.
        return random.uniform(0.1, min(MAX_BACKOFF_SECONDS, 2.0**attempt))

    def _parse(self, response: httpx2.Response, *, expected: int) -> list[list[float]]:
        try:
            items = response.json()["data"]
            by_index = {item["index"]: item["embedding"] for item in items}
            vectors = [by_index[i] for i in range(expected)]
        except (ValueError, KeyError, TypeError):
            raise EmbeddingError("Embedding provider returned a malformed response") from None
        if len(items) != expected or any(
            not isinstance(v, list) or len(v) != self.dimensions for v in vectors
        ):
            raise EmbeddingError("Embedding provider returned a malformed response")
        return vectors


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_provider == "fake":
        return FakeEmbedder(dimensions=settings.embedding_dimensions)
    assert settings.voyage_api_key is not None  # enforced by Settings
    return VoyageEmbedder(
        api_key=settings.voyage_api_key.get_secret_value(),
        model=settings.embedding_model,
        dimensions=settings.embedding_dimensions,
        batch_size=settings.embedding_batch_size,
        batch_max_tokens=settings.embedding_batch_max_tokens,
        limiter=(
            RateLimiter(
                requests_per_minute=settings.embedding_requests_per_minute,
                tokens_per_minute=settings.embedding_tokens_per_minute,
            )
            if settings.embedding_requests_per_minute or settings.embedding_tokens_per_minute
            else None
        ),
        max_retries=settings.embedding_max_retries,
        timeout_seconds=settings.embedding_timeout_seconds,
        retry_budget_seconds=settings.embedding_retry_budget_seconds,
        base_url=settings.voyage_base_url,
    )
