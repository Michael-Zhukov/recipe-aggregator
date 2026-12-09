from dataclasses import FrozenInstanceError, replace

import pytest

from recipe_aggregator.domain.models import Recipe


def make(**overrides: object) -> Recipe:
    """Створює коректний рецепт із можливістю заміни полів."""
    data: dict[str, object] = {
        "title": "борщ",
        "category": "супи",
        "cooking_time": 90,
        "main_ingredient": "буряк",
    }
    data.update(overrides)

    return Recipe(**data)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"title": ""}, "title must not be empty"),
        ({"title": "   "}, "title must not be empty"),
        ({"category": ""}, "category must not be empty"),
        ({"category": "   "}, "category must not be empty"),
        ({"cooking_time": -1}, "cooking_time must be non-negative"),
        ({"cooking_time": -100}, "cooking_time must be non-negative"),
        ({"cooking_time": True}, "cooking_time must be non-negative"),
        ({"cooking_time": False}, "cooking_time must be non-negative"),
    ],
)
def test_invalid_recipe_rejected(
    overrides: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        make(**overrides)


@pytest.mark.parametrize("cooking_time", [None, 0, 1, 90])
def test_valid_cooking_time(cooking_time: int | None) -> None:
    recipe = make(cooking_time=cooking_time)

    assert recipe.cooking_time == cooking_time


def test_recipe_key() -> None:
    recipe = make()

    assert recipe.key == ("борщ", "супи")


def test_recipe_key_ignores_cooking_time_and_ingredient() -> None:
    first = make()
    second = replace(
        first,
        cooking_time=100,
        main_ingredient="картопля",
    )

    assert first.key == second.key


def test_frozen_model_is_hashable() -> None:
    first = make()
    second = make()

    assert len({first, second}) == 1


def test_recipe_is_immutable() -> None:
    recipe = make()
    field_name = "title"

    with pytest.raises(FrozenInstanceError):
        setattr(recipe, field_name, "New title")


def test_unknown_main_ingredient_allowed() -> None:
    recipe = make(main_ingredient="")

    assert recipe.main_ingredient == ""


@pytest.mark.parametrize(
    ("cooking_time", "expected"),
    [
        (None, False),
        (0, True),
        (15, True),
        (29, True),
        (30, True),
        (31, False),
        (90, False),
    ],
)
def test_is_quick_recipe(
    cooking_time: int | None,
    expected: bool,
) -> None:
    recipe = make(cooking_time=cooking_time)

    assert recipe.is_quick_recipe is expected


def test_same_title_different_categories_have_different_keys() -> None:
    first = make(category="супи")
    second = make(category="салати")

    assert first.title == second.title
    assert first.key != second.key
