from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from recipe_aggregator.storage.db import (
    make_engine,
    make_session_factory,
)
from recipe_aggregator.storage.models import Base


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    """Створює окрему порожню базу для кожного тесту."""
    engine = make_engine(tmp_path / "test.db")

    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    db = factory()

    try:
        yield db
    finally:
        db.close()
        engine.dispose()
