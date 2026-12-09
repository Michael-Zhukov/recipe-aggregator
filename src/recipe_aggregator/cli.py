import argparse
import logging
from collections.abc import Callable
from itertools import batched, islice
from pathlib import Path

from .config import load_settings
from .errors import ConfigError, RecipeAggregatorError, SourceError
from .logging_setup import setup
from .services.pipeline import Pipeline, collect, count_by_ingredient, load_recipes
from .services.ports import Source
from .sources.csv_file import CsvSource
from .sources.jsonl import JsonlSource, JsonSource

logger = logging.getLogger(__name__)

FACTORIES: dict[str, Callable[[Path], Source]] = {
    ".json": JsonSource,
    ".jsonl": JsonlSource,
    ".csv": CsvSource,
}


def build_source(path: Path) -> Source:
    try:
        factory = FACTORIES[path.suffix.lower()]
    except KeyError:
        raise SourceError(f"unsupported file type: {path.suffix}") from None

    return factory(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="recipe-aggregator",
        description="Агрегатор рецептів та аналіз інгредієнтів",
    )

    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Шляхи до файлів з рецептами",
    )

    parser.add_argument(
        "--preview",
        type=int,
        metavar="N",
        help="Показати перші N рецептів",
    )

    parser.add_argument(
        "--stats",
        action="store_true",
        help="Показати статистику обробки",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        metavar="N",
        help="Обробляти рецепти пакетами по N",
    )

    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Перекриває рівень журналювання з конфігурації",
    )

    return parser


def run(args: argparse.Namespace) -> None:
    sources = [build_source(path) for path in args.paths]

    # Зберігаємо попередню поведінку для одного JSON-файлу.
    if (
        len(sources) == 1
        and sources[0].name == "json"
        and args.preview is None
        and not args.stats
        and args.batch_size is None
    ):
        logger.info("start loading recipes from JSON")

        recipes = load_recipes(sources[0])

        logger.info("done: kept %d recipes", len(recipes))

        print(f"Завантажено унікальних рецептів: {len(recipes)}")
        print("Статистика основних інгредієнтів:")

        for ingredient, count in count_by_ingredient(recipes).most_common():
            print(f"  {ingredient}: {count}")

        return

    pipeline = Pipeline(sources)
    items = pipeline.run()

    # Попередній перегляд.
    if args.preview is not None:
        for recipe in islice(items, args.preview):
            print(recipe)

        print(f"Прочитано рядків: {pipeline.stats.read}")
        return

    # Пакетна обробка.
    if args.batch_size is not None:
        batch_count = 0

        for batch in batched(items, args.batch_size):
            batch_count += 1
            collect(batch, pipeline.stats)

        print(f"Пакетів по {args.batch_size}: {batch_count}")
    else:
        for recipe in items:
            collect((recipe,), pipeline.stats)

    stats = pipeline.stats

    print(f"Прочитано записів: {stats.read}")
    print(f"Відхилено: {stats.invalid}")
    print(f"Дублікатів: {stats.duplicates}")
    print(f"Унікальних рецептів: {stats.kept}")

    print("Статистика за джерелами:")
    for name, count in stats.by_source.items():
        print(f"  {name}: {count}")

    if args.stats:
        print("Статистика за категоріями:")

        for category, count in stats.by_category.most_common():
            print(f"  {category}: {count}")

        if stats.cooking_time_count:
            print(
                "Час приготування: "
                f"min={stats.cooking_time_min}, "
                f"max={stats.cooking_time_max}, "
                f"avg={stats.cooking_time_avg:.2f} хв"
            )


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.preview is not None and args.preview < 0:
        parser.error("--preview має бути невід'ємним числом")

    if args.batch_size is not None and args.batch_size <= 0:
        parser.error("--batch-size має бути додатним числом")

    try:
        settings = load_settings()
        setup(args.log_level or settings.log_level)
        run(args)

    except RecipeAggregatorError as exc:
        if isinstance(exc, ConfigError):
            setup("ERROR")

        logger.error("%s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
