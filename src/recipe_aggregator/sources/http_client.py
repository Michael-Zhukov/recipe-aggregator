from __future__ import annotations

import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import isfinite

import httpx

from recipe_aggregator.errors import SourceError

DEFAULT_TIMEOUT = httpx.Timeout(
    connect=3.0,
    read=10.0,
    write=10.0,
    pool=3.0,
)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Політика повторних спроб HTTP-запитів."""

    attempts: int = 4
    backoff_base: float = 0.5
    backoff_max: float = 8.0
    jitter: float = 0.1
    max_retry_after: float = 60.0

    def __post_init__(self) -> None:
        """Перевіряє коректність кількості спроб."""
        if self.attempts < 1:
            raise ValueError("attempts must be at least 1")

    def delay(self, attempt: int) -> float:
        """Експоненційна затримка з випадковим зсувом."""
        raw = min(
            self.backoff_base * 2.0 ** (attempt - 1),
            self.backoff_max,
        )
        return min(
            raw + random.uniform(0.0, self.jitter * raw),
            self.backoff_max,
        )


def retry_after(response: httpx.Response) -> float | None:
    """Обробляє Retry-After у секундах або у форматі дати."""
    value = response.headers.get("Retry-After")

    if value is None:
        return None

    try:
        seconds = float(value)
        return max(0.0, seconds) if isfinite(seconds) else None
    except ValueError:
        pass

    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)

    return max(
        0.0,
        (moment - datetime.now(UTC)).total_seconds(),
    )


def get_with_retries(
    client: httpx.Client,
    url: str,
    policy: RetryPolicy,
    params: Mapping[str, str | int] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> httpx.Response:
    """Виконує GET-запит із повторними спробами."""
    last_error: Exception | None = None

    for attempt in range(1, policy.attempts + 1):
        try:
            response = client.get(url, params=params)

        except httpx.TransportError as exc:
            last_error = exc

            if attempt == policy.attempts:
                break

            sleep(policy.delay(attempt))
            continue

        if response.status_code not in RETRYABLE_STATUS:
            if response.is_error:
                raise SourceError(f"{url} -> HTTP {response.status_code}")

            return response

        last_error = None

        if attempt == policy.attempts:
            break

        delay = retry_after(response)

        if delay is None:
            delay = policy.delay(attempt)
        elif delay > policy.max_retry_after:
            raise SourceError("Retry-After exceeds maximum allowed delay")

        sleep(delay)

    raise SourceError(f"{url}: вичерпано {policy.attempts} спроб") from last_error
