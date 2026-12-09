import json
import logging
from collections.abc import Iterator
from pathlib import Path

from ..errors import SourceError

logger = logging.getLogger(__name__)


def _as_row(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None

    row: dict[str, object] = {}

    for key, item in value.items():
        if not isinstance(key, str):
            return None
        row[key] = item

    return row


def read_rows(path: Path) -> Iterator[dict[str, object]]:
    try:
        handle = path.open(encoding="utf-8")
    except OSError as exc:
        raise SourceError(f"cannot open {path}") from exc

    with handle as file:
        try:
            data: object = json.load(file)
        except json.JSONDecodeError as exc:
            raise SourceError(f"invalid JSON in {path}") from exc

    if not isinstance(data, list):
        logger.warning("expected JSON array in %s", path)
        return

    for number, item in enumerate(data, start=1):
        row = _as_row(item)

        if row is not None:
            yield row
        else:
            logger.debug("skip invalid record %d in %s", number, path)


def read_rows_jsonl(path: Path) -> Iterator[dict[str, object]]:
    try:
        handle = path.open(encoding="utf-8")
    except OSError as exc:
        raise SourceError(f"cannot open {path}") from exc

    with handle as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                data: object = json.loads(line)
            except json.JSONDecodeError as exc:
                logger.debug(
                    "skip malformed line %d in %s: %s",
                    number,
                    path,
                    exc,
                )
                continue

            row = _as_row(data)

            if row is not None:
                yield row
            else:
                logger.debug("skip invalid record %d in %s", number, path)


class JsonlSource:
    """Джерело рецептів у форматі JSONL."""

    name = "jsonl"

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> Iterator[dict[str, object]]:
        yield from read_rows_jsonl(self._path)


class JsonSource:
    """Джерело рецептів у форматі JSON."""

    name = "json"

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> Iterator[dict[str, object]]:
        yield from read_rows(self._path)
