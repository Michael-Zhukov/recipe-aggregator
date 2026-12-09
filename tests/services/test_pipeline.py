from recipe_aggregator.services.pipeline import Pipeline, collect
from tests.conftest import FakeSource


def test_invalid_row_is_skipped(row: dict[str, object]) -> None:
    pipeline = Pipeline([FakeSource([row, dict(row, title="")])])

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.read == 2
    assert pipeline.stats.invalid == 1
    assert pipeline.stats.kept == 1


def test_duplicates_across_sources(row: dict[str, object]) -> None:
    pipeline = Pipeline(
        [
            FakeSource([row], "source_a"),
            FakeSource([row], "source_b"),
        ]
    )

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.read == 2
    assert pipeline.stats.duplicates == 1
    assert pipeline.stats.kept == 1
    assert pipeline.stats.by_source == {"source_a": 1}


def test_unknown_cooking_time_is_valid(row: dict[str, object]) -> None:
    unknown_row = dict(row, cooking_time="невідомо")
    pipeline = Pipeline([FakeSource([unknown_row])])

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


def test_statistics_by_category(row: dict[str, object]) -> None:
    second_row = dict(
        row,
        title="Овочевий салат",
        category="Салати",
        cooking_time="30",
    )

    pipeline = Pipeline([FakeSource([row, second_row])])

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


def test_pipeline_with_shared_rows(
    rows: list[dict[str, object]],
) -> None:
    pipeline = Pipeline([FakeSource(rows)])

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.read == 4
    assert pipeline.stats.invalid == 1
    assert pipeline.stats.duplicates == 1
    assert pipeline.stats.kept == 2

    assert pipeline.stats.by_category == {
        "супи": 1,
        "салати": 1,
    }

    assert pipeline.stats.cooking_time_count == 1
    assert pipeline.stats.cooking_time_min == 90
    assert pipeline.stats.cooking_time_max == 90
    assert pipeline.stats.cooking_time_avg == 90


def test_statistics_without_known_cooking_time(
    row: dict[str, object],
) -> None:
    unknown_row = dict(row, cooking_time="невідомо")
    pipeline = Pipeline([FakeSource([unknown_row])])

    for recipe in pipeline.run():
        collect((recipe,), pipeline.stats)

    assert pipeline.stats.kept == 1
    assert pipeline.stats.cooking_time_count == 0
    assert pipeline.stats.cooking_time_min is None
    assert pipeline.stats.cooking_time_max is None
    assert pipeline.stats.cooking_time_avg is None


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
