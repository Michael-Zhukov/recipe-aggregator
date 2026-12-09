import json
import logging
from pathlib import Path

import pytest

from recipe_aggregator.errors import SourceError
from recipe_aggregator.sources.jsonl import JsonSource, read_rows


def test_read_rows() -> None:
    path = Path("data/recipes.json")
    rows = list(read_rows(path))

    assert len(rows) == 12
    assert rows[0]["title"] == " Борщ Український "
    assert rows[0]["cooking_time"] == "90"


def test_read_valid_json_array(
    tmp_path: Path,
    rows: list[dict[str, object]],
) -> None:
    path = tmp_path / "recipes.json"
    path.write_text(
        json.dumps(rows, ensure_ascii=False),
        encoding="utf-8",
    )

    assert list(JsonSource(path).read()) == rows


def test_malformed_json_raises_source_error(
    tmp_path: Path,
) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(SourceError, match="invalid JSON"):
        list(JsonSource(path).read())


def test_json_object_is_rejected(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "object.json"
    path.write_text('{"title": "Борщ"}', encoding="utf-8")

    caplog.set_level(logging.WARNING)

    assert list(JsonSource(path).read()) == []
    assert "expected JSON array" in caplog.text


def test_invalid_json_records_are_skipped(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    row: dict[str, object],
) -> None:
    path = tmp_path / "mixed.json"
    path.write_text(
        json.dumps([row, None, 123, "invalid", []]),
        encoding="utf-8",
    )

    caplog.set_level(logging.DEBUG)

    assert list(JsonSource(path).read()) == [row]
    assert "skip invalid record" in caplog.text


def test_empty_json_array(tmp_path: Path) -> None:
    path = tmp_path / "empty.json"
    path.write_text("[]", encoding="utf-8")

    assert list(JsonSource(path).read()) == []
