import pytest

from recipe_aggregator.domain.parsing import (
    normalize_title,
    parse_cooking_time,
    to_recipe,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Борщ", "борщ"),
        ("  Борщ   Український  ", "борщ український"),
        ("БОРЩ УКРАЇНСЬКИЙ", "борщ український"),
        ("Борщ\tУкраїнський", "борщ український"),
        ("Борщ\nУкраїнський", "борщ український"),
        ("  ОВОЧЕВИЙ   САЛАТ  ", "овочевий салат"),
        ("", ""),
        ("   ", ""),
    ],
)
def test_normalize_title(raw: str, expected: str) -> None:
    assert normalize_title(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("90", 90),
        (90, 90),
        (" 30 ", 30),
        (0, 0),
        ("0", 0),
        (1, 1),
        (30.0, 30),
        (30.5, 30),
        (-0.5, None),
        ("невідомо", None),
        (None, None),
        ("", None),
        ("abc", None),
        (-1, None),
        (-10, None),
        ("-10", None),
        (True, None),
        (False, None),
        ([], None),
        ({}, None),
        (float("inf"), None),
        (float("nan"), None),
    ],
)
def test_parse_cooking_time(
    raw: object,
    expected: int | None,
) -> None:
    assert parse_cooking_time(raw) == expected


def test_to_recipe(row: dict[str, object]) -> None:
    recipe = to_recipe(row)

    assert recipe is not None
    assert recipe.title == "борщ"
    assert recipe.category == "супи"
    assert recipe.cooking_time == 90
    assert recipe.main_ingredient == "Буряк"


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": ""},
        {"title": "   "},
        {"title": None},
        {"title": 123},
        {"category": ""},
        {"category": "   "},
        {"category": None},
        {"category": 123},
    ],
)
def test_invalid_row_is_rejected(
    row: dict[str, object],
    overrides: dict[str, object],
) -> None:
    assert to_recipe(dict(row, **overrides)) is None


@pytest.mark.parametrize("ingredient", [None, 123, [], {}])
def test_unknown_ingredient_is_normalized(
    row: dict[str, object],
    ingredient: object,
) -> None:
    recipe = to_recipe(dict(row, main_ingredient=ingredient))

    assert recipe is not None
    assert recipe.main_ingredient == ""


def test_category_normalization(row: dict[str, object]) -> None:
    first = to_recipe(row)
    second = to_recipe(dict(row, category=" СУПИ "))

    assert first is not None
    assert second is not None
    assert first.category == second.category
    assert first.key == second.key


@pytest.mark.parametrize("field", ["title", "category"])
def test_missing_required_field_is_rejected(
    row: dict[str, object],
    field: str,
) -> None:
    data = dict(row)
    del data[field]

    assert to_recipe(data) is None
