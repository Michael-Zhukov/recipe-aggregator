from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from recipe_aggregator.storage.db import make_engine


def test_migrations_upgrade_downgrade(tmp_path: Path) -> None:
    database = tmp_path / "migrations.db"

    config = Config("alembic.ini")
    config.attributes["configure_logger"] = False
    config.set_main_option(
        "sqlalchemy.url",
        f"sqlite:///{database.as_posix()}",
    )

    engine = make_engine(database)

    try:
        command.upgrade(config, "head")

        assert "recipes" in inspect(engine).get_table_names()

        indexes = inspect(engine).get_indexes("recipes")
        assert any(index["name"] == "ix_recipes_category" for index in indexes)

        command.downgrade(config, "-1")

        indexes = inspect(engine).get_indexes("recipes")
        assert not any(index["name"] == "ix_recipes_category" for index in indexes)

        command.upgrade(config, "head")

        indexes = inspect(engine).get_indexes("recipes")
        assert any(index["name"] == "ix_recipes_category" for index in indexes)

        command.check(config)

    finally:
        engine.dispose()
