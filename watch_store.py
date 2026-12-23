"""SQLite operations for watch rules, rating changes and the local notification log.

All writes to these tables are in the same transactions as the corresponding
quote update or preference change. Delivery itself happens outside SQLite.
"""

from __future__ import annotations

import json
import time
from datetime import datetime

import pegs
import telegram_delivery as tg
import watch

SCHEMA = """
    CREATE TABLE IF NOT EXISTS destination(id INTEGER PRIMARY KEY, fingerprint TEXT);
    CREATE TABLE IF NOT EXISTS spot(asset TEXT PRIMARY KEY, price TEXT, ok INTEGER);
    CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY, payload TEXT);
    CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, t INTEGER, payload TEXT, status TEXT);
    CREATE INDEX IF NOT EXISTS events_status ON events(status,id);
    CREATE TABLE IF NOT EXISTS delivery(
        id INTEGER PRIMARY KEY, enabled INTEGER, digest TEXT, last_try INTEGER);
    INSERT OR IGNORE INTO delivery VALUES(1,0,'',0);
    CREATE TABLE IF NOT EXISTS last_rating(
        market TEXT PRIMARY KEY, score REAL, personal REAL, adjusted INTEGER);
    CREATE TABLE IF NOT EXISTS ratings(
        market TEXT, t INTEGER, old REAL, new REAL, cause TEXT, source TEXT,
        PRIMARY KEY(market, t, cause, old, new));
    CREATE INDEX IF NOT EXISTS rating_recent ON ratings(t DESC);
"""
CAUSES = {
    "personal",
    "reset",
    "pause",
    "liquidity",
    "status",
    "recovered",
    "stale",
    "restore",
    "change",
}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def record_prices(db, prices):
    db.execute("UPDATE spot SET ok=0")
    if not prices:
        return
    db.executemany(
        "INSERT OR REPLACE INTO spot VALUES(?,?,1)",
        [(symbol, encode(price)) for symbol, price in prices.items() if symbol in pegs.IDS],
    )


def prices_at(db, now):
    result = {}
    for symbol, raw, success in db.execute("SELECT asset,price,ok FROM spot"):
        price = json.loads(raw)
        price["stale"] = not success or not -120 <= now - price["timestamp"] <= pegs.MAX_DISPLAY_AGE
        result[symbol] = price
    return result


def enabled(db):
    return bool(db.execute("SELECT enabled FROM delivery WHERE id=1").fetchone()[0])


def cancel_pending(db):
    db.execute("UPDATE events SET status='cancelled' WHERE status='queued'")


def reconcile(db, catalog, before, state):
    """A note edit or an unrelated favorite must not discard a risk warning."""
    active = {m["id"]: m for m in catalog if watch.selected(m, state)}
    assets = {m["asset"] for m in active.values()}
    required = {
        "depeg": "peg",
        "peg_ok": "peg",
        "blocked": "withdrawal",
        "above": "crossings",
        "below": "crossings",
        "rise": "movement",
        "fall": "movement",
        "new": "new",
        "expiry": "bonuses",
        "expired": "bonuses",
        "depth": "depth",
        "digest": "daily",
    }
    cfg = state["alerts"]
    changed_scope = {m["id"] for m in catalog if watch.selected(m, before)} != set(active)
    for key, raw in db.execute("SELECT id,payload FROM events WHERE status='queued'").fetchall():
        event = json.loads(raw)
        code = event["code"]
        if (
            not cfg[required[code]]
            or (event.get("unit") == "APY" and not cfg["apyEnabled"])
            or ("market" in event and event["market"] not in active)
            or ("asset" in event and event["asset"] not in assets)
            or (code == "digest" and changed_scope)
        ):
            db.execute("UPDATE events SET status='cancelled' WHERE id=?", (key,))


def set_enabled(db, on, target=None):
    # Imported or edited preferences cannot enable external delivery.
    db.execute("DELETE FROM destination")
    if on and target:
        db.execute("INSERT INTO destination VALUES(1,?)", (target,))
    db.execute("UPDATE delivery SET enabled=? WHERE id=1", (int(on),))
    cancel_pending(db)


def ensure_destination(db, target):
    if not enabled(db):
        return True
    existing = db.execute("SELECT fingerprint FROM destination WHERE id=1").fetchone()
    if not target or not existing or existing[0] != target:
        set_enabled(db, False)
        return False
    return True


def append_event(db, now, event, status):
    db.execute("INSERT INTO events(t,payload,status) VALUES(?,?,?)", (now, encode(event), status))


