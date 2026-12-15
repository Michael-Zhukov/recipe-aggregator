from collections.abc import Iterable, Iterator
from typing import Protocol

from recipe_aggregator.domain.models import Recipe


class Source(Protocol):
    """Джерело сирих записів для конвеєра обробки рецептів."""

    name: str

    def read(self) -> Iterator[dict[str, object]]: ...


class RecipeRepository(Protocol):
    """Інтерфейс сховища рецептів."""

    def add_many(self, recipes: Iterable[Recipe]) -> int: ...

    def count(self) -> int: ...

    def by_category(self, category: str) -> list[Recipe]: ...

    def top_categories(self, limit: int = 5) -> list[tuple[str, int]]: ...

    def average_cooking_time(self) -> float | None: ...
