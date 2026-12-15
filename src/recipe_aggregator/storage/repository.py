from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from recipe_aggregator.domain.models import Recipe

from .models import RecipeRow


def _to_row(recipe: Recipe) -> dict[str, object]:
    return {
        "title": recipe.title,
        "category": recipe.category,
        "cooking_time": recipe.cooking_time,
        "main_ingredient": recipe.main_ingredient,
    }


def _to_domain(row: RecipeRow) -> Recipe:
    return Recipe(
        title=row.title,
        category=row.category,
        cooking_time=row.cooking_time,
        main_ingredient=row.main_ingredient,
    )


class SqlRecipeRepository:
    """Репозиторій рецептів на основі SQLAlchemy."""

    def __init__(
        self,
        session: Session,
        batch_size: int = 500,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")

        self._session = session
        self._batch_size = batch_size

    def _flush(self, batch: list[dict[str, object]]) -> int:
        statement = sqlite_insert(RecipeRow).values(batch)

        statement = statement.on_conflict_do_nothing(index_elements=["title", "category"])

        result = self._session.execute(statement.returning(RecipeRow.id))

        return len(result.scalars().all())

    def add_many(self, recipes: Iterable[Recipe]) -> int:
        """Записує рецепти пачками без дублювання."""
        written = 0
        batch: list[dict[str, object]] = []

        for recipe in recipes:
            batch.append(_to_row(recipe))

            if len(batch) >= self._batch_size:
                written += self._flush(batch)
                batch = []

        if batch:
            written += self._flush(batch)

        return written

    def count(self) -> int:
        statement = select(func.count()).select_from(RecipeRow)
        return int(self._session.scalar(statement) or 0)

    def by_category(self, category: str) -> list[Recipe]:
        statement = (
            select(RecipeRow).where(RecipeRow.category == category).order_by(RecipeRow.title)
        )

        rows = self._session.scalars(statement)

        return [_to_domain(row) for row in rows]

    def top_categories(self, limit: int = 5) -> list[tuple[str, int]]:
        statement = (
            select(RecipeRow.category, func.count().label("n"))
            .group_by(RecipeRow.category)
            .order_by(
                func.count().desc(),
                RecipeRow.category,
            )
            .limit(limit)
        )

        rows = self._session.execute(statement).all()

        return [(category, int(n)) for category, n in rows]

    def average_cooking_time(self) -> float | None:
        statement = select(func.avg(RecipeRow.cooking_time))
        result = self._session.scalar(statement)

        return float(result) if result is not None else None
