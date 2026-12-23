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
import pegs
import telegram_delivery as tg
from storage import Conflict, Database, encode, epoch, iso, require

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
        self.delivery_lock = threading.Lock()
        self.last_test = -60.0
        self.notify_tick = 0
        self.notify_error = False
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.running = False
        self.next_check = time.time()
        self.last_start = 0
        self.last_error = ""
        self.token = secrets.token_urlsafe(32)
        self.cache = {}
        self.discoveries = []
        self.chart_lock = threading.BoundedSemaphore(3)
        self.by_id = {d["id"]: d for d in db.catalogue}

    def new_offers(self):
        # Review-only, in memory, never enters the ledger, notes, alerts or history.
        now = time.time()
        return [
            d
            for d in self.discoveries
            if -300 <= now - epoch(d["at"]) < 5400
            and (not d.get("bonusEnd") or epoch(d["bonusEnd"]) > now)
        ]

    def status(self):
        return dict(
            running=self.running,
            offline=self.offline,
            next=iso(self.next_check),
            lastError=self.last_error,
            lastStart=self.last_start,
            notifyTick=self.notify_tick,
            notifyError=self.notify_error,
            configured=bool(tg.credentials(self.db.path.parent)),
        )

    def tick(self):
        if self.offline or self.running:
            return
        now = time.time()
        with self.lock:
            if self.last_start > now + 60 or self.next_check > now + HOUR + 60:
                # Wake up after a backwards clock correction, even on first launch.
                self.last_start = 0
                self.next_check = now
        if now >= self.next_check and self.db.preferences()[1]["auto"]:
            if self.start(automatic=True):
                return
        self.deliver()

    def schedule(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                # Keep the scheduler alive through a temporary SQLite lock.
                self.last_error = f"Не удалось записать обновление ({type(exc).__name__})"
            self.stop.wait(10)

    def start(self, automatic=False, retry=False):
        with self.lock:
            now = time.time()
            if self.offline or self.running or 0 <= now - self.last_start < 30:
                return False
            targets = self.db.retry_ids() if retry else None
            if retry and not targets:
                return False
            previous_start, previous_next = self.last_start, self.next_check
            self.running = True
            self.last_start = now
            # A retry never replaces a full scan, even if the hourly check is due.
            if not retry and (automatic or self.next_check <= now):
                self.next_check = now + HOUR
            try:
                threading.Thread(target=self.refresh, args=(targets,), daemon=True).start()
            except RuntimeError:
                self.running = False
                self.last_start, self.next_check = previous_start, previous_next
                raise
            return True

    def deliver(self):
        if self.offline:
            return
        with self.delivery_lock:
            credentials = tg.credentials(self.db.path.parent)
            previous = self.db.dispatch_changes
            ids, message = self.db.dispatch(int(time.time()), target=tg.destination(credentials))
            if ids:
                self.notify_error = not tg.send(credentials, message)
                self.db.confirm(ids, not self.notify_error)
            if self.db.dispatch_changes != previous:
                self.notify_tick += 1

    def set_delivery(self, on):
        require(type(on) is bool)
        with self.delivery_lock:
            credentials = tg.credentials(self.db.path.parent)
            if on and (self.offline or not credentials):
                return False
            self.db.delivery_enabled(on, tg.destination(credentials))
            self.notify_tick += 1
            self.notify_error = False
            return True

    def test_delivery(self, language):
        if self.offline:
            return "offline"
        with self.delivery_lock:
            auth = tg.credentials(self.db.path.parent)
            if not auth:
                return "missing"
            if time.monotonic() - self.last_test < 30:
                return "wait"
            self.last_test = time.monotonic()
            message = (
                "EREBOR · Test notification"
                if language == "en"
                else "EREBOR · Проверка уведомлений"
            )
            return "sent" if tg.send(auth, message) else "failed"

    def refresh(self, only=None):
        if self.offline:
            return
        self.last_error = ""
        try:
            quotes = {}
            errors = []
            prices = {}
            with ThreadPoolExecutor(max_workers=3) as pool:
                protocols, venues = {}, {}
                defi_args = {"inventory": protocols} if only is None else {"only": only}
                cex_args = {"inventory": venues} if only is None else {"only": only}
                tasks = {}
                if only is None or any(self.by_id[i]["kind"] == "defi" for i in only):
                    tasks[pool.submit(defi.refresh, **defi_args)] = "DeFi"
                if only is None or any(self.by_id[i]["kind"] == "cex" for i in only):
                    tasks[pool.submit(exchanges.refresh, scan=True, **cex_args)] = "Биржи"
                if only is None:
                    tasks[pool.submit(pegs.refresh)] = "Котировки"
                for task in as_completed(tasks):
                    try:
                        if tasks[task] == "Котировки":
                            prices = task.result()
                            if len(prices) < len(pegs.IDS):
                                errors.append(
                                    f"CoinGecko · получено цен: {len(prices)}/{len(pegs.IDS)}."
                                )
                            continue
                        batch, warnings = task.result()
                        quotes.update(batch)
                        errors.extend(warnings)
                    except Exception as exc:
                        errors.append(f"{tasks[task]} · сбой источника ({type(exc).__name__})")
            n = self.db.record(quotes, errors, prices, only=only)
            if only is None:
                extras = {
                    (c["venue"], c["asset"]): dict(
                        protocol=c["venue"],
                        asset=c["asset"],
                        at=iso(),
                        chain="CEX",
                        unit=c["unit"],
                        rate=c["rate"],
                        conditional=c["coverage"] == "conditional",
                    )
                    for c in venues.get("candidates", [])
                    if c["coverage"] in ("published", "conditional")
                }
                self.discoveries = [*protocols.get("candidates", []), *extras.values()][:100]
            print(f"[{iso()}] {n} updated, {len(errors)} warnings.", flush=True)
        except Exception as exc:
            self.last_error = f"Не удалось записать обновление ({type(exc).__name__})"
            print(self.last_error, file=sys.stderr)
        finally:
            self.running = False

    def chart(self, ident):
        """Fetch only a known public pool id, never a user-supplied URL."""
        local = self.db.history(ident)
        market = self.by_id.get(ident, {})
        pool = None if market.get("localHistoryOnly") else market.get("poolId")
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
                    remote = defi.chart_points(series, market)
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
                retry = payload.get("retry", False)
                require(type(retry) is bool)
                return self.reply(200, dict(started=app.start(retry=retry), **app.status()))
            if path == "/api/telegram":
                return self.reply(200, {"ok": app.set_delivery(payload.get("on"))})
            if path == "/api/telegram/test":
                return self.reply(200, {"status": app.test_delivery(payload.get("language"))})
            if path in ("/api/save", "/api/restore"):
                backup = path.endswith("restore")
                if backup:
                    require(
                        payload.get("format") == "erebor-1"
                        and isinstance(payload.get("history"), list)
                    )
                if backup:
                    with app.delivery_lock:
                        rev = app.db.save(
                            payload["rev"],
                            payload["state"],
                            payload["history"],
                            payload.get("ratings"),
                        )
                else:
                    rev = app.db.save(payload["rev"], payload["state"])
                return self.reply(200, {"rev": rev})
        elif path == "/api/state":
            return self.reply(
                200, dict(**app.db.read(), sync=app.status(), discoveries=app.new_offers())
            )
        elif path == "/api/sync":
            return self.reply(200, app.status())
        elif path == "/api/backup":
            return self.reply(200, app.db.backup())
        elif path.startswith("/api/ratings/"):
            ident = path.split("/")[-1]
            require(ident in app.by_id or ident.startswith("user-"))
            return self.reply(200, {"history": app.db.rating_history(ident)})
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
    parser.add_argument(
        "--setup-telegram",
        action="store_true",
        help="Configure local bot credentials, without sending a message",
    )
    opt = parser.parse_args()
    if opt.setup_telegram:
        from getpass import getpass

        if not sys.stdin.isatty():
            sys.exit("Run setup in a private interactive terminal.")
        print(
            "Use a private chat with your own bot. The token will be stored locally in plaintext."
        )
        print("Файл с токеном будет храниться на этом компьютере без шифрования.")
        token = getpass("Bot token / Токен бота: ").strip()
        if not tg.valid(token, "1"):
            sys.exit("Invalid token format. / Проверь формат токена.")
        chat = getpass(
            "Private chat ID or Enter to find it / ID личного чата или Enter для поиска: "
        ).strip()
        if not chat:
            if opt.offline:
                sys.exit("Offline. Enter a known ID. / В офлайн-режиме укажи ID вручную.")
            issued = int(time.time())
            challenge = secrets.token_hex(16)
            print("Only use your own dedicated bot. No webhooks or other polling clients.")
            print("Только для отдельного личного бота без вебхуков и других приложений.")
            print("Privately send this command to your bot within 10 min. Keep it secret.")
            print(
                "В течение 10 минут отправь команду в личный чат со своим ботом. Не делись кодом."
            )
            print("/start " + challenge)
            input(
                "Enter for one Telegram getUpdates request / Enter для одной проверки в Telegram "
            )
            chat = tg.discover_private_chat(token, challenge, issued)
            if not chat:
                sys.exit(
                    "No unique match. Nothing saved. / Чат не найден однозначно. Данные не изменены."
                )
        if not tg.valid(token, chat):
            sys.exit("Invalid format. No changes. / Проверь формат данных. Изменений нет.")
        directory = data_dir()
        target = directory / tg.PRIVATE_FILE
        if (
            target.exists()
            and input("Replace local credentials? / Заменить данные? [y/N] ").lower() != "y"
        ):
            return
        # Replacing a destination must not activate it without the local opt-in.
        Database(
            directory / "erebor.sqlite3", defi.catalog() + exchanges.catalog()
        ).delivery_enabled(False)
        tg.store_credentials(directory, token, chat)
        print("Saved. Enable Telegram in Settings. / Сохранено. Включи Telegram в настройках.")
        return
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
