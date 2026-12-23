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

    def test_rejects_bad_request_shapes_before_modifying_preferences(self):
        for headers in (
            {"Content-Type": "text/plain"},
            {"Content-Length": "48000001"},
            {"Content-Length": "-1"},
            {"Content-Length": "NaN"},
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.call("/api/save", {"rev": 0}, **headers)[0], 400)
        self.assertEqual(self.call("/api/save", ["bad"])[0], 400)
        self.assertEqual(self.call("/api/restore", {"rev": 0, "history": "x"})[0], 400)
        self.assertEqual(self.call("/api/save", {"rev": 0}, **{"X-Erebor": "no"})[0], 403)
        self.assertEqual(self.call("/api/sync")[1]["offline"], True)
        self.assertEqual(self.call("/api/state")[1]["rev"], 0)

    def test_rating_log_and_local_db_error_response(self):
        ident = self.market["id"]
        self.assertEqual(self.call("/api/ratings/unlisted")[0], 400)
        self.assertEqual(self.call("/api/ratings/" + ident), (200, {"history": []}))
        state = self.call("/api/state")[1]["state"]
        state["notes"] = {ident: {"score": 6.3, "note": "local only"}}
        self.assertEqual(self.call("/api/save", dict(state=state, rev=0))[0], 200)
        log = self.call("/api/ratings/" + ident)[1]["history"]
        self.assertEqual(log[0]["new"], 6.3)
        self.assertNotIn("local only", str(log))
        with patch.object(self.monitor.db, "read", side_effect=OSError("private-path")):
            status, body = self.call("/api/state")
        self.assertEqual(status, 500)
        self.assertNotIn("private-path", str(body))

    def test_delivery_requires_explicit_session_and_private_config(self):
        with (
            patch.object(app.tg, "credentials", return_value=None),
            patch.object(app.tg, "send") as send,
        ):
            self.assertEqual(self.call("/api/telegram", {"on": True}), (200, {"ok": False}))
            self.assertEqual(
                self.call("/api/telegram/test", {"language": "en"})[1]["status"], "offline"
            )
            self.monitor.offline = False
            self.assertEqual(self.call("/api/telegram", {"on": True})[1], {"ok": False})
            self.assertEqual(self.call("/api/telegram", {"on": "false"})[0], 400)
            self.assertEqual(
                self.call("/api/telegram/test", {"language": "en"})[1]["status"], "missing"
            )
            self.assertEqual(self.call("/api/telegram", {"on": False})[1], {"ok": True})
            send.assert_not_called()

    def test_private_credentials_never_reach_the_browser_or_backup(self):
        secret = "234567:" + "f" * 36
        auth = (secret, "12345")
        self.monitor.offline = False
        with (
            patch.object(app.tg, "credentials", return_value=auth),
            patch.object(app.tg, "send", return_value=True) as send,
        ):
            self.assertEqual(
                self.call("/api/telegram", {"on": True}, Origin="https://example.org")[0], 403
            )
            self.assertEqual(self.call("/api/telegram", {"on": True})[1]["ok"], True)
            self.assertEqual(
                self.call("/api/telegram/test", {"language": "en"})[1]["status"], "sent"
            )
            self.assertEqual(
                self.call("/api/telegram/test", {"language": "en"})[1]["status"], "wait"
            )
            send.assert_called_once()
            for path in ["/api/state", "/api/sync", "/api/backup", "/telegram.json", "/"]:
                self.assertNotIn(secret, str(self.call(path)))
            backup = self.call("/api/backup")[1]
            self.assertEqual(self.call("/api/restore", dict(backup, rev=0))[0], 200)
            self.assertFalse(self.call("/api/state")[1]["notifications"]["enabled"])
