"""Read-only public CEX feeds. Rates in percent, limits in tokens.

Public APIs: Bybit Earn, Gate Fixed Term and OKX lending. Other feeds parse
English product-specific sections and fail closed on mixed terms. No account
keys, identifiers, balances or user-supplied URLs. See docs/exchange-audit.md.
"""

import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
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
_PAGES = {
    "WhiteBIT": "https://whitebit.com/earn/crypto-lending/list/flex",
    "OKX Promo": "https://www.okx.com/earn/simple-earn",
    "Kraken": "https://support.kraken.com/articles/stablecoin-rewards",
    "Gate": "https://www.gate.com/earn/simple-earn",
    "Bitget": "https://www.bitget.com/finance/savings",
    "Binance": "https://www.binance.com/en/earn/simple-earn",
    "Binance USDT": "https://www.binance.com/en/earn/usdt",
}
# Public storefronts independently checked by the full scan. The detail
# pages have their own pinned URLs and an asset-specific parser.
_DETAILS = {
    "Bybit Easy Earn": ("Bybit", "https://www.bybit.com/en/earn/easy-earn/"),
    "Binance USDC": ("Binance", "https://www.binance.com/en/earn/usdc"),
}
_LIMIT = 4 * 1024 * 1024
_MAX_AGE = 15 * 60  # transport cache or API response age, not article publication
_SKEW = 5 * 60
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,5}|[0-9]{1,15})(?:\.[0-9]{1,12})?"
_RATE = r"([0-9]{1,4}(?:\.[0-9]{1,12})?)\s*%"
_RANGE = _RATE + r"(?:\s*~\s*" + _RATE + r")?"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _StaleResponse(ValueError):
    pass


class _UnexpectedStatus(ValueError):
    pass


class _Text(HTMLParser):
    """Strip scripts, markup and explicitly hidden content. No JS or external CSS."""

    skipped = frozenset({"script", "style", "template", "svg", "noscript"})
    void = frozenset(
        {
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        }
    )

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in self.void:
            return
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.append(tag)
            return
        attrs = dict(attrs)
        if (
            tag in self.skipped
            or "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
            or re.search(
                r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b",
                attrs.get("style") or "",
                flags=re.IGNORECASE,
            )
        ):
            self.hidden.append(tag)
        elif "disabled" in attrs or attrs.get("aria-disabled") == "true":
            # A greyed-out Subscribe button must not count as an open product.
            self.parts.append("[disabled]")

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def text(self):
        self.close()
        return " ".join(" ".join(self.parts).replace("\u200e", "").split())


def _check_time(stamp, now):
    if not now - _MAX_AGE <= stamp <= now + _SKEW:
        raise _StaleResponse()


