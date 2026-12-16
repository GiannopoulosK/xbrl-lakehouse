import logging
import random
import time
from collections.abc import Callable

import httpx

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
# Failures that may pass on their own. Others, such as a URL without a scheme
# (UnsupportedProtocol) or a proxy refusing the connection, fail the same way
# every time, so they are raised at once.
RETRYABLE_ERRORS: tuple[type[httpx.TransportError], ...] = (
    httpx.TimeoutException,
    httpx.NetworkError,
    httpx.RemoteProtocolError,
)


class RateLimiter:
    """Spaces calls at least 1 / max_per_second seconds apart."""

    def __init__(
        self,
        *,
        max_per_second: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_per_second <= 0:
            raise ValueError("max_per_second must be positive")
        self._interval = 1.0 / max_per_second
        self._clock = clock
        self._sleep = sleep
        self._next_allowed = 0.0

    def wait(self) -> None:
        now = self._clock()
        if now < self._next_allowed:
            self._sleep(self._next_allowed - now)
            now = self._next_allowed
        self._next_allowed = now + self._interval


class RetryPolicy:
    """Exponential backoff with full jitter. A Retry-After header takes precedence."""

    def __init__(
        self,
        *,
        max_retries: int,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        rng: random.Random | None = None,
    ) -> None:
        self.max_retries = max_retries
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._rng = rng or random.Random()

    @staticmethod
    def parse_retry_after(*, value: str | None) -> float | None:
        """Retry-After in seconds. HTTP-date values are ignored in favour of backoff."""
        if value is None:
            return None
        try:
            seconds = float(value)
        except ValueError:
            return None
        return seconds if seconds >= 0 else None

    def delay(self, *, attempt: int, retry_after: float | None = None) -> float:
        """Seconds to wait before retry number `attempt` (counting from 1)."""
        if retry_after is not None:
            return min(retry_after, self._max_delay)
        ceiling = min(self._base_delay * 2 ** (attempt - 1), self._max_delay)
        return self._rng.uniform(0, ceiling)


class HttpAdapter:
    """Sends GET requests through the rate limiter, retrying transient failures.
    Shared by the integrations that download over HTTP (SEC, filings.xbrl.org).

    Returns the final response, whatever its status: mapping statuses to errors is
    the client's job. Raises the httpx error if the network still fails after the
    last retry, and at once for an error that retrying would not fix.
    """

    def __init__(
        self,
        *,
        client: httpx.Client,
        limiter: RateLimiter,
        retry: RetryPolicy,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._limiter = limiter
        self._retry = retry
        self._sleep = sleep

    def get(self, *, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        attempt = 0
        while True:
            self._limiter.wait()
            try:
                response = self._client.get(url, headers=headers)
            except RETRYABLE_ERRORS as exc:
                if attempt >= self._retry.max_retries:
                    raise
                attempt += 1
                wait = self._retry.delay(attempt=attempt)
                logger.warning(
                    "GET %s failed (%s); retry %d in %.1fs", url, exc, attempt, wait
                )
                self._sleep(wait)
                continue

            if (
                response.status_code not in RETRYABLE_STATUS_CODES
                or attempt >= self._retry.max_retries
            ):
                return response
            attempt += 1
            wait = self._retry.delay(
                attempt=attempt,
                retry_after=self._retry.parse_retry_after(
                    value=response.headers.get("Retry-After")
                ),
            )
            logger.warning(
                "GET %s returned %d; retry %d in %.1fs",
                url,
                response.status_code,
                attempt,
                wait,
            )
            self._sleep(wait)

    def close(self) -> None:
        self._client.close()
