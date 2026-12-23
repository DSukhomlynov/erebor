"""EREBOR — loopback-only application. Python 3.10+, standard library."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import defi
import exchanges
from storage import Conflict, Database, encode, epoch, iso, number, require

WEB = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html")}
for ext, mime in (("js", "text/javascript"), ("css", "text/css"), ("svg", "image/svg+xml")):
    FILES.update({"/" + x.name: (x.name, mime) for x in WEB.glob("*." + ext)})
HOUR = 3600


def data_dir():
    override = os.environ.get("EREBOR_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        return Path(os.getenv("LOCALAPPDATA", Path.home())) / "Erebor"
    return Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "erebor"


class Monitor:
    def __init__(self, db, offline=False):
        self.db = db
        self.offline = offline
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.running = False
        self.next_check = time.time()
        self.last_start = 0
        self.last_error = ""
        self.token = secrets.token_urlsafe(32)
        self.cache = {}
        self.chart_lock = threading.BoundedSemaphore(3)
        self.by_id = {d["id"]: d for d in db.catalogue}

    def status(self):
        return dict(
            running=self.running,
            offline=self.offline,
            next=iso(self.next_check),
            lastError=self.last_error,
            lastStart=self.last_start,
        )

    def schedule(self):
        while not self.stop.is_set():
            if not self.offline and not self.running and time.time() >= self.next_check:
                if self.db.preferences()[1]["auto"]:
                    self.start()
            self.stop.wait(10)

    def start(self):
        with self.lock:
            if self.offline or self.running or time.time() - self.last_start < 30:
                return False
            self.running = True
            self.last_start = time.time()
            self.next_check = self.last_start + HOUR
            threading.Thread(target=self.refresh, daemon=True).start()
            return True

    def refresh(self):
        self.last_error = ""
        try:
            quotes = {}
            errors = []
            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks = {
                    pool.submit(m.refresh): name
                    for m, name in ((defi, "DeFi"), (exchanges, "Биржи"))
                }
                for task in as_completed(tasks):
                    try:
                        batch, warnings = task.result()
                        quotes.update(batch)
                        errors.extend(warnings)
                    except Exception as exc:
                        errors.append(f"{tasks[task]} · сбой источника ({type(exc).__name__})")
            n = self.db.record(quotes, errors)
            print(f"[{iso()}] {n} updated, {len(errors)} warnings.", flush=True)
        except Exception as exc:
            self.last_error = f"Не удалось записать обновление ({type(exc).__name__})"
            print(self.last_error, file=sys.stderr)
        finally:
            self.running = False

    def chart(self, ident):
        """Fetch only a known public pool id, never a user-supplied URL."""
        local = self.db.history(ident)
        pool = self.by_id.get(ident, {}).get("poolId")
        remote = []
        warning = ""
        if not self.offline and pool and re.fullmatch(r"[a-f0-9-]{36}", pool):
            t, remote = self.cache.get(pool, (0, []))
            if t + 3600 < time.time() and self.chart_lock.acquire(False):
                try:
                    key = os.getenv("DEFILLAMA_API_KEY", "").strip() or None
                    url = (
                        "https://pro-api.llama.fi/yields/v1/chart/"
                        if key
                        else "https://yields.llama.fi/chart/"
                    ) + pool
                    series = defi._fetch(
                        url,
                        deadline=time.monotonic() + 11,
                        key=key,
                        max_bytes=5_000_000,
                        timeout=10,
                    )
                    now = time.time()
                    remote = [
                        dict(
                            at=v["timestamp"],
                            rate=v["apy"],
                            base=v.get("apyBase"),
                            bonus=v.get("apyReward"),
                        )
                        for v in series
                        if now - 31 * 86400 < epoch(v.get("timestamp")) <= now + 300
                        and number(v.get("apy"), -100, 1e6)
                    ]
                    self.cache[pool] = (now, remote)
                except Exception:
                    warning = "Дневная история источника недоступна"
                finally:
                    self.chart_lock.release()
        return dict(local=local, remote=remote, warning=warning)


class Handler(BaseHTTPRequestHandler):
    server_version = "Erebor"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def reply(self, code, content, mime="application/json", extra=None):
        body = content if isinstance(content, bytes) else encode(content).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'",
        )
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self, write=False):
        app = self.server.monitor
        path = urlsplit(self.path).path
        host = self.server.host
        if (
            self.headers.get("Host") != host
            or self.headers.get("Origin", "http://" + host) != "http://" + host
        ):
            return self.reply(403, {"error": "Доступ только с локального адреса"})
        if not write and path in FILES:
            name, mime = FILES[path]
            body = (WEB / name).read_bytes()
            if path == "/":
                body = body.replace(b"__TOKEN__", app.token.encode())
            return self.reply(200, body, mime)
        if not secrets.compare_digest(
            self.headers.get("X-Erebor", "").encode(), app.token.encode()
        ):
            return self.reply(403, {"error": "Обнови страницу, чтобы восстановить сессию"})
        if write:
            size = int(self.headers.get("Content-Length", 0))
            if self.headers.get_content_type() != "application/json" or not 0 < size <= 48_000_000:
                return self.reply(400, {"error": "Неверный размер или формат запроса"})
            payload = json.loads(self.rfile.read(size))
            require(isinstance(payload, dict))
            if path == "/api/refresh":
                return self.reply(200, dict(started=app.start(), **app.status()))
            if path in ("/api/save", "/api/restore"):
                backup = path.endswith("restore")
                if backup:
                    require(
                        payload.get("format") == "erebor-1"
                        and isinstance(payload.get("history"), list)
                    )
                rev = app.db.save(
                    payload["rev"], payload["state"], payload["history"] if backup else None
                )
                return self.reply(200, {"rev": rev})
        elif path == "/api/state":
            return self.reply(200, dict(**app.db.read(), sync=app.status()))
        elif path == "/api/sync":
            return self.reply(200, app.status())
        elif path == "/api/backup":
            return self.reply(200, app.db.backup())
        elif path.startswith("/api/chart/"):
            ident = path.split("/")[-1]
            require(ident in app.by_id or ident.startswith("user-"))
            return self.reply(200, app.chart(ident))
        return self.reply(404, {"error": "Страница не найдена"})

    def process(self, write):
        try:
            self.dispatch(write)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Conflict:
            self.reply(
                409, {"error": "Другая вкладка изменила данные. Обнови страницу перед повтором."}
            )
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError):
            self.reply(400, {"error": "Проверь заполненные поля и формат данных"})
        except Exception:
            self.reply(
                500, {"error": "Ошибка локального хранилища. Проверь доступ к папке данных."}
            )

    def do_GET(self):
        self.process(False)

    def do_POST(self):
        self.process(True)


def server_for(monitor, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.monitor = monitor
    server.host = "127.0.0.1:" + str(server.server_port)
    return server


def main():
    parser = argparse.ArgumentParser(description="EREBOR · local stablecoin monitor")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--offline", action="store_true", help="Disable all external requests")
    parser.add_argument("--no-browser", action="store_true")
    opt = parser.parse_args()
    db = Database(data_dir() / "erebor.sqlite3", defi.catalog() + exchanges.catalog())
    monitor = Monitor(db, opt.offline)
    try:
        server = server_for(monitor, opt.port)
    except OSError:
        sys.exit("Cannot open port. Check if Erebor is running or try --port 8792.")
    url = "http://" + server.host + "/"
    print("EREBOR |", url, "| Ctrl+C to stop", flush=True)
    threading.Thread(target=monitor.schedule, daemon=True).start()
    if not opt.no_browser:
        threading.Timer(0.45, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
