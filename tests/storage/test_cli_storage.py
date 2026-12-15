import json
from pathlib import Path

import pytest

from recipe_aggregator.cli import main


def test_cli_storage_is_idempotent(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "recipes.jsonl"
    database = tmp_path / "recipes.db"

    recipe = {
        "title": "борщ",
        "category": "супи",
        "cooking_time": 60,
        "main_ingredient": "буряк",
    }

    source.write_text(
        json.dumps(recipe, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    args = [str(source), "--db", str(database)]

    main(args)
    assert "Записано в базу: 1" in capsys.readouterr().out
    assert database.exists()

    main(args)
    assert "Записано в базу: 0" in capsys.readouterr().out


def test_cli_rejects_db_with_preview(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        main(
            [
                str(tmp_path / "recipes.jsonl"),
                "--db",
                str(tmp_path / "recipes.db"),
                "--preview",
                "1",
            ]
        )

    assert exc.value.code == 2
    assert "--db" in capsys.readouterr().err


def test_cli_handles_invalid_database_path(
    tmp_path: Path,
) -> None:
    source = tmp_path / "recipes.jsonl"
    source.write_text("", encoding="utf-8")

    database = tmp_path / "missing_directory" / "recipes.db"

    with pytest.raises(SystemExit) as exc:
        main([str(source), "--db", str(database)])

    assert exc.value.code == 1
