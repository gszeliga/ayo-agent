"""The embedding rate limiter: slots in a sliding 60 s window, in order, thread-safe."""

import logging
import threading

import pytest

from ayo_copilot.ingestion.rate_limit import WINDOW_SECONDS, RateLimiter


class FakeTime:
    """A clock that only moves when someone sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make_limiter(
    time: FakeTime, *, requests: int | None = None, tokens: int | None = None
) -> RateLimiter:
    return RateLimiter(
        requests_per_minute=requests,
        tokens_per_minute=tokens,
        clock=time.clock,
        sleep=time.sleep,
    )


def test_requests_within_the_limits_do_not_wait() -> None:
    time = FakeTime()
    limiter = make_limiter(time, requests=3, tokens=9000)

    waits = [limiter.acquire(3000).wait for _ in range(3)]

    assert waits == [0.0, 0.0, 0.0]
    assert time.sleeps == []


def test_waits_at_the_request_limit_until_the_oldest_leaves_the_window() -> None:
    time = FakeTime()
    limiter = make_limiter(time, requests=2)
    limiter.acquire(1)
    time.now += 10
    limiter.acquire(1)

    booking = limiter.acquire(1)

    # The first request left the window 60 s after it started: 50 s from now.
    assert booking.wait == pytest.approx(50.0)
    assert time.sleeps == [pytest.approx(50.0)]


def test_waits_at_the_token_limit() -> None:
    time = FakeTime()
    limiter = make_limiter(time, tokens=9000)
    limiter.acquire(6000)

    # 6000 + 4000 > 9000: the next one waits for the first to leave the window.
    assert limiter.acquire(4000).wait == pytest.approx(WINDOW_SECONDS)
    # Right after, 4000 + 5000 fits.
    assert limiter.acquire(5000).wait == 0.0


def test_slots_are_booked_in_order() -> None:
    time = FakeTime()
    limiter = make_limiter(time, tokens=9000)
    limiter.acquire(8000)
    limiter.acquire(8000)  # waits 60 s (the clock moves)

    # A small request after a waiting big one does not slip in before it.
    third = limiter.acquire(100)

    assert time.now == pytest.approx(1060.0)
    assert third.wait == 0.0
    assert third.at >= 1060.0


def test_the_providers_count_frees_capacity() -> None:
    time = FakeTime()
    limiter = make_limiter(time, tokens=9000)
    booking = limiter.acquire(8000)

    limiter.settle(booking, 3000)

    assert limiter.acquire(5000).wait == 0.0


def test_a_request_over_the_token_limit_gets_the_window_to_itself() -> None:
    time = FakeTime()
    limiter = make_limiter(time, tokens=9000)
    limiter.acquire(100)

    big = limiter.acquire(20_000)

    assert big.wait == pytest.approx(WINDOW_SECONDS)
    # And the next one waits for it to leave the window.
    assert limiter.acquire(100).wait == pytest.approx(WINDOW_SECONDS)


def test_recorded_requests_count_but_never_wait() -> None:
    time = FakeTime()
    limiter = make_limiter(time, requests=1)
    limiter.acquire(10)

    recorded = limiter.record(10)

    assert recorded.wait == 0.0
    assert time.sleeps == []
    # Both now count: the next paced request waits a full window from the second.
    time.now += 5
    assert limiter.acquire(10).wait == pytest.approx(55.0)


def test_a_wait_is_logged_with_metadata_only(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="ayo_copilot.ingestion.rate_limit")
    time = FakeTime()
    limiter = make_limiter(time, requests=1)
    limiter.acquire(10)

    limiter.acquire(7886)

    assert caplog.messages == ["Embedding rate limit: waiting 60.0 s for a request of ~7886 tokens"]


def test_parallel_requests_never_exceed_the_limits() -> None:
    """Real threads, a shared fake clock: the booked slots respect the limits."""
    time = FakeTime()
    lock = threading.Lock()

    def sleep(seconds: float) -> None:  # sleeping does not move the shared clock here
        with lock:
            time.sleeps.append(seconds)

    limiter = RateLimiter(
        requests_per_minute=3, tokens_per_minute=9000, clock=time.clock, sleep=sleep
    )
    bookings = []

    def upload() -> None:
        booking = limiter.acquire(4000)
        with lock:
            bookings.append(booking)

    threads = [threading.Thread(target=upload) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    starts = sorted(b.at for b in bookings)
    assert len(starts) == 8
    for start in starts:
        window = [b for b in bookings if start - WINDOW_SECONDS < b.at <= start]
        assert len(window) <= 3
        assert sum(b.tokens for b in window) <= 9000
