import json

import httpx
import pytest

from recipe_aggregator.errors import SourceError
from recipe_aggregator.services.ports import Source
from recipe_aggregator.sources.api import ApiSource, make_client


def recipe(index: int) -> dict[str, object]:
    """Створює тестовий запис рецепта."""
    return {
        "title": f"рецепт {index}",
        "category": "супи",
        "cooking_time": 30,
        "main_ingredient": "картопля",
    }


def pages_client(
    *payloads: object,
) -> tuple[httpx.Client, list[httpx.Request]]:
    """Імітує посторінкові відповіді API."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        index = len(seen)
        seen.append(request)
        return httpx.Response(200, json=payloads[index])

    client = make_client(
        "http://api.test",
        transport=httpx.MockTransport(handler),
    )

    return client, seen


def test_client_timeouts() -> None:
    client, _ = pages_client([])

    with client:
        assert client.timeout.connect == 3.0
        assert client.timeout.read == 10.0
        assert client.timeout.write == 10.0
        assert client.timeout.pool == 3.0


@pytest.mark.parametrize("token", ["test-secret-token", ""])
def test_authorization_header(token: str) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    with make_client(
        "http://api.test",
        token=token,
        transport=httpx.MockTransport(handler),
    ) as client:
        list(ApiSource(client).read())

    assert len(seen) == 1
    assert seen[0].headers["Accept"] == "application/json"
    assert seen[0].headers["User-Agent"] == "recipe-aggregator/0.1"

    if token:
        assert seen[0].headers["Authorization"] == f"Bearer {token}"
    else:
        assert "Authorization" not in seen[0].headers


@pytest.mark.parametrize("wrapped", [True, False])
def test_paginated_reading(wrapped: bool) -> None:
    pages = [
        [recipe(1), recipe(2)],
        [recipe(3)],
        [],
    ]

    payloads: list[object] = [{"items": page} if wrapped else page for page in pages]

    client, seen = pages_client(*payloads)

    with client:
        source: Source = ApiSource(client, per_page=2)
        result = list(source.read())

    assert result == [recipe(1), recipe(2), recipe(3)]
    assert source.name == "api"
    assert len(seen) == 3

    assert [r.url.params["page"] for r in seen] == ["1", "2", "3"]

    assert all(r.url.params["per_page"] == "2" for r in seen)


def test_reading_is_lazy() -> None:
    client, seen = pages_client(
        {"items": [recipe(1), recipe(2)]},
        {"items": [recipe(3)]},
        {"items": []},
    )

    with client:
        iterator = ApiSource(client).read()

        assert seen == []

        assert next(iterator) == recipe(1)
        assert len(seen) == 1

        assert next(iterator) == recipe(2)
        assert len(seen) == 1

        assert next(iterator) == recipe(3)
        assert len(seen) == 2

        with pytest.raises(StopIteration):
            next(iterator)

    assert len(seen) == 3


def test_empty_response() -> None:
    client, seen = pages_client({"items": []})

    with client:
        assert list(ApiSource(client).read()) == []

    assert len(seen) == 1


def test_broken_json_is_not_retried() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"not valid JSON")

    with (
        make_client(
            "http://api.test",
            transport=httpx.MockTransport(handler),
        ) as client,
        pytest.raises(SourceError) as exc,
    ):
        list(ApiSource(client).read())

    assert isinstance(exc.value.__cause__, json.JSONDecodeError)
    assert len(seen) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"items": "invalid"},
        123,
        {"items": [123]},
        ["invalid recipe"],
        {},
        {"items": None},
    ],
)
def test_invalid_response_structure(payload: object) -> None:
    client, seen = pages_client(payload)

    with client, pytest.raises(SourceError):
        list(ApiSource(client).read())

    assert len(seen) == 1


def test_max_pages_limit() -> None:
    client, seen = pages_client(
        {"items": [recipe(1)]},
        {"items": [recipe(2)]},
    )

    with client, pytest.raises(SourceError):
        list(ApiSource(client, max_pages=2).read())

    assert len(seen) == 2
