from pathlib import Path

import pytest
from sqlalchemy.exc import SQLAlchemyError

from recipe_aggregator.domain.models import Recipe
from recipe_aggregator.errors import StorageError
from recipe_aggregator.storage.db import (
    make_engine,
    make_session_factory,
    session_scope,
)
from recipe_aggregator.storage.models import Base
from recipe_aggregator.storage.repository import SqlRecipeRepository


def test_successful_transaction_commits(
    tmp_path: Path,
) -> None:
    engine = make_engine(tmp_path / "commit.db")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    try:
        with session_scope(factory) as session:
            repository = SqlRecipeRepository(session)
            repository.add_many([Recipe("борщ", "супи", 60, "буряк")])

        with session_scope(factory) as session:
            assert SqlRecipeRepository(session).count() == 1
    finally:
        engine.dispose()


def test_failed_transaction_rolls_back(
    tmp_path: Path,
) -> None:
    engine = make_engine(tmp_path / "rollback.db")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    try:
        with (
            pytest.raises(
                StorageError,
                match="transaction failed",
            ),
            session_scope(factory) as session,
        ):
            repository = SqlRecipeRepository(session)
            repository.add_many([Recipe("борщ", "супи", 60, "буряк")])

            assert repository.count() == 1

            raise SQLAlchemyError("transaction test error")

        with session_scope(factory) as session:
            assert SqlRecipeRepository(session).count() == 0
    finally:
        engine.dispose()


def test_non_storage_error_preserves_type(
    tmp_path: Path,
) -> None:
    engine = make_engine(tmp_path / "error.db")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    try:
        with (
            pytest.raises(RuntimeError, match="source error"),
            session_scope(factory) as session,
        ):
            repository = SqlRecipeRepository(session)
            repository.add_many([Recipe("борщ", "супи", 60, "буряк")])

            raise RuntimeError("source error")

        with session_scope(factory) as session:
            assert SqlRecipeRepository(session).count() == 0

    finally:
        engine.dispose()
