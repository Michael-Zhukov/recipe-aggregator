from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from recipe_aggregator.errors import StorageError


def make_engine(path: Path, echo: bool = False) -> Engine:
    """Створює підключення до SQLite."""
    url = URL.create("sqlite", database=str(path))
    engine = create_engine(url, echo=echo)

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(connection: Any, _record: Any) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def make_session_factory(
    engine: Engine,
) -> sessionmaker[Session]:
    """Створює фабрику сесій."""
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope(
    factory: sessionmaker[Session],
) -> Iterator[Session]:
    """Керує транзакцією та звільненням ресурсів."""
    session = factory()

    try:
        yield session
        session.commit()

    except SQLAlchemyError as exc:
        session.rollback()
        raise StorageError("transaction failed") from exc

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()
