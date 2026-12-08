from collections.abc import Iterator
from itertools import islice

import pytest

from recipe_aggregator.domain.models import Recipe
from recipe_aggregator.services.pipeline import PipelineStats, parse_all
from recipe_aggregator.services.schemas import RecipeIn


def test_pipeline_counts_invalid_records() -> None:
    rows: list[dict[str, object]] = [
        {
            "title": "Борщ",
            "category": "Супи",
            "cooking_time": 90,
        },
        {
            "title": "",
            "category": "Супи",
        },
        {
            "title": "Каша",
            "category": "",
        },
        {
            "title": "Салат",
            "category": "Салати",
            "cooking_time": "невідомо",
        },
    ]

    stats = PipelineStats()
    recipes = list(parse_all(rows, stats))

    assert stats.read == 4
    assert stats.invalid == 2
    assert len(recipes) == 2
    assert recipes[0].title == "борщ"
    assert recipes[1].cooking_time is None


def test_pipeline_handles_domain_value_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_to_domain = RecipeIn.to_domain

    def convert(self: RecipeIn) -> Recipe:
        if self.title == "поганий":
            raise ValueError("domain invariant")

        return original_to_domain(self)

    monkeypatch.setattr(RecipeIn, "to_domain", convert)

    rows: list[dict[str, object]] = [
        {"title": "Поганий", "category": "Супи"},
        {"title": "Борщ", "category": "Супи"},
    ]

    stats = PipelineStats()
    recipes = list(parse_all(rows, stats))

    assert stats.read == 2
    assert stats.invalid == 1
    assert len(recipes) == 1
    assert recipes[0].title == "борщ"


def test_parse_all_is_lazy(
    row: dict[str, object],
) -> None:
    consumed = 0

    def source() -> Iterator[dict[str, object]]:
        nonlocal consumed

        for _ in range(10):
            consumed += 1
            yield row

    stats = PipelineStats()
    recipes = parse_all(source(), stats)

    assert consumed == 0
    assert stats.read == 0

    taken = list(islice(recipes, 3))

    assert len(taken) == 3
    assert consumed == 3
    assert stats.read == 3
    assert stats.invalid == 0
