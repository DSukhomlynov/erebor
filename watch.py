"""Local decision rules. No network I/O, amounts, URLs or user notes in events."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def kyiv_zone():
    try:
        return ZoneInfo("Europe/Kyiv")
    except ZoneInfoNotFoundError:
        with Path(__file__).with_name("resources").joinpath("Kyiv.tzif").open("rb") as f:
            return ZoneInfo.from_file(f, key="Europe/Kyiv")


KYIV = kyiv_zone()


def defaults():
    return {
        "scope": "stars",
        "minScore": 7.0,
        "apr": 5.0,
        "apyEnabled": False,
        "apy": 5.0,
        "move": 1.0,
        "liquidity": 25.0,
        "expiry": 72,
        "deviation": 1.0,
        "crossings": True,
        "movement": True,
        "new": True,
        "withdrawal": True,
        "depth": True,
        "bonuses": True,
        "peg": True,
        "daily": False,
        "digestHour": 9,
        "quiet": True,
        "quietStart": 23,
        "quietEnd": 8,
        "language": "ru",
    }


def validate(settings):
    if not isinstance(settings, dict) or set(settings) != set(defaults()):
        raise ValueError("alert settings")
    for k, v in defaults().items():
        if type(v) is bool and type(settings[k]) is not bool:
            raise ValueError("alert flag")
    if settings["scope"] not in ("all", "stars", "selected") or settings["language"] not in (
        "ru",
        "en",
    ):
        raise ValueError("alert scope")
    for name in ("quietStart", "quietEnd", "digestHour"):
        if type(settings[name]) is not int or not 0 <= settings[name] <= 23:
            raise ValueError("alert hour")
    if settings["quiet"] and settings["quietStart"] == settings["quietEnd"]:
        raise ValueError("empty quiet period")
    for k, low, high in (
        ("minScore", 1, 10),
        ("apr", 0, 10000),
        ("apy", 0, 10000),
        ("move", 0.01, 10000),
        ("expiry", 1, 720),
        ("liquidity", 0.01, 100),
        ("deviation", 0.01, 100),
    ):
        x = settings[k]
        if type(x) not in (int, float) or not low <= x <= high:
            raise ValueError("alert threshold")
    if type(settings["expiry"]) is not int:
        raise ValueError("expiry")


def quiet(settings, now):
    if not settings["quiet"]:
        return False
    hour = datetime.fromtimestamp(now, KYIV).hour
    start, end = settings["quietStart"], settings["quietEnd"]
    return start <= hour < end if start < end else hour >= start or hour < end


def digest_date(settings, now):
    local = datetime.fromtimestamp(now, KYIV)
    if settings["daily"] and local.hour >= settings["digestHour"] and not quiet(settings, now):
        return local.date().isoformat()
    return None


def selected(m, state):
    if m.get("manual") or m["id"] in state["hidden"]:
        return False
    explicit = state["notes"].get(m["id"], {}).get("watch")
    if explicit is not None:
        return explicit
    scope = state["alerts"]["scope"]
    return scope == "all" or (scope == "stars" and m["id"] in state["stars"])


def current(m):
    q = m.get("quote")
    return bool(q and not (q.get("stale") or q.get("snapshot")))


def parse_end(s):
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.timestamp() if dt.tzinfo else 0
    except (TypeError, ValueError, OverflowError, OSError, AttributeError):
        return 0


def effective_rate(m, settings):
    """Current rate in the publisher's unit. APY comparisons require opt-in."""
    q = m.get("quote")
    if (
        not current(m)
        or m.get("manual")
        or m.get("term")
        or m.get("indicative")
        or q.get("indicative")
        or q.get("days")
        or q.get("unit") not in ("APR", "APY")
        or (q["unit"] == "APY" and not settings["apyEnabled"])
    ):
        return None
    if q.get("conditional") and not q.get("confirmed") and not q.get("expired"):
        return q.get("base") if m["kind"] == "defi" and q.get("possible") is not None else None
    if q.get("bonus") and not parse_end(q.get("bonusEnd")):
        # Unknown duration is shown in the card, never promoted as certain.
        return q.get("base")
    return q["rate"]


def effective_apr(m):
    """A strictly APR-only screen for consumers that cannot compare APYs."""
    return effective_rate(m, {"apyEnabled": False})


def observable(m, settings, prices):
    """A lead requires a fresh independent price and no active warning."""
    price = prices.get(m["asset"])
    return (
        effective_rate(m, settings) is not None
        and not m.get("blocked")
        and (m.get("score") or 0) >= settings["minScore"]
        and (m["kind"] != "defi" or (m["quote"].get("available") or 0) > 0)
        and bool(
            price and not price.get("stale") and abs(price["deviation"]) < settings["deviation"]
        )
    )