def _check_headers(headers, now):
    """Reject old or explicitly stale cached responses before parsing a rate."""
    try:
        age = headers.get("Age", "0")
        if not re.fullmatch(r"[0-9]{1,10}", age) or int(age) > _MAX_AGE:
            raise _StaleResponse()
        if headers.get("Date"):
            stamp = parsedate_to_datetime(headers["Date"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            _check_time(stamp.timestamp(), now)
        if re.search(r"(?:^|,\s*)11[012]\s", headers.get("Warning", "")):
            raise _StaleResponse()
    except _StaleResponse:
        raise
    except (OSError, ValueError, OverflowError, TypeError) as exc:
        raise _StaleResponse() from exc


def _read_body(response, deadline):
    if response.status != 200:
        raise _UnexpectedStatus(response.status)
    headers = getattr(response, "headers", {})
    _check_headers(headers, time.time())
    length = int(headers["Content-Length"]) if "Content-Length" in headers else None
    if length is not None and not 0 < length <= _LIMIT:
        raise ValueError("Invalid response size")
    result = bytearray()
    while len(result) <= _LIMIT:
        if time.monotonic() >= deadline:
            raise TimeoutError()
        chunk = response.read1(min(65536, _LIMIT + 1 - len(result)))
        if not chunk:
            break
        result.extend(chunk)
    if not result or len(result) > _LIMIT or length not in (None, len(result)):
        raise ValueError("Empty, truncated or oversized response")
    return result


def _object(pairs):
    """Duplicate JSON keys make product identity, prices or caps ambiguous."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Ambiguous API response")
    return result


def _download(source, rows):
    if source in _DETAILS:
        primary, url = _DETAILS[source]
        if not rows or any(r.get("liveSource") != primary for r in rows):
            raise ValueError("Unexpected product")
    else:
        url = _API.get(source) or _PAGES[source]
    if source not in _API and any(r["url"] != url for r in rows):
        raise ValueError("Unexpected product page")
    req = Request(
        url,
        headers={
            "User-Agent": "Erebor Stablecoin public earn monitor",
            "Accept": "application/json,text/html",
            "Accept-Language": "en-US,en;q=0.8",
            "Accept-Encoding": "identity",
        },
    )
    deadline = time.monotonic() + 12
    with build_opener(_NoRedirect()).open(req, timeout=8) as resp:
        raw = _read_body(resp, deadline)
    if source in _API:
        data = json.loads(raw, object_pairs_hook=_object)
        if not isinstance(data, dict):
            raise ValueError("Unexpected public response")
        if source in ("Bybit", "Gate Fixed"):
            key, scale = ("time", 1000) if source == "Bybit" else ("timestamp", 1)
            stamp = data.get(key)
            if type(stamp) is not int or not 0 < stamp < 10**14:
                raise _StaleResponse()
            _check_time(stamp / scale, time.time())
        return data
    parser = _Text()
    parser.feed(raw.decode("utf-8"))
    text = parser.text()
    if not text or "unavailable in your current country/region" in text.lower():
        raise ValueError("Public product unavailable")
    return text


def _number(value):
    s = format(value, "f") if isinstance(value, Decimal) else str(value)
    if not re.fullmatch(_NUMBER, s):
        raise ValueError("Unexpected amount")
    return Decimal(s.replace(",", ""))


def _fmt(value):
    return f"{value:,f}".replace(",", " ").replace(".", ",")


def _limits(start, stop, asset, *, formatted=False):
    """Published min/max apply to the named asset, not a dollar valuation."""
    if not formatted and not all(isinstance(s, str) and "," not in s for s in (start, stop)):
        raise ValueError("API amount must be a plain decimal string")
    low, high = _number(start), _number(stop)
    if high <= 0 or low > high:
        raise ValueError("Invalid product limit")
    return f"{_fmt(low)} – {_fmt(high)} {asset}", {
        "minAmount": float(low),
        "maxAmount": float(high),
    }


def coverage(row, q):
    """What was actually observed? Neither a tier ceiling nor a loan is a base rate."""
    if q.get("indicative"):
        return "reference"
    if row["term"]:
        return "fixed"
    if q.get("promoDays"):
        return "promo_total"
    if row.get("liveSource") == "Bybit" and q.get("base") is not None:
        return "base_only"
    if q.get("conditional"):
        return "conditional"
    return "published"


def _quote(row, value, limit=None, unit="APR", **extras):
    pct = float(_number(value))
    if not 0 <= pct <= 1000:
        raise ValueError("Invalid rate")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    quote = {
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
    quote["coverage"] = coverage(row, quote)
    return quote


def _unique(items):
    items = iter(items)
    first = next(items, None)
    if first is None or next(items, None) is not None:
        raise ValueError("Absent or ambiguous product")
    return first


def _single(pattern, text):
    matches = re.finditer(pattern, text)
    match = next(matches, None)
    if match and next(matches, None) is None:
        return match


def _offer(pattern, table, *previous_actions):
    """Ignore an otherwise plausible number following a prefix like VIP 3."""
    match = _single(pattern, table)
    if match and (match.start() == 0 or table.endswith(previous_actions, 0, match.start())):
        return match


def _section(text, heading, end):
    if text.count(heading) != 1:
        return ""
    return text.partition(heading)[2].partition(end)[0]


def _asset(symbol):
    # A word boundary alone also matches the second half of BTC-USDT.
    return rf"(?<!\S)(?<!VIP )(?<!New users only ){re.escape(symbol)}"


def _fraction(value):
    """API decimal strings are fractions. No commas or percentage suffixes."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,12})?", value):
        raise ValueError("Unexpected APR fraction")
    return Decimal(value) * 100


def _bybit(data, row):
    # https://bybit-exchange.github.io/docs/v5/finance/earn/easy-onchain/product-info
    if type(data["retCode"]) is not int or data["retCode"] != 0:
        return
    asset = row["asset"]
    item = _unique(
        p
        for p in data["result"]["list"]
        if p["category"] == "FlexibleSaving"
        and p["coin"] == asset
        and p["status"] == "Available"
        and p.get("duration", "Flexible") in ("Flexible", "")
        and not isinstance(p.get("term"), bool)
        and p.get("term", 0) in (0, "0")
    )
    match = re.fullmatch(_RATE, item["estimateApr"])
    if not match:
        return
    pct = match[1]
    limit, amounts = _limits(item["minStakeAmount"], item["maxStakeAmount"], asset)
    # bonusEvents[].apr describes *yesterday*, never add it to today's APR.
    return _quote(
        row,
        pct,
        limit + " · без промобонусов",
        base=float(pct),
        previousBonusReported=bool(item.get("bonusEvents")),
        **amounts,
    )


def _bybit_page(text, row):
    """A combined headline may advertise a 2-day promotion. Only read its open flex child."""
    table = _section(text, "Coins Duration APR Action ", "FAQ")
    asset = _asset(row["asset"])
    pattern = rf"{asset} Flexible(?:/Fixed)? {_RANGE} {asset} Flexible {_RATE} Invest Now\b"
    match = _offer(pattern, table, "Invest Now ", "Sold Out ")
    if (
        match
        and _number(match[1]) <= _number(match[3]) <= _number(match[2] or match[1])
        and _single(rf"{asset} Flexible {_RATE} Invest Now\b", table)
    ):
        return _quote(row, match[3], source="Bybit · витрина", conditional=True)


def _gate_fixed(data, row):
    # One regular, publicly visible product by ID, currency and exact term.
    if type(data["code"]) is not int or data["code"] != 0:
        return
    item = _unique(p for p in data["data"]["list"] if p["id"] == row["productId"])
    flags = (
        "id",
        "lock_up_period",
        "type",
        "status",
        "sale_status",
        "show_status",
        "min_vip",
        "max_vip",
        "user_white_list_turn_on",
        "sale_start_at",
        "sale_end_at",
    )
    if not all(type(item[k]) is int and item[k] >= 0 for k in flags if k in item):
        return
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
        or item.get("check_user_crowd_url")
        or item.get("show_status", 1) != 1
        or item.get("sale_start_at", 0) > time.time()
        or (item.get("sale_end_at") and item["sale_end_at"] <= time.time())
    ):
        return
    limit, amounts = _limits(item["min_lend_amount"], item["user_max_lend_amount"], row["asset"])
    # year_rate excludes personal coupons. Do not silently add campaign fields.
    rate = _fraction(item["year_rate"])
    return _quote(row, rate, limit + f" · {row['term']} дн.", base=float(rate), **amounts)


