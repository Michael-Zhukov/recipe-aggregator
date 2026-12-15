import argparse
import logging
from collections.abc import Callable
from contextlib import ExitStack
from itertools import batched, islice
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from .config import Settings, load_settings, mask
from .errors import (
    ConfigError,
    RecipeAggregatorError,
    SourceError,
    StorageError,
)
from .logging_setup import setup
from .services.pipeline import (
    Pipeline,
    PipelineStats,
    collect,
    count_by_ingredient,
    load_recipes,
)
from .services.ports import Source
from .sources.api import ApiSource, make_client
from .sources.csv_file import CsvSource
from .sources.jsonl import JsonlSource, JsonSource
from .storage.db import (
    make_engine,
    make_session_factory,
    session_scope,
)
from .storage.models import Base
from .storage.repository import SqlRecipeRepository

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
        nargs="*",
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

    parser.add_argument(
        "--db",
        type=Path,
        metavar="PATH",
        help="Зберігати рецепти в базі даних SQLite",
    )

    parser.add_argument(
        "--api-url",
        type=str,
        metavar="URL",
        help="Базова адреса зовнішнього HTTP-API",
    )

    return parser


def run_with_storage(
    sources: list[Source],
    db_path: Path,
    batch_size: int = 500,
) -> PipelineStats:
    """Зберігає потік рецептів у базі даних SQLite."""
    try:
        engine = make_engine(db_path)

        try:
            Base.metadata.create_all(engine)
            factory = make_session_factory(engine)

            with session_scope(factory) as session:
                repository = SqlRecipeRepository(
                    session,
                    batch_size=batch_size,
                )
                return Pipeline(sources).run_into(repository)
        finally:
            engine.dispose()

    except SQLAlchemyError as exc:
        raise StorageError("database operation failed") from exc


def run(
    args: argparse.Namespace,
    settings: Settings | None = None,
) -> None:
    if settings is None:
        settings = load_settings()

    sources: list[Source] = [build_source(path) for path in args.paths]

    base_url = getattr(args, "api_url", None) or settings.api_base_url

    with ExitStack() as stack:
        if base_url:
            logger.info(
                "API source enabled (token %s)",
                mask(settings.api_token),
            )

            client = stack.enter_context(make_client(base_url, settings.api_token))

            sources.append(ApiSource(client))

        if not sources:
            raise SourceError("не вказано жодного джерела: файл або --api-url")

        run_sources(args, sources)


def run_sources(
    args: argparse.Namespace,
    sources: list[Source],
) -> None:
    if args.db is not None:
        stats = run_with_storage(
            sources,
            args.db,
            batch_size=args.batch_size or 500,
        )

        print(f"Прочитано записів: {stats.read}")
        print(f"Відхилено: {stats.invalid}")
        print(f"Дублікатів: {stats.duplicates}")
        print(f"Унікальних рецептів: {stats.kept}")
        print(f"Записано в базу: {stats.written}")

        print("Статистика за категоріями:")

        for category, count in stats.by_category.most_common():
            print(f"  {category}: {count}")

        return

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

    if args.db is not None and args.preview is not None:
        parser.error("--db не можна поєднувати з --preview")

    try:
        settings = load_settings()
        setup(args.log_level or settings.log_level)
        run(args, settings)

    except RecipeAggregatorError as exc:
        if isinstance(exc, ConfigError):
            setup("ERROR")

        logger.error("%s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
