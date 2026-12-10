import time
from collections.abc import Callable

import httpx

from recipe_aggregator.errors import SourceError
from recipe_aggregator.sources.api import ApiSource, make_client
from recipe_aggregator.sources.http_client import (
    RetryPolicy,
    get_with_retries,
)

BASE_URL = "http://127.0.0.1:8099"
REQUEST_COUNT = 200


def measure(
    control: httpx.Client,
    label: str,
    action: Callable[[], str],
) -> None:
    """Вимірює час та кількість запитів і з'єднань."""
    control.get("/reset").raise_for_status()

    start = time.perf_counter()

    try:
        result = action()
    except SourceError as exc:
        cause = exc.__cause__

        result = (
            f"SourceError <- {type(cause).__name__}" if cause is not None else f"SourceError: {exc}"
        )

    elapsed = time.perf_counter() - start

    response = control.get("/stats")
    response.raise_for_status()
    stats: dict[str, object] = response.json()

    print(
        f"{label:<24} | "
        f"{stats['requests']:>4} | "
        f"{stats['connections']:>4} | "
        f"{elapsed:>8.3f} | "
        f"{result}",
        flush=True,
    )


def read_recipes() -> str:
    """Отримує всі рецепти посторінково."""
    with make_client(BASE_URL) as client:
        recipes = list(ApiSource(client).read())

    return f"{len(recipes)} recipes"


def request_status(path: str) -> str:
    """Перевіряє повторні спроби HTTP-запитів."""
    policy = RetryPolicy(jitter=0.0)

    with make_client(BASE_URL) as client:
        response = get_with_retries(client, path, policy)

    return f"HTTP {response.status_code}"


def request_timeout() -> str:
    """Перевіряє перевищення таймауту читання."""
    policy = RetryPolicy(attempts=2, jitter=0.0)

    with make_client(BASE_URL) as client:
        client.timeout = httpx.Timeout(
            connect=3.0,
            read=2.0,
            write=10.0,
            pool=3.0,
        )

        response = get_with_retries(client, "/slow", policy)

    return f"HTTP {response.status_code}"


def read_broken_json() -> str:
    """Перевіряє обробку пошкодженого JSON."""
    with make_client(BASE_URL) as client:
        list(ApiSource(client, path="/broken").read())

    return "Unexpected success"


def request_one(client: httpx.Client) -> None:
    """Виконує один запит до API."""
    response = client.get(
        "/recipes",
        params={"page": 1, "per_page": 1},
    )
    response.raise_for_status()


def shared_client() -> str:
    """Виконує 200 запитів одним клієнтом."""
    with make_client(BASE_URL) as client:
        for _ in range(REQUEST_COUNT):
            request_one(client)

    return "OK"


def separate_clients() -> str:
    """Створює окремий клієнт для кожного запиту."""
    for _ in range(REQUEST_COUNT):
        with make_client(BASE_URL) as client:
            request_one(client)

    return "OK"


def main() -> None:
    with make_client(BASE_URL) as control:
        print("=== HTTP API scenarios ===")
        print(f"{'Scenario':<24} | {'Req.':>4} | {'Conn':>4} | {'Time, s':>8} | Result")
        print("-" * 95)

        measure(control, "Pagination", read_recipes)
        measure(
            control,
            "500, 500, 200",
            lambda: request_status("/flaky"),
        )
        measure(
            control,
            "429 Retry-After",
            lambda: request_status("/throttled"),
        )
        measure(
            control,
            "404 Not Found",
            lambda: request_status("/missing"),
        )
        measure(control, "ReadTimeout", request_timeout)
        measure(control, "Broken JSON", read_broken_json)

        print("\n=== Connection reuse ===")

        measure(control, "One client (200)", shared_client)
        measure(control, "200 clients", separate_clients)


if __name__ == "__main__":
    main()