def _okx(data, row):
    # preRate is the last annual borrower rate. Never label as investor earnings.
    if data["code"] == "0":
        item = _unique(p for p in data["data"] if p["ccy"] == row["asset"])
        return _quote(row, _fraction(item["preRate"]), indicative=True)


def _okx_promo(text, row):
    asset = row["asset"]
    eligible = _single(
        rf"{_asset(asset)}\s+{_RATE}(?:\s+Flexible/Fixed\s+{_RATE})?"
        rf"\s+Bonus\s+{_RATE}\s+bonus for ([0-9]{{1,3}}) days\s*\|\s*"
        rf"New users only Flexible Subscribe\b",
        text.partition("Crypto Individual limit Bonus APR ")[0],
    )
    table = _section(text, "Crypto Individual limit Bonus APR ", "Why is my redemption")
    cap = _single(rf"{_asset(asset)}\s+({_NUMBER})\s+{_RATE}", table)
    if (
        eligible
        and cap
        and _number(eligible[2] or eligible[1]) == _number(eligible[3]) == _number(cap[2])
        and _number(cap[1]) > 0
        and int(eligible[4]) > 0
    ):
        # The subsidised total already includes market earnings. A post-cap
        # rate cannot be inferred from the gross borrower reference above.
        return _quote(
            row,
            cap[2],
            f"Новым · до {_fmt(_number(cap[1]))} {asset} · {eligible[4]} дн.",
            conditional=True,
            maxAmount=float(_number(cap[1])),
            promoDays=int(eligible[4]),
        )


def _whitebit(text, row):
    table = _section(text, "Assets Rate Deposit range ", "Security of assets")
    asset = row["asset"]
    match = _offer(
        rf"{_asset(asset)}\s+{_RATE}\s+({_NUMBER})\s*[-–]\s*({_NUMBER})"
        rf"\s+{asset}\s+Choose plan\b",
        table,
        "Choose plan ",
    )
    if match:
        limit, amounts = _limits(match[2], match[3], asset, formatted=True)
        return _quote(row, match[1], limit, base=float(match[1]), **amounts)


