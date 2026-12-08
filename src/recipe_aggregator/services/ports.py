from collections.abc import Iterator
from typing import Protocol


class Source(Protocol):
    """Джерело сирих записів для конвеєра обробки рецептів."""

    name: str

    def read(self) -> Iterator[dict[str, object]]: ...
