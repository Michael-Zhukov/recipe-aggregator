"""Підставний API для заняття № 10.

Розробляти інтеграцію, «стукаючи» в чужий сервіс, незручно й нечемно:
ви не керуєте його відповідями й швидко впираєтесь в обмеження частоти.
Цей сервер уміє відтворювати потрібні ситуації на вимогу.

Маршрути:
    /recipes?page=1&per_page=100   нормальна посторінкова видача, 250 записів
    /flaky                           500, 500, далі 200
    /throttled                       429 з заголовком Retry-After: 1, далі 200
    /missing                         завжди 404
    /slow                            відповідає через 5 секунд
    /broken                          200 з тілом, яке не є JSON
    /stats                           скільки запитів і зʼєднань отримав сервер
    /reset                           обнулити лічильники, не перезапускаючи сервер

Запуск:
    python scripts/fake_api.py --port 8099

Жодних залежностей: усе зі стандартної бібліотеки. Сервер запускають в
окремому вікні термінала й лишають працювати на весь час заняття.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar
from urllib.parse import parse_qs, urlparse

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8099
DEFAULT_COUNT = 250
DEFAULT_SLOW = 5.0
DEFAULT_PER_PAGE = 100
MAX_PER_PAGE = 1000

# Маршрути, які обслуговують саму демонстрацію, а не імітують API.
# До лічильників вони не потрапляють, інакше /stats рахував би сам себе.
SERVICE_PATHS = frozenset({"/stats", "/reset"})

# ─────────────────────────────────────────────────────────── дані


def build_recipes(count: int = DEFAULT_COUNT) -> list[dict[str, Any]]:
    """Створює детермінований набір унікальних рецептів для Recipe Aggregator."""
    dishes = [
        ("овочевий суп", "супи", "картопля"),
        ("курячий суп", "супи", "курка"),
        ("салат з огірків", "салати", "огірок"),
        ("салат з моркви", "салати", "морква"),
        ("рис з овочами", "основні страви", "рис"),
        ("печена картопля", "основні страви", "картопля"),
        ("яблучний пиріг", "десерти", "яблуко"),
        ("сирна запіканка", "десерти", "сир"),
        ("вівсяна каша", "сніданки", "вівсянка"),
        ("омлет", "сніданки", "яйця"),
    ]
    items: list[dict[str, Any]] = []
    for index in range(count):
        title, category, ingredient = dishes[index % len(dishes)]
        items.append(
            {
                "title": f"{title} — варіант {index // len(dishes) + 1}",
                "category": category,
                "cooking_time": None if index % 7 == 6 else 10 + index % 81,
                "main_ingredient": ingredient,
            }
        )
    return items


# ─────────────────────────────────────────────────────── лічильники


class Counters:
    """Лічильники запитів і зʼєднань. Один екземпляр на сервер."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests = 0
        self.connections = 0
        self.routes: dict[str, int] = {}

    def count_connection(self) -> None:
        with self._lock:
            self.connections += 1

    def count_request(self, path: str) -> int:
        """Рахує звернення й повертає його порядковий номер для цього шляху.

        Номер потрібен маршрутам, поведінка яких залежить від спроби:
        /flaky віддає 500 на першу й другу, /throttled — 429 на першу.
        """
        with self._lock:
            self.requests += 1
            number = self.routes.get(path, 0) + 1
            self.routes[path] = number
            return number

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "routes": dict(self.routes),
                "requests": self.requests,
                "connections": self.connections,
            }

    def reset(self) -> None:
        with self._lock:
            self.requests = 0
            self.connections = 0
            self.routes.clear()


# ─────────────────────────────────────────────────────── обробник


