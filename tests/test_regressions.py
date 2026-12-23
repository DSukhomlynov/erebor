"""Exercise the watch pipeline across checks, without a real bot or any network."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import app
import pegs
import storage
import watch

BASE = int(datetime(2026, 12, 20, 12, tzinfo=timezone.utc).timestamp())


class WatchLifecycleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        sample = {
            "id": "sample",
            "score": 8,
            "market": "Example pool",
            "asset": "USDC",
            "protocol": "Example",
            "chain": "Test",
            "kind": "defi",
            "term": 0,
            "status": "watch",
        }
        other = dict(sample, id="other", asset="USDT")
        self.db = storage.Database(Path(folder.name) / "test.sqlite", [sample, other])
        clock = patch.object(time, "time", return_value=BASE)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        env = patch.dict(
            os.environ,
            {
                "EREBOR_TELEGRAM_TOKEN": "123456:" + "x" * 32,
                "EREBOR_TELEGRAM_CHAT_ID": "10101",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        sender = patch.object(app.tg, "send", return_value=True)
        self.send = sender.start()
        self.addCleanup(sender.stop)
        self.monitor = app.Monitor(self.db)
        self.assertTrue(self.monitor.set_delivery(True))
        prefs = storage.empty()
        prefs["stars"] = ["sample"]
        hour = datetime.fromtimestamp(BASE, watch.KYIV).hour
        prefs["alerts"].update(
            quiet=True,
            quietStart=hour,
            quietEnd=hour + 1,
            language="en",
            movement=False,
            bonuses=False,
        )
        self.db.save(0, prefs)

    def observe(self, offset, rate=4, available=1000, spot=1, **quote):
        now = BASE + offset
        self.clock.return_value = now
        quotes = {
            "sample": dict(
                rate=rate,
                source="Provider",
                unit="APR",
                at=storage.iso(now),
                available=available,
                volume=1500,
                **quote,
            )
        }
        prices = pegs.parse({"usd-coin": {"usd": spot, "last_updated_at": now}}, now)
        self.db.record(quotes, [], prices)
        self.monitor.deliver()
        if offset < 3600:
            self.send.assert_not_called()

    def events(self):
        return [row["event"]["code"] for row in self.db.read()["notifications"]["events"]]

    def test_restarting_with_another_chat_does_not_forward_queued_alerts(self):
        self.observe(0)
        self.observe(60, rate=6)
        self.assertIn("above", self.events())
        os.environ["EREBOR_TELEGRAM_CHAT_ID"] = "20202"
        self.monitor = app.Monitor(self.db)
        self.observe(3600, rate=6)
        self.send.assert_not_called()
        self.assertFalse(self.db.read()["notifications"]["enabled"])

    def test_same_private_destination_can_resume_after_restart(self):
        self.observe(0)
        self.observe(60, rate=6)
        self.monitor = app.Monitor(self.db)
        self.observe(3600, rate=6)
        self.send.assert_called_once()
        self.assertIn("6.00%", self.send.call_args.args[1])

    def test_sleeping_queue_cannot_promote_an_expired_bonus(self):
        self.observe(0)
        self.observe(60, rate=12, base=5.5, bonus=6.5, bonusEnd=storage.iso(BASE + 120))
        self.assertIn("above", self.events())
        self.observe(3600, rate=5.5)
        for call in self.send.call_args_list:
            self.assertNotIn("12.00%", call.args[1])
            self.assertIn("5.50%", call.args[1])

    def test_delayed_depth_warning_expires_when_liquidity_recovers(self):
        self.observe(0)
        self.observe(60, available=100)
        self.assertIn("depth", self.events())
        self.observe(3600, available=1000)
        self.send.assert_not_called()

    def test_same_depth_after_pc_sleep_does_not_log_a_second_downgrade(self):
        self.observe(0, available=10)
        self.observe(7200, available=10)
        history = self.db.rating_history("sample")
        self.assertEqual([(r["old"], r["new"]) for r in history], [(8, 7.5)])

    def test_recovery_after_pc_sleep_restores_the_last_observed_rating(self):
        self.observe(0, available=10)
        self.observe(7200, available=800)
        history = self.db.rating_history("sample")
        self.assertEqual([(r["old"], r["new"]) for r in history], [(7.5, 8), (8, 7.5)])

    def test_peg_warning_uses_the_updated_price_when_quiet_hours_end(self):
        self.observe(0)
        self.observe(60, spot=0.988)
        self.observe(3600, spot=0.85)
        self.send.assert_called_once()
        message = self.send.call_args.args[1]
        self.assertIn("0.85000 USD", message)
        self.assertNotIn("0.98800 USD", message)

    def test_local_digest_updates_dashboard_once_even_without_telegram(self):
        self.monitor.set_delivery(False)
        rev, prefs = self.db.preferences()
        hour = datetime.fromtimestamp(BASE, watch.KYIV).hour
        prefs["alerts"].update(daily=True, digestHour=hour + 1)
        self.db.save(rev, prefs)
        self.observe(0)
        previous = self.monitor.status()["notifyTick"]
        self.clock.return_value = BASE + 3600
        self.monitor.deliver()
        self.monitor.deliver()
        self.send.assert_not_called()
        self.assertEqual(self.events(), ["digest"])
        self.assertEqual(self.monitor.status()["notifyTick"], previous + 1)

    def test_exact_tenth_of_a_point_is_delivered_in_both_directions(self):
        rev, prefs = self.db.preferences()
        prefs["alerts"].update(movement=True, move=0.1)
        self.db.save(rev, prefs)
        self.observe(3600, rate=3.2)
        self.observe(3660, rate=3.3)
        self.observe(3720, rate=3.2)
        self.assertEqual(self.events(), ["fall", "rise"])
        self.assertEqual(self.send.call_count, 2)

    def test_editing_a_note_must_not_drop_a_pending_peg_warning(self):
        self.observe(0)
        self.observe(60, spot=0.975)
        rev, prefs = self.db.preferences()
        prefs["notes"]["sample"] = {"note": "Local note"}
        self.db.save(rev, prefs)
        self.observe(3600, spot=0.95)
        self.send.assert_called_once()
        message = self.send.call_args.args[1]
        self.assertIn("0.95000 USD", message)
        self.assertNotIn("Local note", message)

    def test_muting_the_last_market_cancels_its_pending_peg_warning(self):
        self.observe(0)
        self.observe(60, spot=0.975)
        rev, prefs = self.db.preferences()
        prefs["notes"]["sample"] = {"watch": False}
        self.db.save(rev, prefs)
        self.observe(3600, spot=0.95)
        self.send.assert_not_called()

    def test_unstarring_an_unrelated_market_preserves_the_peg_warning(self):
        rev, prefs = self.db.preferences()
        prefs["stars"].append("other")
        self.db.save(rev, prefs)
        self.observe(0)
        self.observe(60, spot=0.975)
        rev, prefs = self.db.preferences()
        prefs["stars"].remove("other")
        self.db.save(rev, prefs)
        self.observe(3600, spot=0.95)
        self.send.assert_called_once()
        self.assertIn("0.95000 USD", self.send.call_args.args[1])

    def test_price_outage_after_quiet_hours_keeps_unresolved_alert(self):
        self.observe(0)
        self.observe(60, spot=0.975)
        self.clock.return_value = BASE + 3600
        self.db.record({}, ["Price feed unavailable"], {})
        self.monitor.deliver()
        self.send.assert_not_called()
        self.assertEqual(self.db.read()["notifications"]["events"][0]["status"], "queued")
        self.observe(7200, spot=0.95)
        self.send.assert_called_once()
        self.assertIn("0.95000 USD", self.send.call_args.args[1])
