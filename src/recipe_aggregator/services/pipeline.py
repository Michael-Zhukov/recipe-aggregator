import logging
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from pydantic import ValidationError

from ..domain.models import Recipe
from ..domain.parsing import to_recipe
from .ports import RecipeRepository, Source
from .schemas import RecipeIn

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PipelineStats:
    read: int = 0
    invalid: int = 0
    duplicates: int = 0
    kept: int = 0
    written: int = 0

    by_category: Counter[str] = field(default_factory=Counter)

    by_source: Counter[str] = field(default_factory=Counter)

    cooking_time_count: int = 0
    cooking_time_sum: int = 0
    cooking_time_min: int | None = None
    cooking_time_max: int | None = None

    @property
    def cooking_time_avg(self) -> float | None:
        if self.cooking_time_count == 0:
            return None

        return self.cooking_time_sum / self.cooking_time_count


def parse_all(
    rows: Iterable[Mapping[str, object]],
    stats: PipelineStats,
) -> Iterator[Recipe]:
    for row in rows:
        stats.read += 1

        try:
            validated = RecipeIn.model_validate(row)
        except ValidationError as exc:
            stats.invalid += 1
            logger.debug(
                "skip row: %d validation errors",
                exc.error_count(),
            )
            continue

        try:
            recipe = validated.to_domain()
        except ValueError as exc:
            stats.invalid += 1
            logger.debug("skip row: domain validation failed: %s", exc)
            continue

        yield recipe


def deduplicate(
    items: Iterable[Recipe],
    stats: PipelineStats | None = None,
) -> Iterator[Recipe]:
    seen: set[tuple[str, str]] = set()

    for recipe in items:
        if recipe.key in seen:
            if stats is not None:
                stats.duplicates += 1
            continue

        seen.add(recipe.key)
        yield recipe


def collect(
    items: Iterable[Recipe],
    stats: PipelineStats,
) -> None:
    for recipe in items:
        stats.kept += 1
        stats.by_category[recipe.category] += 1

        cooking_time = recipe.cooking_time

        if cooking_time is None:
            continue

        stats.cooking_time_count += 1
        stats.cooking_time_sum += cooking_time

        if stats.cooking_time_min is None or cooking_time < stats.cooking_time_min:
            stats.cooking_time_min = cooking_time

        if stats.cooking_time_max is None or cooking_time > stats.cooking_time_max:
            stats.cooking_time_max = cooking_time


def count_by_ingredient(items: Iterable[Recipe]) -> Counter[str]:
    return Counter(recipe.main_ingredient for recipe in items)


class Pipeline:
    """Конвеєр обробки рецептів із різних джерел."""

    def __init__(self, sources: list[Source]) -> None:
        self._sources = sources
        self.stats = PipelineStats()

    def run(self) -> Iterator[Recipe]:
        self.stats = PipelineStats()
        seen: set[tuple[str, str]] = set()

        logger.info(
            "start processing %d source(s)",
            len(self._sources),
        )

        for source in self._sources:
            logger.debug("processing source: %s", source.name)

            for recipe in parse_all(source.read(), self.stats):
                if recipe.key in seen:
                    self.stats.duplicates += 1
                    continue

                seen.add(recipe.key)
                self.stats.by_source[source.name] += 1

                yield recipe

        logger.info(
            "done: kept %d, invalid %d, duplicates %d",
            len(seen),
            self.stats.invalid,
            self.stats.duplicates,
        )

        if self.stats.invalid:
            logger.warning(
                "skipped %d invalid rows",
                self.stats.invalid,
            )

    def run_into(self, repository: RecipeRepository) -> PipelineStats:
        """Передає потік рецептів безпосередньо у сховище."""
        recipes = self.run()

        def tracked_recipes() -> Iterator[Recipe]:
            for recipe in recipes:
                collect((recipe,), self.stats)
                yield recipe

        written = repository.add_many(tracked_recipes())
        self.stats.written = written

        return self.stats


def load_recipes(source: Source) -> list[Recipe]:
    rows = source.read()
    parsed = (to_recipe(row) for row in rows)
    valid = (recipe for recipe in parsed if recipe is not None)
    return list(deduplicate(valid))
