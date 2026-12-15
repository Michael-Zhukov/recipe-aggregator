from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator

import httpx

from recipe_aggregator.errors import SourceError
from recipe_aggregator.sources.http_client import (
    DEFAULT_TIMEOUT,
    RetryPolicy,
    get_with_retries,
)

logger = logging.getLogger(__name__)

DEFAULT_PER_PAGE = 100
MAX_PAGES = 1000


def make_client(
    base_url: str,
    token: str = "",
    transport: httpx.BaseTransport | None = None,
) -> httpx.Client:
    """Створює HTTP-клієнт для отримання рецептів."""
    headers = {
        "Accept": "application/json",
        "User-Agent": "recipe-aggregator/0.1",
    }

    if token:
        headers["Authorization"] = f"Bearer {token}"

    return httpx.Client(
        base_url=base_url,
        headers=headers,
        timeout=DEFAULT_TIMEOUT,
        transport=transport,
    )


class ApiSource:
    """Джерело рецептів із зовнішнього HTTP-API."""

    name = "api"

    def __init__(
        self,
        client: httpx.Client,
        path: str = "/recipes",
        per_page: int = DEFAULT_PER_PAGE,
        policy: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_pages: int = MAX_PAGES,
    ) -> None:
        self._client = client
        self._path = path
        self._per_page = per_page
        self._policy = policy if policy is not None else RetryPolicy()
        self._sleep = sleep
        self._max_pages = max_pages

    def _fetch_page(self, page: int) -> list[dict[str, object]]:
        """Отримує та перевіряє одну сторінку рецептів."""
        response = get_with_retries(
            client=self._client,
            url=self._path,
            policy=self._policy,
            params={
                "page": page,
                "per_page": self._per_page,
            },
            sleep=self._sleep,
        )

        try:
            payload: object = response.json()
        except ValueError as exc:
            raise SourceError(f"{self._path}: некоректний JSON") from exc

        raw_items: object = payload.get("items") if isinstance(payload, dict) else payload

        if not isinstance(raw_items, list):
            raise SourceError(f"{self._path}: неочікувана структура відповіді")

        items: list[dict[str, object]] = []

        for item in raw_items:
            if not isinstance(item, dict) or not all(isinstance(key, str) for key in item):
                raise SourceError(f"{self._path}: некоректний запис рецепта")

            items.append(dict(item))

        return items

    def read(self) -> Iterator[dict[str, object]]:
        """Ліниво читає рецепти сторінка за сторінкою."""
        for page in range(1, self._max_pages + 1):
            items = self._fetch_page(page)

            if not items:
                logger.info(
                    "сторінка %d порожня — читання завершено",
                    page,
                )
                return

            logger.debug(
                "сторінка %d: %d рецептів",
                page,
                len(items),
            )

            yield from items

        raise SourceError(f"перевищено межу в {self._max_pages} сторінок")