class FakeApiHandler(BaseHTTPRequestHandler):
    """Обробник запитів. Один екземпляр на зʼєднання, не на запит."""

    # HTTP/1.1 обовʼязковий: без нього кожен запит відкривав би нове
    # зʼєднання, і дослід «ціна клієнта» завжди показував би
    # connections == requests.
    protocol_version = "HTTP/1.1"
    server_version = "FakeRecipeAPI/1.0"
    sys_version = ""

    # Без TCP_NODELAY алгоритм Нейгла притримує другий запис (тіло
    # відповіді) до підтвердження першого (заголовків). На триманому
    # зʼєднанні це дає затримку близько 40 мс на кожну відповідь — і
    # дослід «ціна клієнта» показав би, що тримати зʼєднання
    # невигідно, хоча насправді навпаки.
    disable_nagle_algorithm = True

    # Проставляються під час створення сервера.
    recipes: ClassVar[list[dict[str, Any]]] = []
    counters: ClassVar[Counters] = Counters()
    slow_seconds: ClassVar[float] = DEFAULT_SLOW
    quiet: ClassVar[bool] = False

    #: чи зараховано це зʼєднання до лічильника
    counted: bool = False

    # ------------------------------------------------------ службове

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Один рядок на запит: час, код відповіді, маршрут.

        Стандартний вивід BaseHTTPRequestHandler займає три рядки й не
        показує коду. А саме код тут і цікавий: на занятті видно, як
        зʼявляються 500, 429 і 404.
        """
        if self.quiet:
            return
        sys.stderr.write(f"{time.strftime('%H:%M:%S')}  {code}  {self.requestline}\n")
        sys.stderr.flush()

    def log_error(self, format: str, *args: Any) -> None:
        """Помилки розбору запиту виводяться тим самим рядком."""
        if not self.quiet:
            sys.stderr.write(f"{time.strftime('%H:%M:%S')}  {format % args}\n")
            sys.stderr.flush()

    def setup(self) -> None:
        super().setup()
        # setup() викликається раз на зʼєднання, а handle() всередині
        # себе обробляє всі запити цього зʼєднання. Та рахувати
        # зʼєднання просто тут не можна: звернення по /stats відкрило б
        # своє власне й зіпсувало б показник. Тому зʼєднання
        # зараховують під час першого ж запиту до справжнього маршруту.
        self.counted = False

    def handle_one_request(self) -> None:
        """Обгортка, яка не дає обриву клієнта засипати екран трасуванням."""
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError, TimeoutError):
            self.close_connection = True

    # ------------------------------------------------------ маршрути

    # імʼя методу визначає BaseHTTPRequestHandler: do_<МЕТОД>
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path in SERVICE_PATHS:
            self._service(path)
            return

        if not self.counted:
            self.counted = True
            self.counters.count_connection()
        number = self.counters.count_request(path)
        query = parse_qs(parsed.query)

        if path == "/recipes":
            self._recipes(query)
        elif path == "/flaky":
            self._flaky(number)
        elif path == "/throttled":
            self._throttled(number)
        elif path == "/missing":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        elif path == "/slow":
            self._slow()
        elif path == "/broken":
            self._broken()
        elif path == "/":
            self._json(HTTPStatus.OK, {"routes": sorted(self._known())})
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": f"unknown route: {path}"})

    def _known(self) -> list[str]:
        return [
            "/recipes",
            "/flaky",
            "/throttled",
            "/missing",
            "/slow",
            "/broken",
            "/stats",
            "/reset",
        ]

    def _service(self, path: str) -> None:
        if path == "/stats":
            self._json(HTTPStatus.OK, self.counters.snapshot())
        else:
            self.counters.reset()
            self._json(HTTPStatus.OK, {"reset": True})

    # --------------------------------------------- нормальна видача

    def _recipes(self, query: dict[str, list[str]]) -> None:
        page = _positive(query, "page", default=1)
        per_page = _positive(query, "per_page", default=DEFAULT_PER_PAGE)
        if page is None or per_page is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "page і per_page мають бути цілими > 0"})
            return
        per_page = min(per_page, MAX_PER_PAGE)

        start = (page - 1) * per_page
        items = self.recipes[start : start + per_page]
        self._json(
            HTTPStatus.OK,
            {
                "items": items,
                "page": page,
                "per_page": per_page,
                "total": len(self.recipes),
            },
        )

    # ------------------------------------------------- імітація збоїв

    def _flaky(self, number: int) -> None:
        """500, 500, далі 200 — і так по колу, щоб дослід можна було повторити."""
        if number % 3 in (1, 2):
            self._json(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "тимчасовий збій", "attempt": number}
            )
        else:
            self._json(HTTPStatus.OK, {"items": self.recipes[:3], "attempt": number})

    def _throttled(self, number: int) -> None:
        """429 з Retry-After: 1, далі 200 — теж по колу."""
        if number % 2 == 1:
            self._json(
                HTTPStatus.TOO_MANY_REQUESTS,
                {"error": "забагато запитів", "attempt": number},
                extra={"Retry-After": "1"},
            )
        else:
            self._json(HTTPStatus.OK, {"items": self.recipes[:3], "attempt": number})

    def _slow(self) -> None:
        """Відповідає із затримкою — щоб спрацював таймаут клієнта.

        Сервер багатопотоковий, тому ця пауза не блокує інші маршрути:
        поки одне вікно чекає на /slow, друге спокійно читає /recipes.
        """
        time.sleep(self.slow_seconds)
        self._json(HTTPStatus.OK, {"items": [], "slept": self.slow_seconds})

    def _broken(self) -> None:
        """200, але тіло не є JSON: клієнт має впасти на розборі, а не на коді."""
        body = b"{'items': [ this is not JSON at all "
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------------------------------------------------- надсилання

    def _json(
        self, status: HTTPStatus, payload: dict[str, Any], extra: dict[str, str] | None = None
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        # Content-Length обовʼязковий: без нього HTTP/1.1 не зможе
        # лишити зʼєднання відкритим, і лічильник зʼєднань зросте.
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


def _positive(query: dict[str, list[str]], name: str, default: int) -> int | None:
    """Ціле число з рядка запиту; None означає некоректне значення."""
    values = query.get(name)
    if not values:
        return default
    try:
        number = int(values[0])
    except ValueError:
        return None
    return number if number > 0 else None


# ───────────────────────────────────────────────────────── запуск


def make_server(host: str, port: int, count: int, slow: float, quiet: bool) -> ThreadingHTTPServer:
    """Збирає сервер. Винесено окремо, щоб його можна було запустити з тесту."""
    recipes = build_recipes(count)
    counters = Counters()

    class Handler(FakeApiHandler):
        pass

    Handler.recipes = recipes
    Handler.counters = counters
    Handler.slow_seconds = slow
    Handler.quiet = quiet

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Підставний API для заняття № 10")
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"адреса (усталено {DEFAULT_HOST})")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"порт (усталено {DEFAULT_PORT}); 0 — обере система",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=DEFAULT_COUNT,
        help=f"скільки рецептів у наборі (усталено {DEFAULT_COUNT})",
    )
    parser.add_argument(
        "--slow",
        type=float,
        default=DEFAULT_SLOW,
        help=f"затримка маршруту /slow у секундах (усталено {DEFAULT_SLOW:g})",
    )
    parser.add_argument("--quiet", action="store_true", help="не друкувати кожен запит")
    args = parser.parse_args(argv)

    if args.count < 1:
        parser.error("--count має бути додатним")

    try:
        server = make_server(args.host, args.port, args.count, args.slow, args.quiet)
    except OSError as exc:
        print(f"не вдалося зайняти {args.host}:{args.port} — {exc}", file=sys.stderr)
        print(
            "порт уже зайнятий попереднім запуском; зупиніть його "
            "або візьміть інший номер ключем --port",
            file=sys.stderr,
        )
        return 1

    bound = server.socket.getsockname()
    host, port = str(bound[0]), int(bound[1])
    print(f"Підставний API слухає http://{host}:{port}")
    print(f"Рецептів у наборі: {args.count}")
    sys.stdout.flush()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nсервер зупинено")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
