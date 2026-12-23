"""Optional private Telegram notifications. Never include portfolio data.

https://core.telegram.org/bots/api#sendmessage
Credentials are read on the server. They never enter the app state, backups,
HTTP responses to the browser or exception messages returned to the user.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from watch import KYIV

_TOKEN = re.compile(r"[1-9][0-9]{4,15}:[A-Za-z0-9_-]{25,100}")
_CHAT = re.compile(r"[1-9][0-9]{0,15}")
PRIVATE_FILE = "telegram.json"


def valid(token, chat):
    return (
        isinstance(token, str)
        and isinstance(chat, str)
        and bool(_TOKEN.fullmatch(token) and _CHAT.fullmatch(chat))
    )


def credentials(directory):
    token = os.getenv("EREBOR_TELEGRAM_TOKEN", "").strip()
    chat = os.getenv("EREBOR_TELEGRAM_CHAT_ID", "").strip()
    if not token and not chat:
        try:
            path = Path(directory) / PRIVATE_FILE
            if path.stat().st_size > 2048:
                return None
            conf = json.loads(path.read_text(encoding="utf-8-sig"))
            token, chat = conf["token"], conf["chat"]
        except (OSError, KeyError, ValueError, TypeError, RecursionError):
            return None
    return (token, chat) if valid(token, chat) else None


def destination(auth):
    """Bind consent to one exact bot and recipient, outside all backups."""
    if not auth:
        return ""
    return hashlib.sha256((auth[0] + "\n" + auth[1]).encode("ascii")).hexdigest()


def store_credentials(directory, token, chat):
    """Atomic, separate local file. Do not call with credentials from an import."""
    if not valid(token, chat):
        raise ValueError("Invalid bot token or private chat ID")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=directory, delete=False
    ) as tmp:
        path = Path(tmp.name)
        json.dump(dict(token=token, chat=chat), tmp)
    try:
        os.replace(path, directory / PRIVATE_FILE)
    finally:
        path.unlink(missing_ok=True)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def discover_private_chat(token, challenge, issued):
    """One optional read from a dedicated bot using a local one-time code.

    No offsets, webhook updates, retries or messages. Keep the queue intact.
    Accept only a recent, direct message from the private account itself.
    https://core.telegram.org/bots/api#getupdates
    """
    if not valid(token, "1") or not re.fullmatch(r"[a-f0-9]{32}", challenge):
        return None
    try:
        request = Request(
            f"https://api.telegram.org/bot{token}/getUpdates",
            data=json.dumps({"limit": 100, "timeout": 0}).encode("ascii"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with build_opener(_NoRedirect()).open(request, timeout=9) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            return None
        result = json.loads(raw)
        if result.get("ok") is not True or not isinstance(result.get("result"), list):
            return None
        now = int(time.time())
        if not 0 <= now - issued <= 600:
            return None
        found = set()
        for update in result["result"]:
            message = update.get("message") or {}
            chat = message.get("chat") or {}
            author = message.get("from") or {}
            sent = message.get("date")
            if (
                message.get("text") == "/start " + challenge
                and chat.get("type") == "private"
                and type(chat.get("id")) is int
                and chat["id"] == author.get("id")
                and author.get("is_bot") is False
                and not message.get("forward_origin")
                and not message.get("via_bot")
                and type(sent) is int
                and issued - 30 <= sent <= now + 30
                and valid(token, str(chat["id"]))
            ):
                found.add(str(chat["id"]))
        return found.pop() if len(found) == 1 else None
    except HTTPError as exc:
        exc.close()
        return None
    except Exception:
        # Transport exceptions can contain the credential-bearing URL.
        return None


def send(auth, text):
    """One bounded POST. Ambiguous failures aren't automatically replayed."""
    if not auth or not valid(*auth) or not text or len(text) > 4000:
        return False
    token, chat = auth
    try:
        request = Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps(
                {
                    "chat_id": chat,
                    "text": text,
                    "link_preview_options": {"is_disabled": True},
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with build_opener(_NoRedirect()).open(request, timeout=9) as response:
            result = json.loads(response.read(65536))
        return result.get("ok") is True and str(result["result"]["chat"]["id"]) == chat
    except HTTPError as exc:
        exc.close()
        return False
    except Exception:
        # A server error can contain the full credential-bearing URL.
        return False


def label(ident, catalog, english):
    # Never render free text from notes, fee amounts, wallet data or custom cards.
    m = catalog.get(ident)
    if not m or m.get("manual"):
        return "Market" if english else "Рынок"
    venue = m["protocol"]
    if m["kind"] == "defi":
        venue += " · " + m["chain"] + " · " + m["market"]
    else:
        venue += " · Earn"
    return m["asset"] + " · " + venue


def message(event, catalog, language):
    en = language == "en"

    def t(ru, eng):
        return eng if en else ru

    def percent(v):
        return f"{v:.2f}%"

    code = event["code"]
    if code in {"depeg", "peg_ok"}:
        status = (
            t("Отклонение цены", "Peg deviation")
            if code == "depeg"
            else t("Возврат в диапазон", "Back in range")
        )
        return (
            f"{event['asset']} · {status} · {event['value']:.5f} {event['currency']} "
            f"({event['pct']:+.2f}%) · CoinGecko"
        )
    if code == "digest":
        lines = [
            t("Сводка за день", "Daily summary"),
            t("Свежие ставки", "Fresh quotes")
            + f" {event['fresh']}/{event['watched']} · "
            + t("Ограничения", "Restrictions")
            + f" {event['blocked']}",
        ]
        for lead in event["leads"]:
            lines.append(
                label(lead["market"], catalog, en)
                + " · "
                + percent(lead["value"])
                + " "
                + lead.get("unit", "APR")
            )
        return "\n".join(lines)
    name = label(event["market"], catalog, en)
    if code == "blocked":
        body = {
            "withdraw": t("Вывод приостановлен", "Withdrawals paused"),
            "paused": t("Пауза вкладов", "Deposits paused"),
            "zero": t("Нулевая свободная ликвидность", "No free liquidity"),
            "check": t("Проверь доступность вклада и вывода", "Check deposits and withdrawals"),
        }[event["reason"]]
    elif code == "depth":
        body = (
            t("Снижение свободной ликвидности", "Free liquidity fell by")
            + " "
            + percent(event["pct"])
        )
    elif code in {"expiry", "expired"}:
        body = (
            t("Бонус истёк", "Bonus ended")
            if code == "expired"
            else t("Окончание бонуса", "Bonus ends")
        )
        body += (
            " "
            + datetime.fromtimestamp(event["end"], KYIV).strftime("%Y-%m-%d %H:%M")
            + t(" Киев", " Kyiv")
        )
    else:
        body = {
            "above": t("Достигнут порог", "Threshold reached"),
            "below": t("Ниже порога", "Below threshold"),
            "rise": t("Рост", "Increase"),
            "fall": t("Снижение", "Decrease"),
            "new": t("Новый вариант", "New opportunity"),
        }[code]
        body += " · "
        if "previous" in event:
            body += percent(event["previous"]) + " → "
        body += percent(event["value"]) + " " + event.get("unit", "APR")
        if "base" in event:
            body += f" ({event['base']:.2f} + {event['bonus']:.2f})"
        if catalog.get(event["market"], {}).get("kind") == "cex":
            body += t(" · проверь лимит на бирже", " · check exchange limits")
    return name + "\n" + body


def pack(rows, catalog, language):
    """Select a single bounded group and return only the IDs actually included."""
    text = "EREBOR"
    included = []
    for key, timestamp, data in rows:
        line = datetime.fromtimestamp(timestamp, KYIV).strftime("%d.%m %H:%M")
        part = "\n\n" + line + " · " + message(data, catalog, language)
        if len((text + part).encode("utf-16-le")) > 7800:
            break
        text += part
        included.append(key)
    if included:
        text += "\n\n" + ("Kyiv time" if language == "en" else "Время Киева")
    return included, text
