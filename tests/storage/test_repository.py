import pytest
from sqlalchemy.orm import Session

from recipe_aggregator.domain.models import Recipe
from recipe_aggregator.storage.repository import SqlRecipeRepository


def test_empty_repository(session: Session) -> None:
    repository = SqlRecipeRepository(session)

    assert repository.count() == 0
    assert repository.top_categories() == []
    assert repository.by_category("супи") == []
    assert repository.average_cooking_time() is None


def test_add_many(session: Session) -> None:
    repository = SqlRecipeRepository(session)

    recipes = [
        Recipe("борщ", "супи", 60, "буряк"),
        Recipe("салат", "салати", 15, "огірок"),
    ]

    assert repository.add_many(recipes) == 2
    assert repository.count() == 2


def test_repeated_insert(session: Session) -> None:
    repository = SqlRecipeRepository(session)
    recipes = [Recipe("борщ", "супи", 60, "буряк")]

    assert repository.add_many(recipes) == 1
    assert repository.add_many(recipes) == 0
    assert repository.count() == 1


def test_duplicate_in_one_batch(session: Session) -> None:
    repository = SqlRecipeRepository(session)
    recipe = Recipe("борщ", "супи", 60, "буряк")

    assert repository.add_many([recipe, recipe]) == 1
    assert repository.count() == 1


def test_same_title_different_categories(
    session: Session,
) -> None:
    repository = SqlRecipeRepository(session)

    recipes = [
        Recipe("салат", "салати", 15, "огірок"),
        Recipe("салат", "основні страви", 20, "курка"),
    ]

    assert repository.add_many(recipes) == 2
    assert repository.count() == 2


def test_by_category(session: Session) -> None:
    repository = SqlRecipeRepository(session)

    recipes = [
        Recipe("юшка", "супи", 40, "риба"),
        Recipe("борщ", "супи", 60, "буряк"),
        Recipe("салат", "салати", 15, "огірок"),
    ]

    repository.add_many(recipes)

    assert repository.by_category("супи") == [
        recipes[1],
        recipes[0],
    ]


def test_top_categories(session: Session) -> None:
    repository = SqlRecipeRepository(session)

    repository.add_many(
        [
            Recipe("борщ", "супи", 60, "буряк"),
            Recipe("юшка", "супи", 40, "риба"),
            Recipe("салат", "салати", 15, "огірок"),
        ]
    )

    assert repository.top_categories() == [
        ("супи", 2),
        ("салати", 1),
    ]
    assert repository.top_categories(limit=1) == [
        ("супи", 2),
    ]


def test_average_cooking_time_ignores_null(
    session: Session,
) -> None:
    repository = SqlRecipeRepository(session)

    repository.add_many(
        [
            Recipe("борщ", "супи", 60, "буряк"),
            Recipe("салат", "салати", 20, "огірок"),
            Recipe("сирники", "десерти", None, "сир"),
        ]
    )

    assert repository.average_cooking_time() == 40.0


def test_batch_insert(session: Session) -> None:
    repository = SqlRecipeRepository(session, batch_size=2)

    recipes = (Recipe(f"рецепт {i}", "супи", 30, "овочі") for i in range(5))

    assert repository.add_many(recipes) == 5
    assert repository.count() == 5


def test_empty_insert(session: Session) -> None:
    repository = SqlRecipeRepository(session)

    assert repository.add_many([]) == 0


@pytest.mark.parametrize("batch_size", [0, -1])
def test_invalid_batch_size(
    session: Session,
    batch_size: int,
) -> None:
    with pytest.raises(ValueError, match="batch_size"):
        SqlRecipeRepository(session, batch_size=batch_size)
