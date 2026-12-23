"""Time-series provenance, bundled catalog and upgrades from the original database."""

import json
import sqlite3
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import defi
import exchanges
import storage as st

NOW = 1_788_600_000
H = 3600


def rate(at=NOW, value=6, **extra):
    return {"rate": value, "source": "Fixture", "unit": "APR", "days": 0, "at": st.iso(at), **extra}


class HourlyHistory(TestCase):
    def setUp(self):
        clock = patch.object(time, "time", return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite"
        self.row = defi.catalog()[0]
        self.key = self.row["id"]
        self.db = st.Database(self.path, [self.row])

    def record(self, q):
        self.db.record({self.key: q}, [])
        return self.db.read()["markets"][0]["quote"]

    def test_observation_retains_time_source_and_comparable_24h_delta(self):
        self.record(rate(NOW - 24 * H, 5.3))
        q = self.record(rate())
        self.assertEqual(q["delta24"], 0.7)
        self.assertTrue(q["localDelta"])
        obs = self.db.history(self.key)
        self.assertEqual(obs[-1]["at"], st.iso(NOW))
        self.assertEqual(obs[-1]["source"], "Fixture")

    def test_different_period_provider_or_unit_never_mix(self):
        for attributes in ({"source": "Alternate"}, {"unit": "APY"}, {"days": 7}):
            self.record(rate(NOW - 24 * H, 3, **attributes))
            self.assertIsNone(self.record(rate()).get("delta24"))
        # Manual update an hour late is not a 24h baseline.
        self.clock.return_value += H
        q = self.record(rate(NOW + H, 8))
        self.assertIsNone(q.get("delta24"))

    def test_conditional_bonus_uses_comparable_base_diff_only(self):
        self.record(rate(NOW - 24 * H, 6, base=4, bonus=2, conditional=True))
        q = self.record(rate(NOW, 13, base=4.25, bonus=8.75, conditional=True, delta24=7, avg30=9))
        self.assertEqual(q["delta24"], 0.25)
        self.assertIsNone(q.get("avg30"))

    def test_full_month_mean_requires_all_buckets(self):
        with self.db.connect() as db:
            for n in range(1, 720):
                self.db.log_hour(db, self.key, rate(NOW - n * H, 5))
        self.assertEqual(self.record(rate(NOW, 5))["avg30"], 5)
        with self.db.connect() as db:
            db.execute(
                "DELETE FROM hourly WHERE m=? AND t=(SELECT MIN(t) FROM hourly)", (self.key,)
            )
            self.assertEqual(db.execute("SELECT COUNT(*) FROM observation_meta").fetchone()[0], 719)
        self.assertIsNone(self.record(rate()).get("avg30"))

    def test_legacy_samples_preserved_but_not_used_as_authoritative_baselines(self):
        legacy = [self.key, NOW // H * H - 24 * H, 3, "APR", 3, 0, None]
        self.db.save(0, st.empty(), [legacy])
        self.assertIsNone(self.record(rate()).get("delta24"))
        self.assertIsNone(self.db.history(self.key)[0]["source"])
        self.assertEqual(self.db.backup()["history"][0], legacy)

    def test_new_export_retains_provenance_but_never_overwrites_newer_local_rows(self):
        self.record(rate(NOW - 24 * H, 3))
        self.record(rate(NOW, 4))
        data = json.loads(st.encode(self.db.backup()))
        copy = st.Database(self.path.with_name("copy.sqlite"), [self.row])
        copy.record({self.key: rate(NOW + 10, 7, source="Local")}, [])
        copy.save(0, data["state"], data["history"])
        history = copy.history(self.key)
        self.assertEqual([r["source"] for r in history], ["Fixture", "Local"])
        self.assertEqual(history[1]["rate"], 7)
        for index, value in ((7, NOW + 2 * H), (8, True), (9, False)):
            malformed = list(data["history"][-1])
            malformed[index] = value
            with self.assertRaises(ValueError):
                copy.save(1, st.empty(), [malformed])

    def test_upgrading_old_database_keeps_notes_and_marks_legacy_quotes_stale(self):
        path = self.path.with_name("v1.sqlite")
        state = st.empty()
        state.pop("alerts")
        state["notes"][self.key] = {"note": "keep"}
        with sqlite3.connect(path) as db:
            db.executescript("""
             CREATE TABLE prefs(id INTEGER PRIMARY KEY, rev INTEGER, state TEXT);
             CREATE TABLE latest(m TEXT PRIMARY KEY,q TEXT,ok INTEGER);
             CREATE TABLE hourly(m TEXT,t INTEGER,rate REAL,unit TEXT,base REAL,bonus REAL,
                available REAL,PRIMARY KEY(m,t));
            """)
            db.execute("INSERT INTO prefs VALUES(1,12,?)", (st.encode(state),))
            db.execute("INSERT INTO latest VALUES(?,?,1)", (self.key, st.encode(rate())))
            db.execute("INSERT INTO hourly VALUES(?,?,3,'APR',3,0,NULL)", (self.key, NOW // H * H))
        db.close()
        upgraded = st.Database(path, [self.row])
        result = upgraded.read()
        self.assertEqual(result["rev"], 12)
        self.assertIn("alerts", result["state"])
        self.assertEqual(result["state"]["notes"][self.key], {"note": "keep"})
        self.assertTrue(result["markets"][0]["quote"]["stale"])
        self.assertEqual(len(upgraded.history(self.key)), 1)
        upgraded.record({self.key: rate(value=7)}, [])
        again = st.Database(path, [self.row])
        self.assertFalse(again.read()["markets"][0]["quote"]["stale"])

    def test_real_campaign_id_breaks_old_permission(self):
        q = rate(base=4, bonus=2, conditional=True, campaignId="campaign-A")
        campaign = st.decorate(self.row, q, {}, True)["quote"]["campaign"]
        note = {"eligible": True, "campaign": campaign}
        self.assertTrue(st.decorate(self.row, q, note, True)["quote"]["confirmed"])
        self.assertFalse(
            st.decorate(self.row, dict(q, campaignId="campaign-B"), note, True)["quote"][
                "confirmed"
            ]
        )

    def test_expired_unknown_base_is_missing(self):
        old = rate(bonusEnd=st.iso(NOW - 1), bonus=6)
        result = st.decorate(self.row, old, {}, True)
        self.assertIsNone(result["quote"]["rate"])
        self.assertTrue(result["quote"]["stale"])

    def test_editorial_values_match_all_individual_factor_scores(self):
        for row in defi.catalog() + exchanges.catalog():
            with self.subTest(id=row["id"]):
                self.assertEqual(len(row["factors"]), 4)
                self.assertEqual(
                    round(
                        sum(float(a) * b for a, b in zip(row["factors"], [0.3, 0.3, 0.2, 0.2])), 1
                    ),
                    row["score"],
                )
                self.assertTrue(1 < row["score"] < 10)
