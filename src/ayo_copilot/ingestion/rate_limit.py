"""A per-minute rate limiter for the embedding provider (Voyage's free tier: few requests
and tokens a minute).

Requests book a slot in a sliding 60 s window. A document batch waits for the earliest
slot where it fits (`acquire`); a query or a retry is counted at once and never waits
(`record`). Slots are booked under a lock and in order, so parallel uploads (worker
threads) queue instead of overtaking each other; nobody sleeps while holding the lock.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

WINDOW_SECONDS = 60.0

logger = logging.getLogger(__name__)


@dataclass
class Booking:
    """One request in the window: when it starts and how many tokens it counts for."""

    at: float
    tokens: int
    wait: float = 0.0


class RateLimiter:
    def __init__(
        self,
        *,
        requests_per_minute: int | None,
        tokens_per_minute: int | None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.requests_per_minute = requests_per_minute
        self.tokens_per_minute = tokens_per_minute
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._bookings: list[Booking] = []

    def acquire(self, tokens: int) -> Booking:
        """Book the earliest slot where a request of `tokens` fits, after every slot
        already booked, then sleep until it. A request bigger than the token limit gets a
        window of its own."""
        with self._lock:
            now = self._clock()
            self._forget_before(now)
            at = max([now, *(b.at for b in self._bookings)])
            while not self._fits(at, tokens):
                at = min(b.at for b in self._in_window(at)) + WINDOW_SECONDS
            booking = Booking(at=at, tokens=tokens, wait=at - now)
            self._bookings.append(booking)
        if booking.wait > 0:
            # Metadata only: a delay and a token estimate.
            logger.info(
                "Embedding rate limit: waiting %.1f s for a request of ~%d tokens",
                booking.wait,
                tokens,
            )
            self._sleep(booking.wait)
        return booking

    def record(self, tokens: int) -> Booking:
        """Count a request starting now, without waiting (queries, retries)."""
        with self._lock:
            now = self._clock()
            self._forget_before(now)
            booking = Booking(at=now, tokens=tokens)
            self._bookings.append(booking)
        return booking

    def settle(self, booking: Booking, tokens: int) -> None:
        """Replace a booking's estimate with the provider's own count."""
        with self._lock:
            booking.tokens = tokens

    def _forget_before(self, now: float) -> None:
        self._bookings = [b for b in self._bookings if b.at > now - WINDOW_SECONDS]

    def _in_window(self, at: float) -> list[Booking]:
        return [b for b in self._bookings if at - WINDOW_SECONDS < b.at <= at]

    def _fits(self, at: float, tokens: int) -> bool:
        window = self._in_window(at)
        if not window:
            return True
        if self.requests_per_minute is not None and len(window) + 1 > self.requests_per_minute:
            return False
        used = sum(b.tokens for b in window)
        return self.tokens_per_minute is None or used + tokens <= self.tokens_per_minute
