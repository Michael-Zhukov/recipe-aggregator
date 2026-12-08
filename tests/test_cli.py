import json
from pathlib import Path

import pytest

from recipe_aggregator.cli import main


def test_main_prints_summary(
    jsonl_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main([str(jsonl_file)])

    output = capsys.readouterr().out

    assert "Прочитано записів: 4" in output
    assert "Відхилено: 1" in output
    assert "Дублікатів: 1" in output
    assert "Унікальних рецептів: 2" in output
    assert "jsonl: 2" in output


def test_main_prints_statistics(
    jsonl_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main([str(jsonl_file), "--stats"])

    output = capsys.readouterr().out

    assert "Статистика за категоріями:" in output
    assert "супи: 1" in output
    assert "салати: 1" in output
    assert "min=90, max=90, avg=90.00 хв" in output


def test_main_preview(
    jsonl_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main([str(jsonl_file), "--preview", "1"])

    output = capsys.readouterr().out

    assert "борщ" in output
    assert "Прочитано рядків: 1" in output
    assert "овочевий салат" not in output


def test_main_batch_processing(
    jsonl_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main([str(jsonl_file), "--batch-size", "1"])

    output = capsys.readouterr().out

    assert "Пакетів по 1: 2" in output
    assert "Унікальних рецептів: 2" in output


def test_main_json_legacy_mode(
    tmp_path: Path,
    rows: list[dict[str, object]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "recipes.json"

    path.write_text(
        json.dumps(rows, ensure_ascii=False),
        encoding="utf-8",
    )

    main([str(path)])

    output = capsys.readouterr().out

    assert "Завантажено унікальних рецептів: 2" in output
    assert "Статистика основних інгредієнтів:" in output
    assert "Буряк: 1" in output
    assert "Огірок: 1" in output


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--preview", "-1"),
        ("--batch-size", "0"),
        ("--batch-size", "-1"),
    ],
)
def test_invalid_cli_arguments(
    jsonl_file: Path,
    flag: str,
    value: str,
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main([str(jsonl_file), flag, value])

    assert exc_info.value.code == 2


def test_unsupported_file_type(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "recipes.txt"

    with pytest.raises(SystemExit) as exc_info:
        main([str(path)])

    assert exc_info.value.code == 1
    assert "unsupported file type" in caplog.text


def test_invalid_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    jsonl_file: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BATCH_SIZE", "0")

    with pytest.raises(SystemExit) as exc_info:
        main([str(jsonl_file)])

    assert exc_info.value.code == 1


def test_flag_beats_environment(
    jsonl_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    levels: list[str] = []

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("recipe_aggregator.cli.setup", levels.append)
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    monkeypatch.setenv("BATCH_SIZE", "500")

    main([str(jsonl_file), "--log-level", "DEBUG"])

    assert levels == ["DEBUG"]


def test_environment_beats_dotenv(
    jsonl_file: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    levels: list[str] = []

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("recipe_aggregator.cli.setup", levels.append)
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    monkeypatch.setenv("BATCH_SIZE", "500")

    (tmp_path / ".env").write_text(
        "LOG_LEVEL=ERROR\n",
        encoding="utf-8",
    )

    main([str(jsonl_file)])

    assert levels == ["WARNING"]