def observe(db, markets, state, prices, now):
    current = db.execute("SELECT payload FROM observations WHERE id=1").fetchone()
    previous = json.loads(current[0]) if current else {}
    obs, events = watch.evaluate(markets, state, prices, previous, now)
    db.execute("INSERT OR REPLACE INTO observations VALUES(1,?)", (encode(obs),))
    queued = enabled(db)
    if queued and events:
        # Keep the whole local history but send at most one current alert
        # for a repeated condition during a long quiet interval.
        signatures = {(event["code"], event.get("market"), event.get("asset")) for event in events}
        for key, raw in db.execute(
            "SELECT id,payload FROM events WHERE status='queued'"
        ).fetchall():
            old = json.loads(raw)
            if (old["code"], old.get("market"), old.get("asset")) in signatures:
                db.execute("UPDATE events SET status='expired' WHERE id=?", (key,))
    index = {m["id"]: m for m in markets}
    for event in events:
        q = index.get(event.get("market"), {}).get("quote") or {}
        if event["code"] in {"rise", "fall", "above", "below", "new"}:
            event.update(source=q.get("source"), campaign=q.get("campaign"))
        if (
            event.get("value") == q.get("rate")
            and q.get("bonus")
            and q.get("base") is not None
            and event["code"] in {"rise", "fall", "above", "below", "new"}
            and abs(q["base"] + q["bonus"] - q["rate"]) < 0.025
        ):
            event.update(base=q["base"], bonus=q["bonus"])
        append_event(db, now, event, "queued" if queued else "local")
    db.execute("DELETE FROM events WHERE t<?", (now - 90 * 86400,))
    db.execute(
        "DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY id DESC LIMIT -1 OFFSET 5000)"
    )


def status(db):
    recent = [
        {"id": i, "timestamp": t, "event": json.loads(raw), "status": flag}
        for i, t, raw, flag in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 60")
    ]
    return {"enabled": enabled(db), "events": recent}


def digest(db, markets, state, prices, now):
    date = watch.digest_date(state["alerts"], now)
    if not date:
        return
    previous = db.execute("SELECT digest FROM delivery WHERE id=1").fetchone()[0]
    if previous >= date:
        return
    summary = watch.summary(markets, state, prices)
    if not summary["watched"]:
        return
    db.execute("UPDATE delivery SET digest=? WHERE id=1", (date,))
    append_event(db, now, summary, "queued" if enabled(db) else "local")


def still_relevant(event, active, state, prices, now):
    """Drop stale leads rather than publishing a historical rate after quiet hours."""
    code = event["code"]
    if code == "digest":
        return False  # regenerated in claim()
    cfg = state["alerts"]
    if code in {"depeg", "peg_ok"}:
        price = prices.get(event["asset"])
        if not price or price.get("stale"):
            return False
        return (abs(price["deviation"]) >= cfg["deviation"]) == (code == "depeg") and (
            code != "depeg" or price["deviation"] * event["pct"] > 0
        )
    m = active.get(event.get("market"))
    if not m:
        return False
    q = m.get("quote") or {}
    if code == "blocked":
        return m.get("blocked") and (
            event["reason"] == "check"
            or (event["reason"] == "withdraw" and q.get("withdrawPaused"))
            or (event["reason"] == "zero" and q.get("available") == 0)
            or (event["reason"] == "paused" and m.get("status") == "paused")
        )
    if code == "expired":
        return True
    if not watch.current(m):
        return False
    if code == "expiry":
        return (
            q.get("bonus")
            and event["end"] > now
            and watch.parse_end(q.get("bonusEnd")) == event["end"]
        )
    if code == "depth":
        amount = q.get("available")
        baseline = event.get("baseline")
        if not baseline or amount is None:
            return False
        drop = round((1 - amount / baseline) * 100, 6)
        return drop >= cfg["liquidity"] and not m.get("blocked")
    rate = watch.effective_rate(m, cfg)
    unit = event.get("unit", "APR")
    threshold = cfg["apy"] if unit == "APY" else cfg["apr"]
    # A delayed message must never advertise a superseded rate or a bonus
    # that ended during quiet hours. The original remains in the local log.
    if (
        rate is None
        or unit != q.get("unit")
        or rate != event["value"]
        or q.get("source") != event.get("source")
        or q.get("campaign") != event.get("campaign")
    ):
        return False
    if code in {"new", "above", "rise"}:
        if not watch.observable(m, cfg, prices):
            return False
        return (
            rate >= threshold
            if code != "rise"
            else round(rate - event["previous"], 6) >= cfg["move"]
        )
    if code == "below":
        return rate < threshold
    return round(event["previous"] - rate, 6) >= cfg["move"]