def _kraken(text, row):
    asset = row["asset"]
    heading = f"How much can I earn on {asset}?"
    section = _section(text, heading, "Availability").partition("What is ")[0]
    section = section.partition("How much can I earn on ")[0]
    no_plus = _single(r"(?<!\S)Non-subscribers\s*:\s*Earn up to\s+" + _RATE + r"\s*APY\b", section)
    cap = _single(rf"(?<!\S)({_NUMBER})\s+{asset} holdings cap", section)
    amounts = {}
    if cap:
        if _number(cap[1]) <= 0 or f"rewards on any amount of {asset}" in section:
            return
        amounts["maxAmount"] = float(_number(cap[1]))
        limit = f"До {_fmt(_number(cap[1]))} {asset}"
    elif "holdings cap" in section:
        return
    elif re.search(rf"rewards on any amount of {asset}\b", section):
        limit = "Без лимита суммы"
    else:
        limit = row["limit"]
    if no_plus:
        return _quote(
            row,
            no_plus[1],
            limit + " · без Kraken+",
            unit="APY",
            reward=asset,
            conditional=True,
            **amounts,
        )


def _gate(text, row):
    # The combined flexible/fixed table is not specific enough. Only take a
    # recommended card explicitly marked as flexible and open for enrollment.
    cards = _section(text, "Recommended ", "Market All Products")
    asset = _asset(row["asset"].upper())
    match = _offer(
        rf"{asset} Flexible {_RATE} Est\. APR Subscribe\b", cards, "Subscribe ", "Sold out "
    )
    if match:
        return _quote(row, match[1])


def _binance_coin(text, row):
    # Asset-specific view. The headline may also contain locked products,
    # RWUSD, dual investment and arbitrage. Require this exact child offer.
    asset = row["asset"]
    section = _section(text, f"Popular {asset} Products ", "Calculate your crypto earnings")
    headline = re.match(
        rf"(?:Yield Arena )?Coins Est\. APR Duration {asset} {_RANGE} Flexible(?:/Locked)? ",
        section,
    )
    if not headline:
        return
    match = _single(rf"(?<!\S)Simple Earn {_RATE} (?:Max )?Flexible Subscribe\b", section)
    if (
        match
        and match.start() == headline.end()
        and _number(headline[1]) <= _number(match[1]) <= _number(headline[2] or headline[1])
    ):
        provider = "Binance USDC" if row["asset"] == "USDC" else row["liveSource"]
        return _quote(row, match[1], conditional=True, source=provider)


def _flexible(text, row):
    asset = _asset(row["asset"])
    bitget = row["liveSource"] == "Bitget"
    if bitget:
        table = _section(text, "Coin APR Period Action ", "FAQ")
        pattern = rf"{asset}\s+{_RANGE}\s+(?:Flexible\s+){{1,25}}Subscribe now\b"
        match = _offer(pattern, table, "Subscribe now ", "Sold out ")
    else:
        table = _section(text, "Coin APR Duration(Days) ", "Learn More")
        pattern = (
            rf"{asset}\s+{_RANGE}\s+Flexible(?= |$)(?!\s*(?:[/|+\d]|Locked|Fixed|VIP|Sold out))"
        )
        match = _offer(pattern, table, "Flexible ", "Locked ")
    if match:
        low, high = match.groups()
        if not high:
            return _quote(row, low, conditional=True)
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
    "Binance USDT": _binance_coin,
}
_DETAIL_PARSE = {"Bybit Easy Earn": _bybit_page, "Binance USDC": _binance_coin}


def _discover(source, feed, rows):
    """Bounded discovery on the same public feed. Never create or subscribe to a card.

    Require a parseable product, not a ticker in a menu. Exclude aggregate loan
    references, fixed products requiring curated IDs and coin-specific pages.
    """
    if source in ("OKX", "Gate Fixed", "Binance USDT", "Binance USDC"):
        return []
    if source == "Bybit":
        symbols = (p.get("coin") for p in feed["result"]["list"] if isinstance(p, dict))
    elif source == "Kraken":
        symbols = re.findall(r"How much can I earn on ([a-zA-Z0-9]{1,14})\?", feed)
    else:
        symbols = re.findall(r"(?<!\S)([A-Za-z0-9]{1,14})(?= )", feed)
    # Discovery is a shortlist for review. In particular, country eligibility
    # and asset identity have not been established for a newly observed name.
    known = {r["asset"].upper() for r in rows}
    candidates = sorted(
        {
            name
            for name in symbols
            if isinstance(name, str)
            and re.fullmatch(r"[A-Za-z0-9]{1,14}", name)
            and re.search(r"USD|EUR|^(?:DAI|GHO|FRAX)$", name.upper())
            and name.upper() not in known
        }
    )
    found = []
    parse = _DETAIL_PARSE.get(source) or _PARSE[source]
    for name in candidates[:64]:
        try:
            quote = parse(feed, {**rows[0], "asset": name})
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            continue
        if quote:
            found.append(
                {
                    "venue": rows[0]["protocol"],
                    "feed": source,
                    "asset": name,
                    "url": rows[0]["url"],
                    "rate": quote["rate"],
                    "unit": quote["unit"],
                    "coverage": quote["coverage"],
                    "status": "review",
                }
            )
    return found


