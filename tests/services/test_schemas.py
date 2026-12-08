import pytest
from pydantic import ValidationError

from recipe_aggregator.services.schemas import RecipeIn


def test_recipe_in_normalization() -> None:
    data = {
        "title": "  Борщ   Український  ",
        "category": "  Супи  ",
        "cooking_time": "90",
        "main_ingredient": "Буряк",
    }

    recipe = RecipeIn.model_validate(data)

    assert recipe.title == "борщ український"
    assert recipe.category == "супи"
    assert recipe.cooking_time == 90


def test_unknown_cooking_time() -> None:
    recipe = RecipeIn.model_validate(
        {
            "title": "Суп",
            "category": "Супи",
            "cooking_time": "невідомо",
        }
    )

    assert recipe.cooking_time is None
    assert recipe.main_ingredient == ""


@pytest.mark.parametrize(
    "title, category",
    [
        ("", "Супи"),
        ("   ", "Супи"),
        ("Борщ", ""),
        ("Борщ", "   "),
        (123, "Супи"),
        ("Борщ", []),
    ],
)
def test_invalid_recipe_in(
    title: object,
    category: object,
) -> None:
    with pytest.raises(ValidationError):
        RecipeIn.model_validate(
            {
                "title": title,
                "category": category,
            }
        )


def test_to_domain() -> None:
    recipe_in = RecipeIn(
        title="Борщ",
        category="Супи",
        cooking_time=60,
        main_ingredient="Буряк",
    )

    recipe = recipe_in.to_domain()

    assert recipe.title == "борщ"
    assert recipe.category == "супи"
    assert recipe.cooking_time == 60


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("90", 90),
        (90, 90),
        (" 30 ", 30),
        (0, 0),
        (1, 1),
        ("невідомо", None),
        (None, None),
        ("abc", None),
        (-1, None),
        (True, None),
        (False, None),
    ],
)
def test_cooking_time_is_parsed(
    row: dict[str, object],
    raw: object,
    expected: int | None,
) -> None:
    recipe = RecipeIn.model_validate(dict(row, cooking_time=raw))

    assert recipe.cooking_time == expected


@pytest.mark.parametrize("ingredient", [None, "", "   "])
def test_unknown_ingredient_is_normalized(
    row: dict[str, object],
    ingredient: object,
) -> None:
    recipe = RecipeIn.model_validate(dict(row, main_ingredient=ingredient))

    assert recipe.main_ingredient == ""


@pytest.mark.parametrize("length", [1, 200])
def test_valid_title_length(
    row: dict[str, object],
    length: int,
) -> None:
    recipe = RecipeIn.model_validate(dict(row, title="a" * length))

    assert len(recipe.title) == length


@pytest.mark.parametrize("length", [0, 201])
def test_invalid_title_length(
    row: dict[str, object],
    length: int,
) -> None:
    with pytest.raises(ValidationError):
        RecipeIn.model_validate(dict(row, title="a" * length))


def test_extra_fields_are_ignored(
    row: dict[str, object],
) -> None:
    recipe = RecipeIn.model_validate(dict(row, unexpected_field="extra"))

    assert "unexpected_field" not in recipe.model_dump()
