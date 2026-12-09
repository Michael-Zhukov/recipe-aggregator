import json
import logging
from pathlib import Path

import pytest

from recipe_aggregator.sources.jsonl import JsonlSource


def test_read_valid_jsonl(
    jsonl_file: Path,
    rows: list[dict[str, object]],
) -> None:
    assert list(JsonlSource(jsonl_file).read()) == rows


def test_blank_lines_are_skipped(
    tmp_path: Path,
    row: dict[str, object],
) -> None:
    path = tmp_path / "blank_lines.jsonl"

    path.write_text(
        "\n\n" + json.dumps(row) + "\n   \n",
        encoding="utf-8",
    )

    assert list(JsonlSource(path).read()) == [row]


def test_non_object_records_are_skipped(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    row: dict[str, object],
) -> None:
    path = tmp_path / "mixed.jsonl"

    path.write_text(
        "\n".join(
            [
                json.dumps(row),
                "null",
                "123",
                "[]",
                '"invalid"',
            ]
        ),
        encoding="utf-8",
    )

    caplog.set_level(logging.DEBUG)

    assert list(JsonlSource(path).read()) == [row]
    assert "skip invalid record" in caplog.text


def test_empty_jsonl_file(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")

    assert list(JsonlSource(path).read()) == []