def _load(source, rows, observation=None):
    try:
        feed = _download(source, rows)
    except (HTTPError, _UnexpectedStatus) as exc:
        if isinstance(exc, HTTPError):
            exc.close()
            status = exc.code
        else:
            status = exc.args[0]
        return {}, [f"{source} · HTTP {status}. Проверьте доступ на сайте биржи."]
    except _StaleResponse:
        return {}, [f"{source} · ответ устарел или время источника неверно."]
    except (OSError, HTTPException, ValueError, RecursionError, AssertionError):
        return {}, [f"{source} · ответ не получен или не распознан."]
    if observation is not None:
        observation["received"] = True
        try:
            observation["candidates"] = _discover(source, feed, rows)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            observation["discoveryError"] = True
    quotes = {}
    parse = _DETAIL_PARSE.get(source) or _PARSE[source]
    for row in rows:
        try:
            value = parse(feed, row)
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


def _reconcile(quotes, detail, api_received):
    """Never derive a bonus by subtracting rates sampled at different times."""
    for key, advertised in detail.items():
        original = quotes.get(key)
        if not original:
            # Never replace a rejected closed, duplicate or malformed API product
            # with a marketing figure. A failed feed may still have an independent
            # public offer, explicitly conditional and ineligible for rate alerts.
            if not api_received:
                quotes[key] = advertised
            continue
        if original["coverage"] == "base_only":
            if advertised["rate"] < original["rate"]:
                original.update(
                    crossCheck="conflict", storefrontRate=advertised["rate"], conditional=True
                )
                continue
            advertised.update(
                apiBase=original["rate"],
                previousBonusReported=original["previousBonusReported"],
                crossCheck="base_and_storefront",
            )
            quotes[key] = advertised
        elif advertised["rate"] == original["rate"]:
            original["crossCheck"] = "matched"
        else:
            # The asset page identifies Simple Earn, unlike the list headline.
            # Show the discrepancy; do not pick the higher number or add them.
            advertised.update(crossCheck="conflict", listingRate=original["rate"])
            quotes[key] = advertised


def refresh(*, scan=False, inventory=None, only=None):
    """One public request per feed. A failed source cannot supply a zero rate.

    scan=True includes independent storefront checks. Pass an empty inventory
    to obtain a separate feed-level audit, without introducing unreviewed rows.
    only accepts known catalogue IDs; no URL or account data comes from the UI.
    """
    groups = defaultdict(list)
    catalogue = catalog()
    for row in catalogue:
        if row.get("liveSource") in _PARSE and (only is None or row["id"] in only):
            groups[row["liveSource"]].append(row)
    if scan:
        for name, (primary, url) in _DETAILS.items():
            if groups.get(primary):
                groups[name] = [dict(row, url=url) for row in groups[primary]]
    observations = {
        name: {
            "venue": rows[0]["protocol"],
            "feed": name,
            "received": False,
            "url": _API.get(name) or rows[0]["url"],
            "expected": len(rows),
        }
        for name, rows in groups.items()
    }
    quotes, messages, details = {}, [], {}
    with ThreadPoolExecutor(max_workers=9, thread_name_prefix="cex") as pool:
        tasks = {
            source: pool.submit(_load, source, rows, observations[source] if scan else None)
            for source, rows in groups.items()
        }
        for source, job in tasks.items():
            try:
                updates, warnings = job.result()
            except Exception:  # noqa: BLE001 - isolate one provider without exposing response data
                updates, warnings = {}, [f"{source} · обновление недоступно."]
            observations[source].update(matched=len(updates), warnings=warnings)
            if source in _DETAILS:
                details[source] = updates
            else:
                quotes.update(updates)
                messages.extend(warnings)
    for source, updates in details.items():
        primary = _DETAILS[source][0]
        _reconcile(quotes, updates, observations[primary]["received"])
    if inventory is not None:
        listed = {(row["protocol"], row["asset"].upper()) for row in catalogue}
        inventory["candidates"] = [
            item
            for entry in observations.values()
            for item in entry.pop("candidates", [])
            if (item["venue"], item["asset"].upper()) not in listed
        ]
        inventory["feeds"] = list(observations.values())
    return quotes, messages
