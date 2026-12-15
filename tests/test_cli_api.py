import json
import logging
from pathlib import Path

import httpx
import pytest

from recipe_aggregator.cli import main
from recipe_aggregator.config import mask
from recipe_aggregator.sources.api import make_client


@pytest.fixture
def api_stub(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[list[httpx.Request], list[httpx.Client]]:
    """Підміняє HTTP-клієнт без звернення до мережі."""
    seen: list[httpx.Request] = []
    clients: list[httpx.Client] = []

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("API_BASE_URL", "")
    monkeypatch.setenv("API_TOKEN", "")

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)

        items = (
            [
                {
                    "title": "борщ",
                    "category": "супи",
                    "cooking_time": 60,
                    "main_ingredient": "буряк",
                }
            ]
            if request.url.params["page"] == "1"
            else []
        )

        return httpx.Response(200, json={"items": items})

    def fake_make_client(
        base_url: str,
        token: str = "",
    ) -> httpx.Client:
        client = make_client(
            base_url,
            token,
            transport=httpx.MockTransport(handler),
        )

        clients.append(client)
        return client

    monkeypatch.setattr(
        "recipe_aggregator.cli.make_client",
        fake_make_client,
    )

    return seen, clients


@pytest.mark.parametrize("use_flag", [True, False])
def test_cli_api_configuration(
    use_flag: bool,
    api_stub: tuple[list[httpx.Request], list[httpx.Client]],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seen, clients = api_stub
    token = "private-test-token-1234"

    monkeypatch.setenv("API_BASE_URL", "http://config.test")
    monkeypatch.setenv("API_TOKEN", token)

    caplog.set_level(logging.INFO)

    args = ["--preview", "1"]

    if use_flag:
        args.extend(["--api-url", "http://flag.test"])

    main(args)

    expected_host = "flag.test" if use_flag else "config.test"

    assert len(seen) == 1
    assert seen[0].url.host == expected_host
    assert seen[0].headers["Authorization"] == f"Bearer {token}"
    assert "борщ" in capsys.readouterr().out
    assert token not in caplog.text
    assert mask(token) in caplog.text
    assert clients[0].is_closed


def test_cli_combines_file_and_api(
    api_stub: tuple[list[httpx.Request], list[httpx.Client]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "recipes.json"

    path.write_text(
        json.dumps(
            [
                {
                    "title": "овочевий салат",
                    "category": "салати",
                    "cooking_time": 15,
                    "main_ingredient": "огірок",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    main([str(path), "--api-url", "http://api.test"])

    output = capsys.readouterr().out

    assert "Унікальних рецептів: 2" in output
    assert "json: 1" in output
    assert "api: 1" in output


def test_cli_api_storage_is_idempotent(
    api_stub: tuple[list[httpx.Request], list[httpx.Client]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database = tmp_path / "api.db"

    args = [
        "--api-url",
        "http://api.test",
        "--db",
        str(database),
    ]

    main(args)

    assert "Записано в базу: 1" in capsys.readouterr().out

    main(args)

    assert "Записано в базу: 0" in capsys.readouterr().out
    assert database.exists()

    _, clients = api_stub
    assert all(client.is_closed for client in clients)


def test_cli_requires_source(
    api_stub: tuple[list[httpx.Request], list[httpx.Client]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(SystemExit) as exc:
        main([])

    assert exc.value.code == 1
    assert "не вказано жодного джерела" in caplog.text

    seen, clients = api_stub
    assert seen == []
    assert clients == []