def claim(db, markets, state, prices, now):
    """Claim a batch once. A crash after submission is an unknown delivery."""
    if not enabled(db) or watch.quiet(state["alerts"], now):
        return [], ""
    last = db.execute("SELECT last_try FROM delivery WHERE id=1").fetchone()[0]
    if 0 <= now - last < 5:
        return [], ""
    active = {m["id"]: m for m in markets if watch.selected(m, state)}
    batch = []
    for key, t, payload in db.execute(
        "SELECT id,t,payload FROM events WHERE status='queued' ORDER BY id LIMIT 100"
    ).fetchall():
        event = json.loads(payload)
        if event["code"] in {"depeg", "peg_ok"} and now - t <= 86400:
            price = prices.get(event["asset"])
            if not price or price.get("stale"):
                # A price outage at the end of quiet hours isn't a recovery.
                continue
        if (
            event["code"] == "digest"
            and active
            and datetime.fromtimestamp(t, watch.KYIV).date()
            == datetime.fromtimestamp(now, watch.KYIV).date()
        ):
            event = watch.summary(markets, state, prices)
        elif now - t > 86400 or not still_relevant(event, active, state, prices, now):
            db.execute("UPDATE events SET status='expired' WHERE id=?", (key,))
            continue
        if event["code"] in {"depeg", "peg_ok"}:
            price = prices[event["asset"]]
            event.update(value=price["price"], pct=price["deviation"])
            t = price["timestamp"]
        elif event["code"] == "depth":
            q = active[event["market"]]["quote"]
            event["pct"] = round((1 - q["available"] / event["baseline"]) * 100, 6)
            t = int(watch.parse_end(q.get("at")) or t)
        batch.append((key, t, event))
    if not batch:
        return [], ""
    ids, content = tg.pack(batch, active, state["alerts"]["language"])
    db.executemany("UPDATE events SET status='unconfirmed' WHERE id=?", [(i,) for i in ids])
    db.execute("UPDATE delivery SET last_try=? WHERE id=1", (now,))
    return ids, content


def complete(db, ids, ok):
    db.executemany(
        "UPDATE events SET status=? WHERE id=? AND status='unconfirmed'",
        [("sent" if ok else "error", i) for i in ids],
    )


def track_ratings(db, before, after, cause=None):
    """Store deltas, never infer a new personal judgement from a repeated check."""
    previous = {m["id"]: m for m in before}
    # Re-evaluating the prior quote at today's wall time would erase its
    # low-liquidity penalty after sleep. Compare against the last actual sample.
    for key, value, personal, adjusted in db.execute("SELECT * FROM last_rating"):
        previous[key] = dict(score=value, personal=personal, dynamic=bool(adjusted))
    millis = int(time.time() * 1000)
    for m in after:
        ident, score = m["id"], m.get("score")
        prior = previous.get(ident, {})
        old = prior.get("score")
        personal = m.get("personal") != prior.get("personal")
        if old != score or personal or bool(m.get("dynamic")) != bool(prior.get("dynamic")):
            db.execute(
                "INSERT OR REPLACE INTO last_rating VALUES(?,?,?,?)",
                (ident, score, m.get("personal"), int(bool(m.get("dynamic")))),
            )
        if old is None or score is None or (old == score and not personal):
            continue
        q = m.get("quote") or {}
        source = q.get("liquiditySource") or q.get("source") or "EREBOR"
        why = cause
        if cause == "restore":
            source = "JSON"
        elif cause == "personal" or personal or m.get("manual"):
            source = "EREBOR"
            why = "reset" if not m.get("manual") and m.get("personal") is None else "personal"
        elif m["status"] == "paused":
            why = "pause"
        elif m["blocked"]:
            why = "status"
        elif m.get("dynamic"):
            why = "liquidity"
        elif q.get("stale"):
            why = "stale"
        elif prior.get("dynamic"):
            why = "recovered"
        else:
            why = "change"
        db.execute(
            "INSERT OR IGNORE INTO ratings VALUES(?,?,?,?,?,?)",
            (ident, millis, old, score, why, str(source)[:180]),
        )
    db.execute(
        "DELETE FROM ratings WHERE rowid IN (SELECT rowid FROM ratings ORDER BY t DESC LIMIT -1 OFFSET 5000)"
    )


def rating_log(db, ident):
    return [
        dict(timestamp=t, old=old, new=new, cause=reason, source=source)
        for t, old, new, reason, source in db.execute(
            "SELECT t,old,new,cause,source FROM ratings WHERE market=? ORDER BY t DESC, rowid DESC LIMIT 30",
            (ident,),
        )
    ]
