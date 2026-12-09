import json
from collections.abc import Iterator
from pathlib import Path

import pytest


class FakeSource:
    """Підставне джерело даних для тестування."""

    def __init__(
        self,
        rows: list[dict[str, object]],
        name: str = "fake",
    ) -> None:
        self.name = name
        self._rows = rows

    def read(self) -> Iterator[dict[str, object]]:
        yield from self._rows


@pytest.fixture
def row() -> dict[str, object]:
    """Один коректний сирий запис рецепта."""
    return {
        "title": "Борщ",
        "category": "Супи",
        "cooking_time": "90",
        "main_ingredient": "Буряк",
    }


@pytest.fixture
def rows(row: dict[str, object]) -> list[dict[str, object]]:
    """Коректний рецепт, дублікат, помилковий та невідомий час."""
    return [
        row,
        dict(row, title="  БОРЩ  "),
        dict(row, title=""),
        {
            "title": "Овочевий салат",
            "category": "Салати",
            "cooking_time": "невідомо",
            "main_ingredient": "Огірок",
        },
    ]


@pytest.fixture
def jsonl_file(
    tmp_path: Path,
    rows: list[dict[str, object]],
) -> Path:
    """Створює тимчасовий JSONL-файл із рецептами."""
    path = tmp_path / "recipes.jsonl"

    body = "\n".join(json.dumps(record, ensure_ascii=False) for record in rows)

    path.write_text(body + "\n", encoding="utf-8")

    return path
