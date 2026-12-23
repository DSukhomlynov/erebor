"""Local-only storage. No portfolio fields are passed to rate providers."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


def iso(stamp=None):
    return (
        datetime.fromtimestamp(time.time() if stamp is None else stamp, timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def epoch(value):
    if not isinstance(value, str):
        return 0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (OSError, ValueError, OverflowError):
        return 0


def encode(val):
    return json.dumps(val, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def require(ok):
    if not ok:
        raise ValueError("Неверные данные")


def number(val, low=0, high=1e18):
    return type(val) in (int, float) and low <= val <= high and math.isfinite(val)


def key(s):
    return (
        isinstance(s, str)
        and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,149}", s))
        and s not in ("constructor", "prototype", "toString")
    )


def text(s, size=200):
    return isinstance(s, str) and len(s) <= size


def empty():
    return dict(entries=[], stars=[], hidden=[], custom=[], notes={}, auto=True, threshold=40)


def validate(state):
    if isinstance(state, dict):
        state.setdefault("threshold", 40)
    require(isinstance(state, dict) and set(state) == set(empty()))
    require(number(state.get("threshold"), 1, 100))
    require(type(state["auto"]) is bool)
    for k in ["entries", "stars", "hidden", "custom"]:
        require(isinstance(state[k], list) and len(state[k]) <= 10000)
    for k in ["stars", "hidden"]:
        require(all(key(x) for x in state[k]))
    require(len(state["custom"]) <= 300)
    seen = set()
    for x in state["custom"]:
        require(isinstance(x, dict) and key(x.get("id")) and x["id"].startswith("user-"))
        require(x["id"] not in seen)
        seen.add(x["id"])
        require(
            set(x)
            <= {
                "id",
                "protocol",
                "chain",
                "asset",
                "market",
                "url",
                "kind",
                "rate",
                "score",
                "limit",
                "term",
                "at",
                "bonus",
                "bonusEnd",
                "reward",
            }
        )
        require(
            all(
                text(x.get(k), 120) and x[k].strip()
                for k in ("protocol", "chain", "asset", "market")
            )
        )
        require(x.get("kind") in ("defi", "cex") and number(x.get("term"), 0, 3650))
        require(text(x.get("limit")) and text(x.get("reward", "")))
        require(number(x.get("rate"), 0, 10000) and number(x.get("bonus", 0), 0, x["rate"]))
        require(number(x.get("score"), 1, 10) and 0 < epoch(x.get("at")) < time.time() + 300)
        require(not x.get("bonusEnd") or epoch(x.get("bonusEnd")) > 0)
        require(text(x.get("url"), 1000))
        link = urlsplit(x["url"])
        require(
            link.scheme == "https" and link.hostname and not link.username and not link.password
        )
    require(isinstance(state["notes"], dict) and len(state["notes"]) <= 1000)
    for ident, x in state["notes"].items():
        require(
            key(ident)
            and isinstance(x, dict)
            and set(x) <= {"score", "note", "eligible", "campaign"}
        )
        require(x.get("score") is None or number(x["score"], 1, 10))
        require(text(x.get("note", ""), 1200) and type(x.get("eligible", False)) is bool)
        require(text(x.get("campaign", ""), 500))
    seen = set()
    for entry in state["entries"]:
        require(isinstance(entry, dict) and key(entry.get("id")) and entry["id"] not in seen)
        seen.add(entry["id"])
        require(
            entry.get("kind")
            in ("deposit", "withdraw", "transfer", "reward", "fee", "mark", "rate")
        )
        require(text(entry.get("date"), 10) and epoch(entry["date"] + "T00:00:00Z") > 0)
        for k in ("pos", "to") if entry["kind"] == "transfer" else ("pos",):
            pos = entry.get(k)
            require(
                isinstance(pos, dict)
                and all(
                    text(pos.get(f), 250) for f in ("id", "asset", "protocol", "chain", "market")
                )
            )
            require(pos.get("kind") in ("defi", "cex", "wallet", "custom"))
        require(number(entry.get("qty"), 0, 1e12) and number(entry.get("price"), 0, 1e6))
        require(entry["qty"] > 0 or entry["kind"] in ("rate", "mark"))
        if entry["kind"] == "transfer":
            require(entry["to"]["id"] != entry["pos"]["id"])
            require(
                number(entry.get("received"), 1e-18, 1e12) and number(entry.get("toPrice"), 0, 1e6)
            )
        for k in ("qty", "price", "received", "toPrice"):
            require(entry.get(k) is None or number(entry[k]))
        require(entry.get("apr") is None or number(entry["apr"], -100, 10000))
        require(text(entry.get("note", ""), 1200))
    require(len(encode(state).encode()) <= 6_000_000)
    return state


def valid_quote(q):
    return (
        isinstance(q, dict)
        and q.get("unit") in ("APR", "APY")
        and number(q.get("rate"), -100, 1e6)
        and 0 < epoch(q.get("at")) <= time.time() + 300
        and all(
            q.get(k) is None or number(q[k], -100 if k == "base" else 0)
            for k in ("base", "bonus", "available", "volume")
        )
    )


def manual_row(x):
    d = {
        k: x[k]
        for k in (
            "id",
            "kind",
            "asset",
            "protocol",
            "market",
            "url",
            "chain",
            "score",
            "term",
            "limit",
        )
    }
    bonus = x.get("bonus", 0)
    d.update(
        manual=True,
        status="watch",
        risk="Личная запись. Ставка, лимиты и оценка заданы вручную.",
        quote=dict(
            rate=x["rate"],
            unit="APR",
            base=x["rate"] - bonus,
            bonus=bonus,
            reward=x.get("reward", ""),
            bonusEnd=x.get("bonusEnd"),
            days=0,
            source="Вручную",
            at=x["at"],
            snapshot=False,
        ),
    )
    return d


def decorate(row, quote, note, fresh):
    d = dict(row)
    q = dict(quote or row.get("quote") or {})
    d["editorial"] = row.get("score")
    if note.get("score") is not None:
        d["score"] = note["score"]
    if q:
        q["stale"] = bool(
            q.get("snapshot")
            or not fresh
            or time.time() - epoch(q["at"]) > (86400 if d.get("manual") else 5400)
        )
        if q.get("frozen"):
            d["status"] = "paused"
        elif q.get("available") == 0:
            d["status"] = "check" if d["status"] != "paused" else "paused"
        elif (
            d["status"] == "check"
            and d["kind"] == "defi"
            and (q.get("available") or 0) > 0
            and not q["stale"]
        ):
            d["status"] = "watch"
        q["campaign"] = "|".join(str(q.get(k) or "") for k in ("source", "reward", "bonusEnd"))
        if q.get("bonusEnd") and epoch(q["bonusEnd"]) <= time.time():
            q.update(expired=True, bonus=0, rate=q.get("base") or 0)
        if q.get("conditional") and q.get("bonus") and not q.get("expired") and d["kind"] == "defi":
            q["confirmed"] = bool(note.get("eligible") and note.get("campaign") == q["campaign"])
            if not q["confirmed"]:
                q.update(possible=q["rate"], rate=q.get("base") or 0)
        d["quote"] = q
    # Operational gates cannot be removed by choosing a higher personal score.
    d["blocked"] = d.get("status") in ("paused", "check")
    if d.get("score") is not None and d["kind"] == "defi" and not d.get("manual"):
        # A conservative operational overlay. The initial and personal scores remain intact.
        amount, vol = q.get("available"), q.get("volume")
        if d["blocked"]:
            d["dynamic"] = "Пауза или нулевой остаток · не выше 5.9"
            d["score"] = min(5.9, d["score"])
        elif not q.get("stale") and amount is not None and vol and amount / vol < 0.02:
            d["dynamic"] = "Свободно менее 2% от объёма · −0.5"
            d["score"] = round(max(1, d["score"] - 0.5), 1)
    return d


class Conflict(Exception):
    pass


class Database:
    def __init__(self, path, catalogue):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.catalogue = catalogue
        self.ids = {r["id"] for r in catalogue}
        if len(self.ids) != len(catalogue):
            raise ValueError("Повторяющийся рынок")
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS prefs(id INTEGER PRIMARY KEY, rev INTEGER, state TEXT);
                CREATE TABLE IF NOT EXISTS latest(m TEXT PRIMARY KEY, q TEXT, ok INTEGER);
                CREATE TABLE IF NOT EXISTS hourly(m TEXT, t INTEGER, rate REAL, unit TEXT, base REAL,
                      bonus REAL, available REAL, PRIMARY KEY(m,t));
                CREATE TABLE IF NOT EXISTS runs(t INTEGER PRIMARY KEY, n INTEGER, errors TEXT);
                CREATE TABLE IF NOT EXISTS snapshots(rev INTEGER PRIMARY KEY, updated TEXT, state TEXT);
            """)
            db.execute("INSERT OR IGNORE INTO prefs VALUES(1,0,?)", (encode(empty()),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def preferences(self):
        with self.connect() as db:
            rev, s = db.execute("SELECT rev,state FROM prefs WHERE id=1").fetchone()
            return rev, json.loads(s)

    def read(self):
        with self.connect() as db:
            db.execute("BEGIN")
            rev, state = db.execute("SELECT rev,state FROM prefs WHERE id=1").fetchone()
            s = json.loads(state)
            s.setdefault("threshold", 40)
            latest = {
                m: (json.loads(q), ok) for m, q, ok in db.execute("SELECT m,q,ok FROM latest")
            }
            runs = [
                dict(at=iso(t), count=n, errors=json.loads(e))
                for t, n, e in db.execute("SELECT t,n,errors FROM runs ORDER BY t DESC LIMIT 8")
            ]
        markets = []
        for row in self.catalogue + [manual_row(x) for x in s["custom"]]:
            q, ok = latest.get(row["id"], (None, True))
            markets.append(decorate(row, q, s["notes"].get(row["id"], {}), ok))
        return dict(rev=rev, state=s, markets=markets, runs=runs)

    def save(self, revision, state, history=None):
        validate(state)
        if history is not None:
            require(isinstance(history, list) and len(history) <= 400000)
            for r in history:
                require(
                    isinstance(r, list)
                    and len(r) == 7
                    and key(r[0])
                    and type(r[1]) is int
                    and 0 < r[1] < time.time() + 300
                )
                require(number(r[2], -100, 1e6) and r[3] in ("APR", "APY"))
                require(all(x is None or number(x, -100) for x in r[4:]))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rev, old = db.execute("SELECT rev,state FROM prefs WHERE id=1").fetchone()
            if revision != rev:
                raise Conflict()
            db.execute("INSERT INTO snapshots VALUES(?,?,?)", (rev, iso(), old))
            db.execute("DELETE FROM snapshots WHERE rev<?", (rev - 4,))
            db.execute("UPDATE prefs SET rev=?,state=? WHERE id=1", (rev + 1, encode(state)))
            if history is not None:
                # Keep newer local measurements and merge gaps in the time series.
                db.executemany("INSERT OR IGNORE INTO hourly VALUES(?,?,?,?,?,?,?)", history)
            for row in state["custom"]:
                self.log_hour(db, row["id"], manual_row(row)["quote"])
        return rev + 1

    def backup(self):
        with self.connect() as db:
            db.execute("BEGIN")
            state = db.execute("SELECT state FROM prefs WHERE id=1").fetchone()[0]
            return dict(
                format="erebor-1",
                exported=iso(),
                state=json.loads(state),
                history=db.execute("SELECT * FROM hourly ORDER BY m,t").fetchall(),
            )

    @staticmethod
    def log_hour(db, ident, q):
        if q.get("snapshot"):
            return
        db.execute(
            "INSERT OR REPLACE INTO hourly VALUES(?,?,?,?,?,?,?)",
            (
                ident,
                int(epoch(q["at"]) // 3600) * 3600,
                q["rate"],
                q["unit"],
                q.get("base"),
                q.get("bonus"),
                q.get("available"),
            ),
        )

    def record(self, quotes, errors):
        now = int(time.time())
        n = 0
        with self.connect() as db:
            db.execute("UPDATE latest SET ok=0")
            for ident, q in quotes.items():
                if ident not in self.ids or not valid_quote(q):
                    continue
                db.execute("INSERT OR REPLACE INTO latest VALUES(?,?,1)", (ident, encode(q)))
                self.log_hour(db, ident, q)
                n += 1
            db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?)", (now, n, encode(errors[:25])))
            db.execute("DELETE FROM runs WHERE t<?", (now - 60 * 86400,))
            db.execute("DELETE FROM hourly WHERE t<?", (now - 100 * 86400,))
        return n

    def history(self, ident):
        with self.connect() as db:
            return [
                dict(at=iso(t), rate=rate, unit=unit, base=base, bonus=bonus, available=avail)
                for t, rate, unit, base, bonus, avail in db.execute(
                    "SELECT t,rate,unit,base,bonus,available FROM hourly WHERE m=? AND t>? ORDER BY t",
                    (ident, int(time.time() - 31 * 86400)),
                )
            ]
