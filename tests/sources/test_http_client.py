from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from recipe_aggregator.errors import SourceError
from recipe_aggregator.sources.http_client import (
    RetryPolicy,
    get_with_retries,
    retry_after,
)


def client_returning(
    *responses: httpx.Response | httpx.TransportError,
) -> tuple[httpx.Client, list[httpx.Request]]:
    """Імітує послідовність HTTP-відповідей."""
    queue = list(responses)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)

        item = queue.pop(0) if len(queue) > 1 else queue[0]

        if isinstance(item, httpx.TransportError):
            raise item

        return item

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api.test",
    )

    return client, seen


def test_success_without_retry() -> None:
    client, seen = client_returning(httpx.Response(200))
    waits: list[float] = []

    with client:
        response = get_with_retries(client, "/recipes", RetryPolicy(), sleep=waits.append)

    assert response.status_code == 200
    assert len(seen) == 1
    assert waits == []


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retryable_status(status: int) -> None:
    client, seen = client_returning(
        httpx.Response(status),
        httpx.Response(200),
    )
    waits: list[float] = []
    policy = RetryPolicy(jitter=0.0)

    with client:
        response = get_with_retries(client, "/recipes", policy, sleep=waits.append)

    assert response.status_code == 200
    assert len(seen) == 2
    assert waits == [0.5]


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_permanent_error_is_not_retried(status: int) -> None:
    client, seen = client_returning(httpx.Response(status))
    waits: list[float] = []

    with client, pytest.raises(SourceError, match=str(status)):
        get_with_retries(client, "/recipes", RetryPolicy(), sleep=waits.append)

    assert len(seen) == 1
    assert waits == []


@pytest.mark.parametrize(
    "error_type",
    [httpx.ConnectError, httpx.ReadTimeout],
)
def test_network_error_is_retried(
    error_type: type[httpx.TransportError],
) -> None:
    client, seen = client_returning(
        error_type("temporary error"),
        httpx.Response(200),
    )
    waits: list[float] = []
    policy = RetryPolicy(jitter=0.0)

    with client:
        response = get_with_retries(client, "/recipes", policy, sleep=waits.append)

    assert response.status_code == 200
    assert len(seen) == 2
    assert waits == [0.5]


@pytest.mark.parametrize(
    "error_type",
    [httpx.ConnectError, httpx.ReadTimeout],
)
def test_network_error_preserves_cause(
    error_type: type[httpx.TransportError],
) -> None:
    error = error_type("network failure")
    client, seen = client_returning(error)
    waits: list[float] = []
    policy = RetryPolicy(attempts=3, jitter=0.0)

    with client, pytest.raises(SourceError) as exc:
        get_with_retries(client, "/recipes", policy, sleep=waits.append)

    assert exc.value.__cause__ is error
    assert len(seen) == 3
    assert waits == [0.5, 1.0]


def test_retry_attempts_exhausted() -> None:
    client, seen = client_returning(httpx.Response(503))
    waits: list[float] = []
    policy = RetryPolicy(attempts=3, jitter=0.0)

    with client, pytest.raises(SourceError):
        get_with_retries(client, "/recipes", policy, sleep=waits.append)

    assert len(seen) == 3
    assert waits == [0.5, 1.0]


def test_backoff_grows_exponentially() -> None:
    client, seen = client_returning(
        httpx.Response(500),
        httpx.Response(500),
        httpx.Response(200),
    )
    waits: list[float] = []
    policy = RetryPolicy(jitter=0.0)

    with client:
        get_with_retries(client, "/recipes", policy, sleep=waits.append)

    assert len(seen) == 3
    assert waits == [0.5, 1.0]


def test_backoff_has_upper_limit() -> None:
    policy = RetryPolicy(
        backoff_base=0.5,
        backoff_max=8.0,
        jitter=0.0,
    )

    assert [policy.delay(n) for n in range(1, 8)] == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


def test_jitter_is_bounded() -> None:
    policy = RetryPolicy(jitter=0.1)

    for _ in range(20):
        assert 0.5 <= policy.delay(1) <= 0.55
        assert policy.delay(10) <= 8.0


@pytest.mark.parametrize("seconds", [0, 1, 3])
def test_retry_after_has_priority(seconds: int) -> None:
    client, seen = client_returning(
        httpx.Response(429, headers={"Retry-After": str(seconds)}),
        httpx.Response(200),
    )
    waits: list[float] = []

    with client:
        get_with_retries(client, "/recipes", RetryPolicy(), sleep=waits.append)

    assert len(seen) == 2
    assert waits == [float(seconds)]


def test_retry_after_http_date() -> None:
    future = datetime.now(UTC) + timedelta(seconds=60)
    header = format_datetime(future, usegmt=True)

    client, seen = client_returning(
        httpx.Response(503, headers={"Retry-After": header}),
        httpx.Response(200),
    )
    waits: list[float] = []

    with client:
        get_with_retries(client, "/recipes", RetryPolicy(), sleep=waits.append)

    assert len(seen) == 2
    assert len(waits) == 1
    assert 0 < waits[0] <= 60


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("10", 10.0),
        ("0", 0.0),
        ("-5", 0.0),
        ("invalid", None),
        ("nan", None),
        ("inf", None),
    ],
)
def test_retry_after_values(
    header: str,
    expected: float | None,
) -> None:
    response = httpx.Response(429, headers={"Retry-After": header})

    assert retry_after(response) == expected


def test_retry_after_missing_header() -> None:
    assert retry_after(httpx.Response(429)) is None


def test_retry_after_past_date() -> None:
    past = datetime.now(UTC) - timedelta(seconds=60)
    response = httpx.Response(
        429,
        headers={"Retry-After": format_datetime(past, usegmt=True)},
    )

    assert retry_after(response) == 0.0


@pytest.mark.parametrize("attempts", [0, -1])
def test_retry_policy_rejects_invalid_attempts(
    attempts: int,
) -> None:
    with pytest.raises(ValueError, match="attempts must be at least 1"):
        RetryPolicy(attempts=attempts)


def test_retry_after_exceeds_limit() -> None:
    client, seen = client_returning(
        httpx.Response(
            429,
            headers={"Retry-After": "3600"},
        ),
        httpx.Response(200),
    )

    waits: list[float] = []
    policy = RetryPolicy(max_retry_after=60.0)

    with (
        client,
        pytest.raises(
            SourceError,
            match="Retry-After exceeds maximum allowed delay",
        ),
    ):
        get_with_retries(
            client,
            "/recipes",
            policy,
            sleep=waits.append,
        )

    assert len(seen) == 1
    assert waits == []
