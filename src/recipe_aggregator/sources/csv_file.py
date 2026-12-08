import csv
from collections.abc import Iterator
from pathlib import Path


class CsvSource:
    """Джерело рецептів у форматі CSV."""

    name = "csv"

    def __init__(self, path: Path, delimiter: str = ";") -> None:
        self._path = path
        self._delimiter = delimiter

    def read(self) -> Iterator[dict[str, object]]:
        with self._path.open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file, delimiter=self._delimiter)

            for row in reader:
                yield dict(row)
