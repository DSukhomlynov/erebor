"""Read-only public CEX feeds. Percent units, never API keys or user balances.

Public APIs: Bybit Earn, Gate Fixed Term and OKX lending. Other feeds parse
visible, English product-specific sections and fail closed on mixed terms.
See each catalogue row's url/infoUrl for the source and product conditions.
"""

import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


def catalog():
    return json.loads(Path(__file__).with_name("exchanges.json").read_bytes())


_API = {
    "Bybit": "https://api.bybit.com/v5/earn/product?category=FlexibleSaving",
    "Gate Fixed": "https://api.gateio.ws/api/v4/earn/fixed-term/product?type=1&page=1&limit=100",
    "OKX": "https://www.okx.com/api/v5/finance/savings/lending-rate-summary",
}
_LIMIT = 4 * 1024 * 1024
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,5}|[0-9]{1,15})(?:\.[0-9]{1,12})?"
_RATE = r"([0-9]{1,4}(?:\.[0-9]{1,12})?)\s*%"
_RANGE = _RATE + r"(?:\s*~\s*" + _RATE + r")?"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _Text(HTMLParser):
    """Ignore nonvisible scripts, templates, graphics and styles, preserving rows."""

    skipped = {"script", "style", "template", "svg", "noscript"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.skipped:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in self.skipped:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def text(self):
        self.close()
        return " ".join(" ".join(self.parts).replace("\u200e", "").split())


def _download(source, rows):
    url = _API.get(source, rows[0]["url"])
    req = Request(
        url,
        headers={
            "User-Agent": "Erebor/0.1 Stablecoin public earn monitor",
            "Accept": "application/json,text/html",
            "Accept-Language": "en-US,en;q=0.8",
            "Accept-Encoding": "identity",
        },
    )
    with build_opener(_NoRedirect()).open(req, timeout=8) as resp:
        raw = resp.read(_LIMIT + 1)
        if resp.status != 200 or not raw or len(raw) > _LIMIT:
            raise ValueError("Empty or invalid response")
    if source in _API:
        return json.loads(raw)
    parser = _Text()
    parser.feed(raw.decode("utf-8"))
    return parser.text()


def _number(value):
    s = str(value)
    if not re.fullmatch(_NUMBER, s):
        raise ValueError("Unexpected amount")
    return Decimal(s.replace(",", ""))


def _fmt(value):
    return f"{value:,f}".replace(",", " ").replace(".", ",")


def _limits(start, stop, asset):
    low, high = _number(start), _number(stop)
    if high <= 0 or low > high:
        raise ValueError("Invalid product limit")
    return f"{_fmt(low)} – {_fmt(high)} {asset}"


def _quote(row, value, limit=None, unit="APR", **extras):
    pct = float(_number(value))
    if not 0 <= pct <= 1000:
        raise ValueError("Invalid rate")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {
        "rate": pct,
        "unit": unit,
        "base": None,
        "bonus": None,
        "reward": "",
        "volume": None,
        "available": None,
        "days": 0,
        "at": stamp,
        "source": row["liveSource"],
        "limit": limit or row["limit"],
        "snapshot": False,
        **extras,
    }


def _unique(items):
    values = list(items)
    if len(values) != 1:
        raise ValueError("Absent or ambiguous product")
    return values[0]


def _bybit(data, row):
    # https://bybit-exchange.github.io/docs/v5/finance/earn/easy-onchain/product-info
    if data["retCode"] != 0:
        return
    asset = row["asset"]
    item = _unique(
        p
        for p in data["result"]["list"]
        if p["category"] == "FlexibleSaving"
        and p["coin"] == asset
        and p.get("status", "Available") == "Available"
        and p.get("term", 0) in (0, "0")
    )
    match = re.fullmatch(_RATE, item["estimateApr"])
    if not match:
        return
    pct = match[1]
    limit = _limits(item["minStakeAmount"], item["maxStakeAmount"], asset)
    return _quote(row, pct, limit + " · без промобонусов")


def _gate_fixed(data, row):
    # One regular, publicly visible product by ID, currency and exact term.
    if data["code"] != 0:
        return
    item = _unique(p for p in data["data"]["list"] if p["id"] == row["productId"])
    if (
        item["asset"] != row["asset"]
        or item["lock_up_period"] != row["term"]
        or item["type"] != 1
        or item["status"] != 2
        or item["sale_status"] != 1
        or item.get("min_vip", 0)
        or item.get("max_vip", 0)
        or item.get("user_white_list_turn_on", 0)
        or item.get("for_user_crowd")
        or item.get("show_status", 1) != 1
        or item.get("sale_start_at", 0) > time.time()
    ):
        return
    limit = _limits(item["min_lend_amount"], item["user_max_lend_amount"], row["asset"])
    return _quote(row, _number(item["year_rate"]) * 100, limit + f" · {row['term']} дн.")


def _okx(data, row):
    # preRate is the last annual borrower rate. Never label as investor earnings.
    if data["code"] == "0":
        item = _unique(p for p in data["data"] if p["ccy"] == row["asset"])
        return _quote(row, _number(item["preRate"]) * 100, indicative=True)


def _okx_promo(text, row):
    asset = row["asset"]
    eligible = re.search(
        rf"\b{asset}\s+{_RATE}(?:\s+Flexible/Fixed\s+{_RATE})?"
        rf"\s+Bonus\s+{_RATE}\s+bonus for ([0-9]{{1,3}}) days\s*\|\s*"
        rf"New users only Flexible Subscribe\b",
        text,
    )
    table = text.partition("Crypto Individual limit Bonus APR ")[2]
    cap = re.search(rf"\b{asset}\s+({_NUMBER})\s+{_RATE}", table)
    if eligible and cap and _number(eligible[3]) == _number(cap[2]) and _number(cap[1]) > 0:
        return _quote(
            row,
            cap[2],
            f"Новым · до {_fmt(_number(cap[1]))} {asset} · {eligible[4]} дн.",
            conditional=True,
        )


def _whitebit(text, row):
    table = text.partition("Assets Rate Deposit range ")[2].partition("Security of assets")[0]
    asset = row["asset"]
    match = re.search(
        rf"\b{asset}\s+{_RATE}\s+({_NUMBER})\s*[-–]\s*({_NUMBER})"
        rf"\s+{asset}\s+Choose plan\b",
        table,
    )
    if match:
        return _quote(row, match[1], _limits(match[2], match[3], asset))


def _kraken(text, row):
    asset = row["asset"]
    heading = f"How much can I earn on {asset}?"
    section = text.partition(heading)[2].partition("Availability")[0].partition("What is ")[0]
    no_plus = re.search(r"Non-subscribers\s*:\s*Earn up to\s+" + _RATE + r"\s*APY", section)
    cap = re.search(rf"({_NUMBER})\s+{asset} holdings cap", section)
    if cap:
        limit = f"До {_fmt(_number(cap[1]))} {asset}"
    elif f"rewards on any amount of {asset}" in section:
        limit = "Без лимита суммы"
    else:
        limit = row["limit"]
    if no_plus:
        return _quote(row, no_plus[1], limit + " · без Kraken+", unit="APY", reward=asset)


def _gate(text, row):
    # The combined flexible/fixed table is not specific enough. Only take a
    # recommended card explicitly marked as flexible and open for enrollment.
    cards = text.partition("Recommended ")[2].partition("Market All Products")[0]
    match = re.search(rf"\b{row['asset'].upper()} Flexible {_RATE} Est\. APR Subscribe\b", cards)
    if match:
        return _quote(row, match[1])


def _flexible(text, row):
    asset = row["asset"]
    if row["liveSource"] == "Bitget":
        table = text.partition("Coin APR Period Action ")[2].partition("FAQ")[0]
        pattern = rf"\b{asset}\s+{_RANGE}\s+(?:Flexible\s+){{1,25}}Subscribe now\b"
    else:
        table = text.partition("Coin APR Duration(Days) ")[2].partition("Learn More")[0]
        pattern = rf"\b{asset}\s+{_RANGE}\s+Flexible(?= |$)(?!\s*[/|])"
    match = re.search(pattern, table)
    if match:
        low, high = match.groups()
        if not high:
            return _quote(row, low)
        if _number(high) >= _number(low):
            return _quote(
                row,
                high,
                f"{_fmt(_number(low))}–{_fmt(_number(high))}% · лимит не подтверждён",
                conditional=True,
            )


_PARSE = {
    "WhiteBIT": _whitebit,
    "Kraken": _kraken,
    "Bybit": _bybit,
    "OKX": _okx,
    "OKX Promo": _okx_promo,
    "Gate": _gate,
    "Gate Fixed": _gate_fixed,
    "Bitget": _flexible,
    "Binance": _flexible,
}


def _load(source, rows):
    try:
        feed = _download(source, rows)
    except HTTPError as exc:
        return {}, [f"{source} · HTTP {exc.code}. Проверьте доступ на сайте биржи."]
    except (OSError, ValueError, RecursionError, AssertionError):
        return {}, [f"{source} · ответ не получен или не распознан."]
    quotes = {}
    for row in rows:
        try:
            value = _PARSE[source](feed, row)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            value = None
        if value is not None:
            quotes[row["id"]] = value
    messages = []
    if len(quotes) != len(rows):
        messages.append(
            f"{source} · подтверждено ставок {len(quotes)} из {len(rows)}. "
            "Часть условий не удалось проверить."
        )
    return quotes, messages


def refresh():
    """One public request per feed. A failed source cannot supply a zero rate."""
    groups = defaultdict(list)
    for row in catalog():
        if row.get("liveSource") in _PARSE:
            groups[row["liveSource"]].append(row)
    quotes, messages = {}, []
    with ThreadPoolExecutor(max_workers=9, thread_name_prefix="cex") as pool:
        tasks = {source: pool.submit(_load, source, rows) for source, rows in groups.items()}
        for source, job in tasks.items():
            try:
                updates, warnings = job.result()
                quotes.update(updates)
                messages.extend(warnings)
            except Exception:
                messages.append(f"{source} · обновление недоступно.")
    return quotes, messages