def evaluate(markets, state, prices, previous, now):
    """Compare successive valid observations. An outage is never a zero.

    The first successful observation is a baseline, except for active risks
    and upcoming bonus expiries. Changing scope or a threshold does not
    send a burst of synthetic crossings.
    """
    cfg = state["alerts"]
    watched = [m for m in markets if selected(m, state)]
    events = []
    # Rate and risk baselines are independent. Enabling APY alerts must not
    # cause an unrelated peg or withdrawal warning to be sent twice.
    rules = {
        unit: [cfg[unit.lower()], cfg["minScore"], cfg["deviation"], cfg["move"]]
        for unit in ("APR", "APY")
        if unit == "APR" or cfg["apyEnabled"]
    }
    prev_markets = previous.get("markets", {})
    obs = {
        "rules": rules,
        "deviation": cfg["deviation"],
        "markets": {},
        "pegs": {},
        "known": [m["id"] for m in markets if not m.get("manual")],
    }
    for symbol in sorted({m["asset"] for m in watched}):
        price = prices.get(symbol)
        old = (
            previous.get("pegs", {}).get(symbol)
            if previous.get("deviation") == cfg["deviation"]
            else None
        )
        if not price or price.get("stale"):
            if old is not None:
                obs["pegs"][symbol] = old
            continue
        delta = price["deviation"]
        sign = 0 if abs(delta) < cfg["deviation"] else (1 if delta > 0 else -1)
        obs["pegs"][symbol] = sign
        if cfg["peg"] and sign != old and (sign or old):
            events.append(
                dict(
                    code="depeg" if sign else "peg_ok",
                    asset=symbol,
                    pct=delta,
                    value=price["price"],
                    currency=price["currency"],
                )
            )
    for m in watched:
        ident = m["id"]
        q = m.get("quote") or {}
        old = prev_markets.get(ident, {})
        snapshot = dict(old)
        obs["markets"][ident] = snapshot

        def signal(code, **details):
            events.append(dict(code=code, market=ident, **details))

        if not current(m):
            # Preserve active risk flags through failures. Don't compare rate
            # moves across an unknown period or classify recovery as a new pool.
            snapshot["gap"] = True
            continue
        live = observable(m, cfg, prices)
        unit = q.get("unit")
        rate = effective_rate(m, cfg)
        threshold = cfg["apy"] if unit == "APY" else cfg["apr"]
        amount = q.get("available")
        blocked = m["blocked"]
        reason = (
            (
                "withdraw"
                if q.get("withdrawPaused")
                else "zero"
                if amount == 0
                else "paused"
                if m.get("status") == "paused"
                else "check"
            )
            if blocked
            else ""
        )
        if cfg["withdrawal"] and reason and reason != old.get("block"):
            signal("blocked", reason=reason)
        snapshot["block"] = reason
        gap = old.get("gap") or not 0 <= now - old.get("time", 0) <= 2 * 3600
        if cfg["depth"] and not gap and amount is not None and (old.get("amount") or 0) > 0:
            drop = round(100 * (1 - amount / old["amount"]), 6)
            if drop >= cfg["liquidity"] and not blocked:
                signal("depth", pct=drop, baseline=old["amount"])
        end = parse_end(q.get("bonusEnd"))
        campaign = q.get("campaign", "")
        if (
            cfg["bonuses"]
            and q.get("bonus")
            and 0 < end - now <= cfg["expiry"] * 3600
            and end != old.get("warnedEnd")
        ):
            signal("expiry", end=int(end))
            snapshot["warnedEnd"] = end
        previous_end = old.get("end") or 0
        if cfg["bonuses"] and previous_end and old.get("time", 0) < previous_end <= now:
            signal("expired", end=int(previous_end))
        # Crossings take priority over a simultaneous change or new lead.
        before = old.get("rate")
        same_rules = unit in rules and rules[unit] == previous.get("rules", {}).get(unit)
        comparable = (
            same_rules
            and not gap
            and rate is not None
            and before is not None
            and unit == old.get("unit")
            and old.get("source") == q.get("source")
            and old.get("confirmed") == q.get("confirmed")
        )
        if live and comparable and before < threshold <= rate and cfg["crossings"]:
            signal("above", value=rate, previous=before, unit=unit)
        elif comparable and rate < threshold <= before and cfg["crossings"]:
            signal("below", value=rate, previous=before, unit=unit)
        elif comparable and cfg["movement"] and round(abs(rate - before), 6) >= cfg["move"]:
            if rate < before or live:
                signal("rise" if rate > before else "fall", value=rate, previous=before, unit=unit)
        elif (
            cfg["new"]
            and live
            and same_rules
            and rate >= threshold
            and (
                ("known" in previous and ident not in previous["known"])
                or (
                    comparable
                    and old.get("live") is False
                    and old.get("priced")
                    and not old.get("block")
                    and before >= threshold
                )
            )
        ):
            signal("new", value=rate, unit=unit)
        snapshot.update(
            gap=False,
            time=now,
            end=end,
            campaign=campaign,
            rate=rate,
            unit=unit,
            confirmed=q.get("confirmed"),
            source=q.get("source"),
            amount=amount,
            live=live,
            priced=bool(prices.get(m["asset"]) and not prices[m["asset"]].get("stale")),
        )
    return obs, events


def summary(markets, state, prices):
    cfg = state["alerts"]
    watched = [m for m in markets if selected(m, state)]
    valid = [m for m in watched if observable(m, cfg, prices)]
    leads = []
    for unit in ("APR", "APY"):
        group = [m for m in valid if m["quote"]["unit"] == unit]
        group.sort(key=lambda m: (-m["score"], -effective_rate(m, cfg)))
        for market in group[:3]:
            leads.append(
                {"market": market["id"], "value": effective_rate(market, cfg), "unit": unit}
            )
    return {
        "code": "digest",
        "watched": len(watched),
        "fresh": sum(map(current, watched)),
        "blocked": sum(bool(m["blocked"]) for m in watched),
        "leads": leads,
    }
