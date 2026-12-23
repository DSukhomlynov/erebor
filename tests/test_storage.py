"""Isolated SQLite tests. No production portfolio directory or network calls."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import storage as store

NOW = 1_766_000_000
HOUR = 3600


def quote(**changes):
    return dict(
        dict(
            rate=5,
            unit="APR",
            at=store.iso(NOW),
            base=4,
            bonus=1,
            reward="COIN",
            available=400,
            volume=1000,
            days=0,
            source="Fixture",
            snapshot=False,
        ),
        **changes,
    )


def market(**changes):
    return dict(
        dict(
            id="alpha",
            protocol="Example",
            kind="defi",
            asset="USDC",
            market="Lending",
            chain="Example Chain",
            score=7.8,
            status="watch",
            term=0,
            url="https://example.org/lend",
            limit="",
            quote=None,
        ),
        **changes,
    )


def custom(**changes):
    row = market(id="user-one")
    for field in ("quote", "status"):
        del row[field]
    row.update(rate=6.5, bonus=2.5, bonusEnd=store.iso(NOW + HOUR), at=store.iso(NOW))
    row.update(changes)
    return row


def position():
    return {
        k: v
        for k, v in market().items()
        if k in ("id", "kind", "protocol", "asset", "market", "chain")
    }


def operation(**changes):
    return dict(
        dict(
            kind="deposit",
            id="m1",
            date="2025-01-01",
            pos=position(),
            qty=10,
            price=1,
            note="пример",
        ),
        **changes,
    )


class StorageTests(TestCase):
    def setUp(self):
        clock = patch.object(store.time, "time", return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "app" / "test.sqlite3"
        self.items = [market(), market(id="beta", kind="cex")]
        self.db = store.Database(self.path, self.items)

    def test_preferences_revision_and_restart(self):
        self.assertEqual(self.db.preferences(), (0, store.empty()))
        prefs = dict(
            store.empty(),
            stars=["alpha"],
            hidden=["beta"],
            auto=False,
            entries=[operation()],
            notes={"alpha": {"score": 6.3, "note": "проверить"}},
        )
        self.assertEqual(self.db.save(0, prefs), 1)
        reopened = store.Database(self.path, self.items)
        self.assertEqual(reopened.preferences(), (1, prefs))
        row = reopened.read()["markets"][0]
        self.assertEqual(row["score"], 6.3)
        self.assertEqual(row["editorial"], 7.8)
        self.assertEqual(self.items[0]["score"], 7.8)
        with self.assertRaises(store.Conflict):
            self.db.save(0, store.empty())
        self.assertEqual(reopened.preferences(), (1, prefs))

    def test_duplicate_market_ids_rejected(self):
        with self.assertRaises(ValueError):
            store.Database(self.path, [market(), market()])

    def test_malformed_input_rejected_atomically(self):
        invalid = [
            dict(extra=1),
            dict(auto=0),
            dict(stars=["bad id"]),
            dict(hidden=["constructor"]),
            dict(notes={"a": {"eligible": "yes"}}),
            dict(notes={"a": {"score": 11}}),
            dict(entries=[operation(), operation()]),
            dict(entries=[operation(kind="unknown")]),
            dict(entries=[operation(qty=-1)]),
            dict(entries=[operation(date="2025-02-30")]),
            dict(entries=[operation(kind="transfer")]),
            dict(entries=[operation(price=True)]),
            dict(custom=[custom(), custom()]),
            dict(custom=[custom(id="alpha")]),
            dict(custom=[custom(score=0)]),
            dict(custom=[custom(rate=float("nan"))]),
            dict(custom=[custom(bonus=8)]),
            dict(custom=[custom(bonusEnd="yesterday")]),
            dict(custom=[custom(at=store.iso(NOW + HOUR))]),
            dict(custom=[custom(url="https://name:password@example.org")]),
            dict(custom=[custom(url="http://example.org")]),
        ]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.db.save(0, dict(store.empty(), **change))
        self.assertEqual(self.db.preferences(), (0, store.empty()))
        self.assertEqual(self.db.backup()["history"], [])

    def test_gaps_and_newest_value_per_hour(self):
        self.assertEqual(self.db.record({"alpha": quote(rate=3)}, []), 1)
        self.db.record({"alpha": quote(rate=5)}, [])
        self.clock.return_value = NOW + 3 * HOUR
        self.db.record({"alpha": quote(at=store.iso(NOW + 3 * HOUR), rate=7)}, [])
        series = self.db.history("alpha")
        self.assertEqual([x["rate"] for x in series], [5, 7])
        self.assertEqual(store.epoch(series[1]["at"]) - store.epoch(series[0]["at"]), 3 * HOUR)
        self.assertEqual(self.db.history("beta"), [])

    def test_unsupported_invalid_or_unknown_rates_ignored(self):
        for change in [
            {"rate": float("nan")},
            {"rate": float("inf")},
            {"rate": True},
            {"unit": "hourly"},
            {"bonus": "0"},
            {"at": store.iso(NOW + 600)},
        ]:
            with self.subTest(change=change):
                self.assertFalse(store.valid_quote(quote(**change)))
        self.assertEqual(self.db.record({"alpha": quote(unit="daily"), "unknown": quote()}, []), 0)
        self.assertEqual(self.db.history("alpha"), [])

    def test_missing_feed_keeps_last_success_and_marks_it_stale(self):
        self.db.record({"alpha": quote(), "beta": quote(rate=6)}, [])
        self.clock.return_value += 1
        self.db.record({"beta": quote(rate=7)}, ["Нет ответа от источника"])
        snapshot = self.db.read()
        a, b = snapshot["markets"]
        self.assertEqual(a["quote"]["rate"], 5)
        self.assertTrue(a["quote"]["stale"])
        self.assertFalse(b["quote"]["stale"])
        self.assertEqual(b["quote"]["rate"], 7)
        self.assertEqual(snapshot["runs"][0]["count"], 1)
        self.assertEqual(snapshot["runs"][0]["errors"], ["Нет ответа от источника"])
        self.clock.return_value += 2 * HOUR
        self.assertTrue(self.db.read()["markets"][1]["quote"]["stale"])

    def test_reference_snapshot_is_never_live(self):
        historic = quote(snapshot=True, unit="APY", days=30)
        db = store.Database(self.path, [market(quote=historic)])
        self.assertTrue(db.read()["markets"][0]["quote"]["stale"])
        self.assertNotIn("stale", historic)
        self.assertFalse(db.history("alpha"))
        db.record({"alpha": quote(unit="APR")}, [])
        self.assertFalse(db.read()["markets"][0]["quote"]["stale"])
        self.assertEqual(len(db.history("alpha")), 1)

    def test_operational_status_beats_personal_score(self):
        for status, amount, frozen, fresh, result in [
            ("watch", 0, False, True, "check"),
            ("paused", 100, False, True, "paused"),
            ("watch", 100, True, True, "paused"),
            ("check", 100, False, True, "watch"),
            ("check", 100, False, False, "check"),
            ("watch", None, False, True, "watch"),
        ]:
            with self.subTest(status=status, amount=amount, frozen=frozen, fresh=fresh):
                out = store.decorate(
                    market(status=status),
                    quote(available=amount, frozen=frozen),
                    {"score": 9.9},
                    fresh,
                )
                self.assertEqual(out["status"], result)
                self.assertEqual(out["blocked"], result != "watch")

    def test_bonus_expiration_and_eligibility_are_specific_to_campaign(self):
        q = quote(conditional=True, bonusEnd=store.iso(NOW + HOUR))
        pending = store.decorate(market(), q, {}, True)["quote"]
        self.assertEqual((pending["rate"], pending["possible"]), (4, 5))
        note = {"eligible": True, "campaign": pending["campaign"]}
        approved = store.decorate(market(), q, note, True)["quote"]
        self.assertTrue(approved["confirmed"])
        self.assertEqual(approved["rate"], 5)
        changed = store.decorate(market(), dict(q, reward="SECOND"), note, True)["quote"]
        self.assertEqual(changed["rate"], 4)
        self.assertFalse(changed["confirmed"])
        self.clock.return_value += HOUR
        ended = store.decorate(market(), q, note, True)["quote"]
        self.assertTrue(ended["expired"])
        self.assertEqual((ended["rate"], ended["bonus"]), (4, 0))
        self.assertEqual(q["bonus"], 1)

    def test_custom_aging_and_expiration(self):
        self.db.save(0, dict(store.empty(), custom=[custom()]))
        manual = self.db.read()["markets"][-1]
        self.assertTrue(manual["manual"])
        self.assertFalse(manual["quote"]["stale"])
        self.assertEqual(manual["quote"]["rate"], 6.5)
        self.clock.return_value += 2 * HOUR
        after_end = self.db.read()["markets"][-1]["quote"]
        self.assertFalse(after_end["stale"])
        self.assertEqual(after_end["rate"], 4)
        self.clock.return_value += 24 * HOUR
        self.assertTrue(self.db.read()["markets"][-1]["quote"]["stale"])

    def test_json_backup_restore_and_non_destructive_history_merge(self):
        prefs = dict(store.empty(), entries=[operation()], stars=["alpha"], auto=False)
        self.db.save(0, prefs)
        older = store.iso(NOW - 2 * HOUR)
        self.db.record({"alpha": quote(rate=2, at=older)}, [])
        self.db.record({"alpha": quote(rate=4)}, [])
        exported = json.loads(store.encode(self.db.backup()))
        self.assertEqual(exported["format"], "erebor-1")
        self.assertEqual(len(exported["history"]), 2)
        restored = store.Database(self.path.with_name("restored.sqlite3"), self.items)
        restored.record({"alpha": quote(rate=6)}, [])
        restored.save(0, exported["state"], exported["history"])
        self.assertEqual(restored.preferences(), (1, prefs))
        self.assertEqual([x["rate"] for x in restored.history("alpha")], [2, 6])
        self.assertEqual(restored.read()["markets"][0]["quote"]["rate"], 6)

    def test_bad_history_rejects_entire_restore(self):
        valid = ["alpha", NOW - HOUR, 5, "APR", 3, 2, 100]
        for idx, bad in [
            (0, ""),
            (1, NOW + HOUR),
            (2, True),
            (3, "APR%"),
            (4, []),
            (5, "2"),
            (6, float("nan")),
        ]:
            malformed = valid.copy()
            malformed[idx] = bad
            with self.subTest(idx=idx), self.assertRaises(ValueError):
                self.db.save(0, dict(store.empty(), auto=False), [valid, malformed])
        self.assertEqual(self.db.preferences(), (0, store.empty()))
        self.assertFalse(self.db.history("alpha"))

    def test_restore_replays_by_date_and_rejects_inconsistent_book(self):
        first = operation(date="2025-01-02")
        take = operation(id="w", kind="withdraw")
        buy = operation(
            id="w", kind="transfer", to=dict(position(), id="beta"), received=1, toPrice=1
        )
        for invalid in [
            [first, take],
            [first, dict(take, date=first["date"], qty=10.0000000001)],
            [dict(take, kind="mark")],
            [dict(take, kind="rate", apr=5, qty=0)],
            [first, operation(id="w", pos=dict(position(), chain="Other"))],
            [first, operation(id="w", pos=dict(position(), asset="USDT"))],
            [dict(first, pos=dict(position(), market=" "))],
            [dict(first, qty=1e-11)],
            [dict(first, date="20250101")],
            [dict(first, date="2100-01-01")],
            [dict(first, note="x" * 201)],
            [operation(), dict(buy, received=1e-11)],
            [operation(), buy, operation(id="debit", kind="fee", qty=0.1)],
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.db.save(0, dict(store.empty(), entries=invalid), [])
        self.assertEqual(self.db.preferences(), (0, store.empty()))

    def test_full_replay_rounding_and_transfers(self):
        dest = dict(position(), id="dest", kind="wallet")
        rows = [
            operation(qty=0.1),
            operation(id="m2", kind="reward", qty=0.2),
            operation(id="m3", kind="rate", qty=0, apr=5),
            operation(id="m4", kind="transfer", qty=0.3, received=0.29, toPrice=1, to=dest),
            operation(id="m5", kind="fee", qty=0.01, pos=dest),
            operation(id="m6", kind="mark", qty=0.25, pos=dest),
            operation(id="m7", kind="withdraw", qty=0.25, pos=dest),
        ]
        self.db.save(0, dict(store.empty(), entries=rows), [])
        self.assertEqual(self.db.backup()["state"]["entries"], rows)
        backwards = [*rows, operation(id="m8", kind="fee", qty=1e-10, pos=dest)]
        with self.assertRaises(ValueError):
            self.db.save(1, dict(store.empty(), entries=backwards))
        self.assertEqual(self.db.preferences()[0], 1)

    def test_backwards_clock_stales_future_quote(self):
        self.db.record({"alpha": quote()}, [])
        self.clock.return_value -= 7200
        self.assertTrue(self.db.read()["markets"][0]["quote"]["stale"])
