"""Targeted retries on a real temporary SQLite database, with external feeds stubbed."""

import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import app

NOW = 1_798_000_000


def quote(rate=2.5, **changes):
    return {"rate": rate, "unit": "APR", "at": app.iso(), "source": "Fixture", **changes}


class TargetedRetry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.clock = self.stub(app.time, "time", return_value=NOW)
        self.defi = self.stub(app.defi, "refresh", return_value=({}, []))
        self.cex = self.stub(app.exchanges, "refresh", return_value=({}, []))
        self.pegs = self.stub(app.pegs, "refresh", return_value={})
        self.stub(app.tg, "credentials", return_value=None)
        defi = dict(app.defi.catalog()[0], id="pool", quote=None)
        cex = next(m for m in app.exchanges.catalog() if m.get("liveSource"))
        rows = [
            defi,
            dict(defi, id="healthy"),
            dict(cex, id="earn", quote=None),
            dict(cex, id="manual-exchange", liveSource=None, quote=None),
        ]
        self.db = app.Database(Path(tmp.name) / "test.sqlite", rows)
        self.monitor = app.Monitor(self.db)
        self.prices = app.pegs.parse({"usd-coin": {"usd": 0.9995, "last_updated_at": NOW}}, NOW)

    def stub(self, obj, name, **kwargs):
        mock = patch.object(obj, name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def test_discoveries_are_transient_and_excluded_from_market_state(self):
        candidate = dict(
            protocol="Fluid",
            chain="Base",
            receiptAddress="0x" + "a" * 40,
            asset="GHO",
            rate=2.14,
            unit="APR",
            at=app.iso(NOW),
            conditional=False,
            bonusEnd=app.iso(NOW + 300),
        )

        def protocols(inventory):
            inventory["candidates"] = [candidate]
            return {}, []

        def venues(inventory, scan):
            self.assertTrue(scan)
            inventory["candidates"] = [
                dict(venue="Kraken", asset="USDC", rate=2, unit="APY", coverage="conditional")
            ]
            return {}, []

        self.defi.side_effect = protocols
        self.cex.side_effect = venues
        self.monitor.refresh()
        self.assertEqual(["GHO", "USDC"], [x["asset"] for x in self.monitor.new_offers()])
        self.assertTrue(self.monitor.new_offers()[1]["conditional"])
        self.assertEqual(4, len(self.db.read()["markets"]))
        self.assertEqual(0, self.db.read()["runs"][0]["count"])
        self.assertEqual({"pool", "healthy", "earn"}, self.db.retry_ids())
        self.defi.side_effect = None
        self.monitor.refresh(only={"pool"})
        self.assertEqual(2, len(self.monitor.new_offers()))
        self.clock.return_value = NOW + 300
        self.assertEqual(["USDC"], [x["asset"] for x in self.monitor.new_offers()])
        self.clock.return_value = NOW + 5400
        self.assertEqual([], self.monitor.new_offers())

    def test_selection_uses_freshness_and_verification_not_nonzero_rate(self):
        self.assertEqual(self.db.retry_ids(), {"pool", "healthy", "earn"})
        self.db.record({"healthy": quote(0), "earn": quote(conditional=True)}, [])
        for changes in (
            {"snapshot": True},
            {"at": app.iso(NOW - 5401)},
            {"bonusEnd": app.iso(NOW - 1), "base": None},
            {"bonusUnverified": True},
            {"vaultRewardUnverified": True},
            {"statusUnverified": True},
            {"coverage": "base_only"},
            {"crossCheck": "conflict"},
            {"campaignScan": "partial"},
        ):
            with self.subTest(changes=changes):
                self.db.record({"pool": quote(**changes)}, [], only={"pool"})
                self.assertEqual(self.db.retry_ids(), {"pool"})
        self.db.record({"pool": quote(campaignScan="complete")}, [], only={"pool"})
        self.assertEqual(self.db.retry_ids(), set())

    def test_manual_entries_are_never_targets_even_when_stale(self):
        rev, state = self.db.preferences()
        state["custom"] = [
            dict(
                id="user-lend",
                kind="defi",
                asset="USDC",
                chain="Sui",
                protocol="Personal",
                market="Deposit",
                url="https://example.org/deposit",
                rate=3,
                score=6,
                limit="",
                term=0,
                at=app.iso(NOW - 86401),
            )
        ]
        self.db.save(rev, state)
        self.db.record({mid: quote() for mid in ("pool", "healthy", "earn")}, [])
        self.assertTrue(self.db.read()["markets"][-1]["quote"]["stale"])
        self.assertFalse(self.monitor.start(retry=True))
        self.assertEqual(self.db.retry_ids(), set())
        self.assertFalse(self.monitor.running)
        self.assertEqual(self.monitor.last_start, 0)

    def test_failed_cex_retry_preserves_previous_quote_other_markets_and_prices(self):
        self.db.record(
            {"pool": quote(), "healthy": quote(), "earn": quote(3, coverage="base_only")},
            [],
            self.prices,
        )
        before = self.db.read()
        previous = self.db.history("earn")
        self.clock.return_value += 40
        self.cex.side_effect = TimeoutError("private details")
        self.monitor.refresh(self.db.retry_ids())
        self.cex.assert_called_once_with(scan=True, only={"earn"})
        self.defi.assert_not_called()
        self.pegs.assert_not_called()
        after = self.db.read()
        self.assertEqual(after["markets"][:2], before["markets"][:2])
        self.assertEqual(after["prices"], before["prices"])
        self.assertFalse(after["prices"]["USDC"]["stale"])
        self.assertEqual(after["lastSuccess"], before["lastSuccess"])
        self.assertEqual(self.db.history("earn"), previous)
        self.assertEqual(
            after["markets"][2]["quote"], dict(before["markets"][2]["quote"], stale=True)
        )
        self.assertEqual(self.db.retry_ids(), {"earn"})
        self.assertEqual(after["runs"][0]["count"], 0)
        self.assertIn("TimeoutError", str(after["runs"][0]["errors"]))
        self.assertNotIn("private details", str(after))

    def test_retry_does_not_replace_an_hourly_check_that_is_already_due(self):
        self.monitor.next_check = NOW - 5
        with patch.object(app.threading, "Thread") as thread:
            self.assertTrue(self.monitor.start(retry=True))
            self.assertEqual(self.monitor.next_check, NOW - 5)
            self.monitor.running = False
            self.clock.return_value += 30
            self.monitor.tick()
            self.assertEqual(thread.call_count, 2)
            self.assertEqual(thread.call_args.kwargs["args"], (None,))
            self.assertEqual(self.monitor.next_check, NOW + 30 + app.HOUR)

    def test_failed_worker_start_does_not_shift_schedule_or_consume_cooldown(self):
        self.monitor.next_check = NOW + 1200
        self.monitor.last_start = NOW - 45
        with patch.object(app.threading, "Thread") as thread:
            thread.return_value.start.side_effect = RuntimeError("no worker")
            with self.assertRaises(RuntimeError):
                self.monitor.start(retry=True)
        self.assertFalse(self.monitor.running)
        self.assertEqual(self.monitor.next_check, NOW + 1200)
        self.assertEqual(self.monitor.last_start, NOW - 45)

    def test_post_retries_failed_and_partial_only_and_ignores_unrelated_results(self):
        self.db.record({"earn": quote(1)}, [])
        self.clock.return_value += 60
        self.db.record(
            {"healthy": quote(), "pool": quote(bonusUnverified=True)},
            ["Fixture · unavailable"],
            self.prices,
        )
        before = self.db.read()
        self.assertTrue(before["markets"][2]["quote"]["stale"])
        healthy_history = self.db.history("healthy")
        self.clock.return_value += 60
        self.monitor.next_check = NOW + app.HOUR
        # A provider may send extra products. Neither those nor client IDs may expand the retry.
        self.defi.return_value = ({"pool": quote(4), "healthy": quote(99)}, [])
        self.cex.return_value = ({"earn": quote(5), "manual-exchange": quote(99)}, [])
        done = threading.Event()
        refresh = self.monitor.refresh

        def run(only=None):
            try:
                refresh(only)
            finally:
                done.set()

        self.stub(self.monitor, "refresh", side_effect=run)
        server = app.server_for(self.monitor, 0)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.shutdown)

        def post(body, expected=200):
            headers = {"X-Erebor": self.monitor.token, "Content-Type": "application/json"}
            with closing(HTTPConnection(server.host, timeout=4)) as conn:
                conn.request("POST", "/api/refresh", json.dumps(body), headers)
                response = conn.getresponse()
                self.assertEqual(response.status, expected)
                return json.loads(response.read())

        for bad in ("true", 1, None, ["pool"]):
            post({"retry": bad}, 400)
        self.monitor.refresh.assert_not_called()
        result = post({"retry": True, "only": ["healthy", "manual-exchange"]})
        self.assertTrue(result["started"])
        self.assertEqual(result["next"], app.iso(NOW + app.HOUR))
        self.assertTrue(done.wait(5))
        self.assertFalse(self.monitor.running)
        self.assertFalse(self.monitor.last_error)
        targets = {"pool", "earn"}
        self.defi.assert_called_once_with(only=targets)
        self.cex.assert_called_once_with(scan=True, only=targets)
        self.pegs.assert_not_called()
        after = self.db.read()
        self.assertEqual(after["runs"][0]["count"], 2)
        self.assertEqual(after["prices"], before["prices"])
        self.assertEqual(after["markets"][1], before["markets"][1])
        self.assertEqual(self.db.history("healthy"), healthy_history)
        self.assertIsNone(after["markets"][3]["quote"])
        self.assertEqual([after["markets"][i]["quote"]["rate"] for i in (0, 2)], [4, 5])
        self.assertEqual(self.db.retry_ids(), set())
        self.clock.return_value += 31
        self.assertFalse(post({"retry": True})["started"])
        self.monitor.refresh.assert_called_once()


if __name__ == "__main__":
    unittest.main()
