"""Local-only storage. No portfolio fields are passed to rate providers."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.parse import urlsplit

import watch
import watch_store as journal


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
    return dict(
        entries=[],
        stars=[],
        hidden=[],
        custom=[],
        notes={},
        auto=True,
        threshold=40,
        alerts=watch.defaults(),
    )


def validate_balances(entries):
    """Match web/ledger.js, including rounding on the exact binary float.

    External JSON imports and other local callers must satisfy the same
    invariants as the form. Sorting is stable within a given calendar day.
    """
    positions = {}
    balances = {}

    def apply(p, qty, replace=False):
        ident = p["id"]
        key = (p["kind"], p["asset"], p["chain"])
        require(positions.setdefault(ident, key) == key)
        amount = Decimal.from_float(float(abs(qty))).quantize(
            Decimal("1E-10"), rounding=ROUND_HALF_UP
        )
        units = int(amount * 10**10)
        current = 0 if replace else balances.get(ident, 0)
        balances[ident] = current + (-units if qty < 0 else units)
        require(balances[ident] >= 0)

    for entry in sorted(entries, key=lambda e: e["date"]):
        p, kind, qty = entry["pos"], entry["kind"], entry["qty"]
        if kind in ("rate", "mark"):
            require(balances.get(p["id"], 0) > 0)
        if kind == "rate":
            require("apr" in entry and p["kind"] != "wallet")
            apply(p, 0)
        elif kind == "transfer":
            apply(p, -qty)
            apply(entry["to"], entry["received"])
        else:
            apply(p, -qty if kind in ("withdraw", "fee") else qty, kind == "mark")


def preferences_with_defaults(raw):
    previous = json.loads(raw)
    return {**empty(), **previous, "alerts": {**watch.defaults(), **previous.get("alerts", {})}}


def validate(state):
    if isinstance(state, dict):
        state.setdefault("threshold", 40)
        state.setdefault("alerts", watch.defaults())
        if isinstance(state["alerts"], dict):
            state["alerts"].setdefault("apyEnabled", False)
            state["alerts"].setdefault("apy", 5.0)
    require(isinstance(state, dict) and set(state) == set(empty()))
    watch.validate(state["alerts"])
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
                "strategy",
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
        require(x.get("strategy", "standard") in ("standard", "lp", "pt"))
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
            and set(x) <= {"score", "note", "eligible", "campaign", "watch"}
        )
        require(x.get("score") is None or number(x["score"], 1, 10))
        require(text(x.get("note", ""), 1200) and type(x.get("eligible", False)) is bool)
        require(text(x.get("campaign", ""), 500))
        require(type(x.get("watch", False)) is bool)
    seen = set()
    # The browser checks its local date. Allow UTC+14 at the server boundary.
    last_day = iso(time.time() + 14 * 3600)[:10]
    for entry in state["entries"]:
        require(isinstance(entry, dict) and key(entry.get("id")) and entry["id"] not in seen)
        seen.add(entry["id"])
        require(
            entry.get("kind")
            in ("deposit", "withdraw", "transfer", "reward", "fee", "mark", "rate")
        )
        require(
            text(entry.get("date"), 10)
            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", entry["date"])
            and entry["date"] <= last_day
            and epoch(entry["date"] + "T00:00:00Z") > 0
        )
        for k in ("pos", "to") if entry["kind"] == "transfer" else ("pos",):
            pos = entry.get(k)
            require(
                isinstance(pos, dict)
                and all(
                    text(pos.get(f), n) and pos[f].strip()
                    for f, n in (
                        ("id", 250),
                        ("asset", 120),
                        ("protocol", 200),
                        ("chain", 200),
                        ("market", 250),
                    )
                )
            )
            require(pos.get("kind") in ("defi", "cex", "wallet", "custom"))
        require(number(entry.get("qty"), 0, 1e12) and number(entry.get("price"), 0, 1e6))
        require(entry["qty"] >= 1e-10 or (entry["qty"] == 0 and entry["kind"] in ("rate", "mark")))
        if entry["kind"] == "transfer":
            require(entry["to"]["id"] != entry["pos"]["id"])
            require(
                number(entry.get("received"), 1e-10, 1e12) and number(entry.get("toPrice"), 0, 1e6)
            )
        for k in ("qty", "price", "received", "toPrice"):
            require(entry.get(k) is None or number(entry[k]))
        require(entry.get("apr") is None or number(entry["apr"], -100, 10000))
        require(text(entry.get("note", ""), 200))
    validate_balances(state["entries"])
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
        strategy=x.get("strategy", "standard"),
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
    d["personal"] = note.get("score")
    if note.get("score") is not None:
        d["score"] = note["score"]
    if q:
        q["stale"] = bool(
            q.get("snapshot")
            or not fresh
            or epoch(q["at"]) > time.time() + 300
            or time.time() - epoch(q["at"]) > (86400 if d.get("manual") else 5400)
        )
        if q.get("frozen"):
            d["status"] = "paused"
        elif (
            q.get("available") == 0
            or q.get("withdrawPaused")
            or q.get("supplyUnavailable")
            or q.get("statusUnverified")
            or q.get("deprecated")
        ):
            d["status"] = "check" if d["status"] != "paused" else "paused"
        elif (
            d["status"] == "check"
            and d["kind"] == "defi"
            and (q.get("available") or 0) > 0
            and not q["stale"]
        ):
            d["status"] = "watch"
        q["campaign"] = "|".join(str(q.get(k) or "") for k in ("source", "reward", "bonusEnd"))
        if q.get("campaignId"):
            q["campaign"] += "|" + str(q["campaignId"])
        if q.get("bonusEnd") and epoch(q["bonusEnd"]) <= time.time():
            for field in (
                "publicRate",
                "publicBase",
                "publicBonus",
                "publicUnit",
                "merklApr",
                "siteApr",
                "vaultNet7d",
                "vaultRewardNow",
                "vaultRewardAt",
                "siteApy",
                "rewardParts",
                "delta24",
                "avg30",
            ):
                q.pop(field, None)
            # Never represent an unknown base as 0% (e.g. an expired promo-only quote).
            if q.get("base") is None:
                q.update(expired=True, bonus=0, rate=None, stale=True)
            else:
                q.update(expired=True, bonus=0, rate=q["base"])
        if q.get("conditional") and q.get("bonus") and not q.get("expired") and d["kind"] == "defi":
            q["confirmed"] = bool(note.get("eligible") and note.get("campaign") == q["campaign"])
            if not q["confirmed"]:
                q.update(possible=q["rate"], rate=q.get("base"))
        d["quote"] = q
    # Operational gates cannot be removed by choosing a higher personal score.
    d["blocked"] = d.get("status") in ("paused", "check")
    if d.get("score") is not None and d["kind"] == "defi" and not d.get("manual"):
        # A conservative operational overlay. The initial and personal scores remain intact.
        amount, vol = q.get("available"), q.get("volume")
        if d["blocked"]:
            d["dynamic"] = "Ограничение или непроверенный статус · не выше 5.9"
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
        self.dispatch_changes = 0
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
                CREATE TABLE IF NOT EXISTS observation_meta(
                    m TEXT, t INTEGER, stamp INTEGER, source TEXT, days INTEGER,
                    PRIMARY KEY(m,t), FOREIGN KEY(m,t) REFERENCES hourly(m,t) ON DELETE CASCADE);
                CREATE TABLE IF NOT EXISTS runs(t INTEGER PRIMARY KEY, n INTEGER, errors TEXT);
                CREATE TABLE IF NOT EXISTS snapshots(rev INTEGER PRIMARY KEY, updated TEXT, state TEXT);
            """)
            db.executescript(journal.SCHEMA)
            # v0.1 observations lack per-sample provenance. They are preserved
            # as legacy history, never used to infer a new same-source delta.
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.execute("UPDATE latest SET ok=0")
                db.execute("PRAGMA user_version=2")
            db.execute("INSERT OR IGNORE INTO prefs VALUES(1,0,?)", (encode(empty()),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _prefs(db):
        revision, value = db.execute("SELECT rev,state FROM prefs WHERE id=1").fetchone()
        return revision, preferences_with_defaults(value)

    def preferences(self):
        with self.connect() as db:
            return self._prefs(db)

    def _markets(self, db, state, trends=False):
        latest = {m: (json.loads(q), ok) for m, q, ok in db.execute("SELECT m,q,ok FROM latest")}
        markets = []
        for row in self.catalogue + [manual_row(x) for x in state["custom"]]:
            q, ok = latest.get(row["id"], (None, True))
            market = decorate(row, q, state["notes"].get(row["id"], {}), ok)
            if trends and q and not market["quote"].get("stale"):
                self._trends(db, market["id"], market["quote"])
            markets.append(market)
        return markets

    @staticmethod
    def _trends(db, ident, q):
        """Only comparable observations, using actual time rather than slot time."""
        if q.get("publicRate") is not None and (
            q.get("possible") is not None or q.get("publicUnit") != q.get("unit")
        ):
            # Neither a base-only trend nor an APY trend describes the advertised APR.
            q["delta24"] = q["avg30"] = None
            return
        if q.get("days") or q.get("rate") is None or q.get("indicative"):
            return
        stamp = int(epoch(q["at"]))
        source = q.get("source", "")
        basis = "base" if q.get("possible") is not None or q.get("expired") else "rate"
        if basis == "base":
            # The upstream composite includes incentives outside the user's eligibility.
            q["delta24"] = q["avg30"] = None
        if q.get("delta24") is None:
            prior = db.execute(
                f"""SELECT h.{basis} FROM hourly h JOIN observation_meta p USING(m,t)
                    WHERE h.m=? AND h.t BETWEEN ? AND ? AND h.unit=?
                    AND p.days=0 AND p.source=? AND ABS(p.stamp-?)<=1800
                    ORDER BY ABS(p.stamp-?) ASC LIMIT 1""",
                (
                    ident,
                    stamp - 91800,
                    stamp - 84600,
                    q["unit"],
                    source,
                    stamp - 86400,
                    stamp - 86400,
                ),
            ).fetchone()
            if prior and prior[0] is not None:
                q.update(delta24=round(q["rate"] - prior[0], 8), localDelta=True)
        if q.get("avg30") is None:
            slot = (stamp // 3600) * 3600
            average, n = db.execute(
                f"""SELECT AVG(h.{basis}),COUNT(h.{basis}) FROM hourly h JOIN observation_meta p USING(m,t)
                    WHERE h.m=? AND h.t BETWEEN ? AND ? AND h.unit=? AND p.days=0 AND p.source=?""",
                (ident, slot - 719 * 3600, slot, q["unit"], source),
            ).fetchone()
            if n == 720:
                q.update(avg30=average, localAverage=True)

    def read(self):
        with self.connect() as db:
            db.execute("BEGIN")
            rev, state = self._prefs(db)
            markets = self._markets(db, state, trends=True)
            runs = [
                dict(at=iso(t), count=n, errors=json.loads(e))
                for t, n, e in db.execute("SELECT t,n,errors FROM runs ORDER BY t DESC LIMIT 8")
            ]
            last_ok = db.execute("SELECT MAX(t) FROM runs WHERE n>0").fetchone()[0]
            return dict(
                rev=rev,
                state=state,
                markets=markets,
                runs=runs,
                lastSuccess=iso(last_ok) if last_ok is not None else None,
                prices=journal.prices_at(db, time.time()),
                notifications=journal.status(db),
            )

    def save(self, revision, state, history=None, ratings=None):
        require(type(revision) is int and revision >= 0)
        validate(state)
        if ratings is not None:
            require(history is not None and isinstance(ratings, list) and len(ratings) <= 5000)
            for r in ratings:
                require(
                    isinstance(r, list)
                    and len(r) == 6
                    and key(r[0])
                    and type(r[1]) is int
                    and 0 < r[1] < (time.time() + 300) * 1000
                    and number(r[2], 1, 10)
                    and number(r[3], 1, 10)
                    and r[4] in journal.CAUSES
                    and text(r[5], 180)
                )
        if history is not None:
            require(isinstance(history, list) and len(history) <= 400000)
            for r in history:
                require(
                    isinstance(r, list)
                    and len(r) in (7, 10)
                    and key(r[0])
                    and type(r[1]) is int
                    and 0 < r[1] < time.time() + 300
                )
                require(number(r[2], -100, 1e6) and r[3] in ("APR", "APY"))
                require(all(x is None or number(x, -100) for x in r[4:7]))
                if len(r) == 10:
                    require(
                        type(r[7]) is int
                        and r[1] <= r[7] < r[1] + 3600
                        and r[7] < time.time() + 300
                        and text(r[8], 160)
                        and type(r[9]) is int
                        and 0 <= r[9] <= 3650
                    )
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rev, old = db.execute("SELECT rev,state FROM prefs WHERE id=1").fetchone()
            if revision != rev:
                raise Conflict()
            old_prefs = preferences_with_defaults(old)
            old_markets = self._markets(db, old_prefs)
            db.execute("INSERT INTO snapshots VALUES(?,?,?)", (rev, iso(), old))
            db.execute("DELETE FROM snapshots WHERE rev<?", (rev - 4,))
            db.execute("UPDATE prefs SET rev=?,state=? WHERE id=1", (rev + 1, encode(state)))
            if history is not None:
                # Keep newer local measurements and merge gaps in the time series.
                for point in history:
                    added = db.execute(
                        "INSERT OR IGNORE INTO hourly VALUES(?,?,?,?,?,?,?)", point[:7]
                    )
                    if added.rowcount and len(point) == 10:
                        db.execute(
                            "INSERT INTO observation_meta VALUES(?,?,?,?,?)",
                            [*point[:2], *point[7:]],
                        )
                if ratings:
                    db.executemany("INSERT OR IGNORE INTO ratings VALUES(?,?,?,?,?,?)", ratings)
                journal.set_enabled(db, False)
                db.execute("DELETE FROM observations")
            elif any(state[k] != old_prefs[k] for k in ("alerts", "hidden", "stars", "notes")):
                journal.reconcile(db, self.catalogue, old_prefs, state)
            journal.track_ratings(
                db,
                old_markets,
                self._markets(db, state),
                "restore" if history is not None else None,
            )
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
                state=preferences_with_defaults(state),
                ratings=[list(r) for r in db.execute("SELECT * FROM ratings ORDER BY t,rowid")],
                history=[
                    list(r if r[7] is not None else r[:7])
                    for r in db.execute(
                        """SELECT h.*,p.stamp,p.source,p.days FROM hourly h
                           LEFT JOIN observation_meta p USING(m,t) ORDER BY h.m,h.t"""
                    )
                ],
            )

    @staticmethod
    def log_hour(db, ident, q):
        if q.get("snapshot"):
            return
        stamp = int(epoch(q["at"]))
        slot = (stamp // 3600) * 3600
        db.execute(
            "INSERT OR REPLACE INTO hourly VALUES(?,?,?,?,?,?,?)",
            (
                ident,
                slot,
                q["rate"],
                q["unit"],
                q.get("base"),
                q.get("bonus"),
                q.get("available"),
            ),
        )

        db.execute(
            "INSERT OR REPLACE INTO observation_meta VALUES(?,?,?,?,?)",
            (ident, slot, stamp, str(q.get("source") or "")[:160], q.get("days") or 0),
        )

    def retry_ids(self):
        """Exactly the same two problem groups as the status dialog. No user URLs."""
        with self.connect() as db:
            _, state = self._prefs(db)
            targets = set()
            for m in self._markets(db, state):
                if m.get("manual") or not (m["kind"] == "defi" or m.get("liveSource")):
                    continue
                q = m.get("quote") or {}
                if (
                    q.get("rate") is None
                    or q.get("stale")
                    or q.get("snapshot")
                    or q.get("bonusUnverified")
                    or q.get("statusUnverified")
                    or q.get("campaignScan") == "partial"
                    or q.get("vaultRewardUnverified")
                    or q.get("coverage") == "base_only"
                    or q.get("crossCheck") == "conflict"
                ):
                    targets.add(m["id"])
            return targets

    def record(self, quotes, errors, prices=None, *, only=None):
        now = int(time.time())
        n = 0
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            _, state = self._prefs(db)
            old_markets = self._markets(db, state)
            if only is None:
                db.execute("UPDATE latest SET ok=0")
            else:
                db.executemany("UPDATE latest SET ok=0 WHERE m=?", [(mid,) for mid in only])
            for ident, q in quotes.items():
                if (
                    (only is not None and ident not in only)
                    or ident not in self.ids
                    or not valid_quote(q)
                ):
                    continue
                db.execute("INSERT OR REPLACE INTO latest VALUES(?,?,1)", (ident, encode(q)))
                self.log_hour(db, ident, q)
                n += 1
            if only is None:
                journal.record_prices(db, prices)
            markets = self._markets(db, state)
            journal.track_ratings(db, old_markets, markets)
            journal.observe(db, markets, state, journal.prices_at(db, now), now)
            db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?)", (now, n, encode(errors[:25])))
            db.execute("DELETE FROM runs WHERE t<?", (now - 60 * 86400,))
            db.execute("DELETE FROM hourly WHERE t<?", (now - 100 * 86400,))
        return n

    def history(self, ident):
        with self.connect() as db:
            return [
                dict(
                    at=iso(stamp or t),
                    rate=rate,
                    unit=unit,
                    base=base,
                    bonus=bonus,
                    available=avail,
                    source=source,
                    days=days,
                )
                for t, rate, unit, base, bonus, avail, stamp, source, days in db.execute(
                    """SELECT h.t,h.rate,h.unit,h.base,h.bonus,h.available,p.stamp,p.source,p.days
                       FROM hourly h LEFT JOIN observation_meta p USING(m,t)
                       WHERE h.m=? AND h.t>? ORDER BY h.t""",
                    (ident, int(time.time() - 31 * 86400)),
                )
            ]

    def rating_history(self, ident):
        with self.connect() as db:
            return journal.rating_log(db, ident)

    def delivery_enabled(self, on, target=None):
        require(type(on) is bool)
        with self.connect() as db:
            journal.set_enabled(db, on, target)

    def dispatch(self, now, target=None):
        """Prepare a daily digest if due and claim eligible queued alerts."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            _, state = self._prefs(db)
            if target is not None:
                if not journal.ensure_destination(db, target):
                    self.dispatch_changes += 1
            if not state["auto"] and not journal.enabled(db):
                return [], ""
            pending = db.execute("SELECT 1 FROM events WHERE status='queued' LIMIT 1").fetchone()
            date = watch.digest_date(state["alerts"], now)
            last = db.execute("SELECT digest FROM delivery WHERE id=1").fetchone()[0]
            due = state["auto"] and date and date > last
            if not pending and not due:
                return [], ""
            prices = journal.prices_at(db, now)
            markets = self._markets(db, state)
            if due:
                journal.digest(db, markets, state, prices, now)
            result = journal.claim(db, markets, state, prices, now)
            if db.total_changes:
                self.dispatch_changes += 1
            return result

    def confirm(self, ids, ok):
        with self.connect() as db:
            journal.complete(db, ids, ok)
