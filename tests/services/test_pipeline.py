from collections.abc import Iterator

from recipe_aggregator.services.pipeline import Pipeline, collect


class FakeSource:
    """Підробне джерело даних для тестування."""

    def __init__(
        self,
        rows: list[dict[str, object]],
        name: str = "fake",
    ) -> None:
        self.name = name
        self._rows = rows

    def read(self) -> Iterator[dict[str, object]]:
        yield from self._rows


ROW: dict[str, object] = {
    "title": "Борщ",
    "category": "Супи",
    "cooking_time": "90",
    "main_ingredient": "Буряк",
}


def test_invalid_row_is_skipped() -> None:
    pipeline = Pipeline([FakeSource([ROW, dict(ROW, title="")])])

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.read == 2
    assert pipeline.stats.invalid == 1
    assert pipeline.stats.kept == 1


def test_duplicates_across_sources() -> None:
    pipeline = Pipeline(
        [
            FakeSource([ROW], "source_a"),
            FakeSource([ROW], "source_b"),
        ]
    )

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.read == 2
    assert pipeline.stats.duplicates == 1
    assert pipeline.stats.kept == 1
    assert pipeline.stats.by_source == {"source_a": 1}


def test_unknown_cooking_time_is_valid() -> None:
    row = dict(ROW, cooking_time="невідомо")
    pipeline = Pipeline([FakeSource([row])])

    recipes = list(pipeline.run())

    assert len(recipes) == 1
    assert recipes[0].cooking_time is None
    assert pipeline.stats.invalid == 0


def test_empty_source() -> None:
    pipeline = Pipeline([FakeSource([])])

    recipes = list(pipeline.run())

    assert recipes == []
    assert pipeline.stats.read == 0
    assert pipeline.stats.invalid == 0
    assert pipeline.stats.duplicates == 0
    assert pipeline.stats.kept == 0


def test_statistics_by_category() -> None:
    second_row = dict(
        ROW,
        title="Овочевий салат",
        category="Салати",
        cooking_time="30",
    )

    pipeline = Pipeline([FakeSource([ROW, second_row])])

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.kept == 2
    assert pipeline.stats.by_category == {
        "супи": 1,
        "салати": 1,
    }

    assert pipeline.stats.cooking_time_min == 30
    assert pipeline.stats.cooking_time_max == 90
    assert pipeline.stats.cooking_time_avg == 60


def test_pipeline_without_sources() -> None:
    pipeline = Pipeline([])

    recipes = list(pipeline.run())

    assert recipes == []
    assert pipeline.stats.read == 0
    assert pipeline.stats.invalid == 0
    assert pipeline.stats.duplicates == 0
    assert pipeline.stats.kept == 0
    assert pipeline.stats.by_source == {}
    assert pipeline.stats.by_category == {}
    assert pipeline.stats.cooking_time_avg is None
