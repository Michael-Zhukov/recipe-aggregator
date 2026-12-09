import csv
from collections.abc import Iterator
from pathlib import Path

from ..errors import SourceError


class CsvSource:
    """Джерело рецептів у форматі CSV."""

    name = "csv"

    def __init__(self, path: Path, delimiter: str = ";") -> None:
        self._path = path
        self._delimiter = delimiter

    def read(self) -> Iterator[dict[str, object]]:
        try:
            handle = self._path.open(encoding="utf-8", newline="")
        except OSError as exc:
            raise SourceError(f"cannot open {self._path}") from exc

        with handle as file:
            reader = csv.DictReader(file, delimiter=self._delimiter)

            for row in reader:
                yield dict(row)
