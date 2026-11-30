"""HTTP-сервер казино (лише стандартна бібліотека Python, нічого встановлювати не треба).

Запуск:  python server.py [порт]     далі відкрити  http://localhost:8000

Маршрути:
  GET  /                 -> сторінка web/static/index.html
  GET  /static/<файл>    -> web/static/style.css, web/static/app.js
  GET  /api/state        -> ?session=<id>             баланс гравця
  POST /api/play         -> {session, game, bet, action | choice}   гра одним запитом
  POST /api/deal         -> {session, game: 21|bj, bet}            роздача карт
  POST /api/move         -> {session, action: hit|stand}           хід гравця й результат
  POST /api/simulate     -> {session, bet, rounds}
  POST /api/reset        -> {session}
"""
import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from web.service import ApiError, CasinoService

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web", "static")
DEFAULT_PORT = 8000
MAX_BODY = 10_000

# Єдині файли, які можна віддавати клієнту (захист від виходу за межі папки web/static)
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/static/style.css": ("style.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

logger = logging.getLogger("server")


class CasinoHandler(BaseHTTPRequestHandler):
    service = CasinoService()          # спільний для всіх запитів; тести підставляють свій

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    # ---------- GET ----------

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/state":
            session = parse_qs(url.query).get("session", [""])[0]
            self._handle(lambda: self.service.state(session))
        elif url.path in STATIC_FILES:
            self._send_static(*STATIC_FILES[url.path])
        else:
            self._send_json({"ok": False, "error": "Не знайдено."}, 404)

    # ---------- POST ----------

    def do_POST(self):
        routes = {
            "/api/play": self.service.play,
            "/api/deal": self.service.deal,
            "/api/move": self.service.move,
            "/api/simulate": self.service.simulate,
            "/api/reset": lambda body: self.service.reset(body.get("session")),
        }
        action = routes.get(urlparse(self.path).path)
        if action is None:
            self._send_json({"ok": False, "error": "Не знайдено."}, 404)
            return
        self._handle(lambda: action(self._read_json()))

    # ---------- допоміжне ----------

    def _handle(self, call):
        try:
            self._send_json(call())
        except ApiError as error:
            self._send_json({"ok": False, "error": error.message}, error.status)
        except Exception:
            logger.exception("Помилка обробки запиту %s", self.path)
            self._send_json({"ok": False, "error": "Внутрішня помилка сервера."}, 500)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            raise ApiError("Некоректний Content-Length.")
        if length <= 0 or length > MAX_BODY:
            raise ApiError("Тіло запиту порожнє або завелике.")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError("Тіло запиту має бути коректним JSON.")
        if not isinstance(body, dict):
            raise ApiError("Тіло запиту має бути JSON-об'єктом.")
        return body

    def _send_json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, "application/json; charset=utf-8", data)

    def _send_static(self, filename: str, content_type: str) -> None:
        try:
            with open(os.path.join(WEB_DIR, filename), "rb") as file:
                self._send(200, content_type, file.read())
        except FileNotFoundError:
            self._send_json({"ok": False, "error": f"Файл {filename} не знайдено."}, 404)

    def _send(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")   # дозволяє відкривати сторінку не з цього сервера
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):      # запити пишемо в casino.log, а не в консоль
        logger.info("%s - %s", self.address_string(), fmt % args)


def make_server(port: int = DEFAULT_PORT, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), CasinoHandler)


def main(argv: list) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        filename=os.path.join(BASE_DIR, "casino.log"),
        encoding="utf-8",
    )
    port = int(argv[0]) if argv else DEFAULT_PORT
    server = make_server(port)
    print(f"Казино запущено: http://localhost:{port}  (зупинити: Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер зупинено.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
