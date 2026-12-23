"""End-to-end checks on a temporary localhost instance, no external traffic."""

import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import app
import storage


class ServerChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.market = app.defi.catalog()[0]
        db = app.Database(Path(tmp.name) / "temporary.sqlite", [self.market])
        self.monitor = app.Monitor(db, offline=True)
        self.server = app.server_for(self.monitor, 0)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None, **headers):
        headers.setdefault("X-Erebor", self.monitor.token)
        headers.setdefault("Content-Type", "application/json")
        conn = HTTPConnection(self.server.host, timeout=4)
        conn.request(
            "POST" if body is not None else "GET", path, body and json.dumps(body), headers
        )
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, json.loads(
            data
        ) if r.headers.get_content_type() == "application/json" else data

    def test_session_and_private_files(self):
        self.assertIn(self.monitor.token.encode(), self.call("/")[1])
        self.assertEqual(self.call("/api/state", **{"X-Erebor": ""})[0], 403)
        self.assertEqual(self.call("/api/backup", Origin="https://example.org")[0], 403)
        self.assertEqual(self.call("/", Host="example.net")[0], 403)
        self.assertEqual(self.call("/../app.py")[0], 404)
        self.assertEqual(self.call("/erebor.sqlite3")[0], 404)

    def test_offline(self):
        self.assertFalse(self.call("/api/refresh", {"all": True})[1]["started"])
        with patch.object(app.defi, "_fetch", side_effect=AssertionError()) as fetch:
            self.assertEqual(self.call("/api/chart/" + self.market["id"])[1]["remote"], [])
            self.assertEqual(self.call("/api/chart/unlisted")[0], 400)
            fetch.assert_not_called()

    def test_persist_and_conflict(self):
        state = self.call("/api/state")[1]["state"]
        state["hidden"] = [self.market["id"]]
        args = {"rev": 0, "state": state}
        self.assertEqual(self.call("/api/save", args), (200, {"rev": 1}))
        self.assertEqual(self.call("/api/save", args)[0], 409)
        backup = self.call("/api/backup")[1]
        self.assertEqual(backup["state"], state)
        self.assertNotIn(self.monitor.token, json.dumps(backup))
        self.assertEqual(self.call("/api/restore", dict(backup, rev=1))[0], 200)
        self.assertEqual(self.call("/api/restore", dict(backup, rev=2, format="other"))[0], 400)
        self.assertEqual(self.call("/api/state")[1]["rev"], 2)

    def test_dynamic_rating(self):
        q = dict(rate=3, unit="APR", at=storage.iso(), available=1, volume=1000)
        m = self.market
        self.assertEqual(storage.decorate(m, q, {}, True)["score"], round(m["score"] - 0.5, 1))
        self.assertEqual(storage.decorate(m, q, {}, False)["score"], m["score"])
        q["available"] = 0
        self.assertLess(storage.decorate(m, q, {}, True)["score"], 6)
        q["available"] = 500
        self.assertEqual(storage.decorate(m, q, {}, True)["score"], m["score"])

    def test_chart_cache_and_age(self):
        self.monitor.offline = False
        recent = [
            {"timestamp": storage.iso(), "apy": 7},
            {"timestamp": "2000-01-01T00:00:00Z", "apy": 9},
        ]
        with patch.object(app.defi, "_fetch", return_value=recent) as fetch:
            path = "/api/chart/" + self.market["id"]
            self.assertEqual(len(self.call(path)[1]["remote"]), 1)
            self.assertEqual(self.call(path)[1]["remote"][0]["rate"], 7)
            self.assertEqual(fetch.call_count, 1)
