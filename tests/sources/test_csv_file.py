from pathlib import Path

from recipe_aggregator.sources.csv_file import CsvSource


def test_read_csv_file(tmp_path: Path) -> None:
    path = tmp_path / "recipes.csv"

    path.write_text(
        "title;category;cooking_time;main_ingredient\nБорщ;Супи;90;Буряк\nСалат;Салати;15;Огірок\n",
        encoding="utf-8",
    )

    rows = list(CsvSource(path).read())

    assert len(rows) == 2

    assert rows[0] == {
        "title": "Борщ",
        "category": "Супи",
        "cooking_time": "90",
        "main_ingredient": "Буряк",
    }

    assert rows[1]["title"] == "Салат"
    assert rows[1]["cooking_time"] == "15"


def test_csv_custom_delimiter(tmp_path: Path) -> None:
    path = tmp_path / "recipes.csv"

    path.write_text(
        "title,category,cooking_time,main_ingredient\nБорщ,Супи,90,Буряк\n",
        encoding="utf-8",
    )

    rows = list(CsvSource(path, delimiter=",").read())

    assert len(rows) == 1
    assert rows[0]["title"] == "Борщ"
    assert rows[0]["category"] == "Супи"


def test_empty_csv_file(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"

    path.write_text(
        "title;category;cooking_time;main_ingredient\n",
        encoding="utf-8",
    )

    assert list(CsvSource(path).read()) == []
