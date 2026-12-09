import json
import logging
from pathlib import Path

import pytest

from recipe_aggregator.cli import main
from recipe_aggregator.config import Settings, load_settings, mask
from recipe_aggregator.errors import ConfigError, SourceError
from recipe_aggregator.logging_setup import setup
from recipe_aggregator.services.pipeline import Pipeline
from recipe_aggregator.sources.csv_file import CsvSource
from recipe_aggregator.sources.jsonl import JsonlSource, JsonSource
from tests.conftest import FakeSource


def test_invalid_rows_are_logged_as_warning(
    caplog: pytest.LogCaptureFixture,
    row: dict[str, object],
) -> None:
    caplog.set_level(logging.WARNING)

    pipeline = Pipeline([FakeSource([row, dict(row, title="")])])
    recipes = list(pipeline.run())

    assert len(recipes) == 1
    assert pipeline.stats.invalid == 1
    assert "skipped 1 invalid rows" in caplog.text
    assert any(
        record.levelno == logging.WARNING and record.getMessage() == "skipped 1 invalid rows"
        for record in caplog.records
    )


def test_validation_errors_are_logged_as_debug(
    caplog: pytest.LogCaptureFixture,
    row: dict[str, object],
) -> None:
    caplog.set_level(logging.DEBUG)

    pipeline = Pipeline([FakeSource([row, dict(row, title="")])])
    list(pipeline.run())

    assert any(
        record.levelno == logging.DEBUG and "validation errors" in record.getMessage()
        for record in caplog.records
    )


def test_pipeline_progress_is_logged(
    caplog: pytest.LogCaptureFixture,
    row: dict[str, object],
) -> None:
    caplog.set_level(logging.INFO)

    pipeline = Pipeline([FakeSource([row])])
    list(pipeline.run())

    assert "start processing 1 source(s)" in caplog.text
    assert "done: kept 1, invalid 0, duplicates 0" in caplog.text


def test_missing_jsonl_raises_source_error(tmp_path: Path) -> None:
    source = JsonlSource(tmp_path / "missing.jsonl")

    with pytest.raises(SourceError, match="cannot open"):
        list(source.read())


def test_missing_json_raises_source_error(tmp_path: Path) -> None:
    source = JsonSource(tmp_path / "missing.json")

    with pytest.raises(SourceError, match="cannot open"):
        list(source.read())


def test_missing_csv_raises_source_error(tmp_path: Path) -> None:
    source = CsvSource(tmp_path / "missing.csv")

    with pytest.raises(SourceError, match="cannot open"):
        list(source.read())


def test_source_error_keeps_original_cause(tmp_path: Path) -> None:
    source = JsonlSource(tmp_path / "missing.jsonl")

    with pytest.raises(SourceError) as exc_info:
        list(source.read())

    assert isinstance(exc_info.value.__cause__, FileNotFoundError)


def test_malformed_jsonl_line_is_skipped(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    row: dict[str, object],
) -> None:
    caplog.set_level(logging.DEBUG)

    path = tmp_path / "recipes.jsonl"
    path.write_text(
        "invalid json\n" + json.dumps(row) + "\n",
        encoding="utf-8",
    )

    rows = list(JsonlSource(path).read())

    assert rows == [row]
    assert "skip malformed line 1" in caplog.text

    rows = list(JsonlSource(path).read())

    assert rows == [row]
    assert "skip malformed line 1" in caplog.text


def test_secret_is_masked() -> None:
    secret = "super-secret-token-4417"

    assert mask(secret) == "*" * (len(secret) - 4) + "4417"


def test_short_secret_is_masked() -> None:
    assert mask("abc") == "****"


def test_empty_secret_is_masked() -> None:
    assert mask("") == "****"


def test_invalid_log_level_raises_config_error() -> None:
    with pytest.raises(ConfigError, match="invalid log level"):
        setup("INVALID")


def test_invalid_configuration_raises_config_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BATCH_SIZE", "0")

    with pytest.raises(
        ConfigError,
        match="invalid application configuration",
    ):
        load_settings()


def test_cli_error_returns_exit_code_one(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    monkeypatch.setenv("BATCH_SIZE", "500")
    caplog.set_level(logging.ERROR)

    path = tmp_path / "missing.jsonl"

    with pytest.raises(SystemExit) as exc_info:
        main([str(path)])

    assert exc_info.value.code == 1
    assert "cannot open" in caplog.text


def test_configuration_priority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.setenv("BATCH_SIZE", "500")

    assert Settings().log_level == "INFO"

    (tmp_path / ".env").write_text(
        "LOG_LEVEL=ERROR\n",
        encoding="utf-8",
    )

    assert Settings().log_level == "ERROR"

    monkeypatch.setenv("LOG_LEVEL", "WARNING")

    assert Settings().log_level == "WARNING"


def test_cli_log_level_overrides_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    row: dict[str, object],
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOG_LEVEL", "INVALID")
    monkeypatch.setenv("BATCH_SIZE", "500")

    path = tmp_path / "recipes.jsonl"
    path.write_text(
        json.dumps(row) + "\n",
        encoding="utf-8",
    )

    main([str(path), "--log-level", "DEBUG"])


def test_malformed_json_raises_source_error(
    tmp_path: Path,
) -> None:
    path = tmp_path / "malformed.json"
    path.write_text('{"title":', encoding="utf-8")

    with pytest.raises(SourceError, match="invalid JSON") as exc_info:
        list(JsonSource(path).read())

    assert isinstance(
        exc_info.value.__cause__,
        json.JSONDecodeError,
    )
