"""Exercise clock changes, failing feeds and private CLI setup without network I/O."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import app

NOW = 1_798_000_000
SECRET = "123456:" + "a" * 35
CHAT = "345678"


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            {
                "EREBOR_DATA_DIR": tmp.name,
                "EREBOR_TELEGRAM_TOKEN": "",
                "EREBOR_TELEGRAM_CHAT_ID": "",
                "DEFILLAMA_API_KEY": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.sample = dict(app.defi.catalog()[0], id="one")
        self.db = app.Database(self.root / "test.sqlite", [self.sample])
        clock = patch.object(app.time, "time", return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.monitor = app.Monitor(self.db)
        block = patch.object(app.tg, "send", return_value=False)
        self.fake = block.start()
        self.addCleanup(block.stop)

    def test_manual_update_keeps_next_hour_and_no_concurrent_runs(self):
        m = self.monitor
        with patch.object(app.threading, "Thread") as thread:
            m.tick()
            self.assertEqual(m.next_check, NOW + 3600)
            self.assertTrue(m.running)
            self.clock.return_value += 45
            self.assertFalse(m.start())
            m.tick()
            self.assertEqual(thread.call_count, 1)
            m.running = False
            self.assertTrue(m.start())
            self.assertEqual(m.next_check, NOW + 3600)
            m.running = False
            self.clock.return_value += 29
            self.assertFalse(m.start())
            self.clock.return_value = NOW + 3599
            m.tick()
            self.assertFalse(m.running)
            self.clock.return_value += 1
            m.tick()
            self.assertEqual(thread.return_value.start.call_count, 3)
            self.assertEqual(m.next_check, NOW + 7200)
            m.running = False
            self.clock.return_value += 5 * 3600
            m.tick()
            self.assertEqual(thread.call_count, 4)
            self.assertEqual(m.next_check, self.clock.return_value + 3600)

    def test_disabled_auto_allows_manual_checks(self):
        m = self.monitor
        rev, state = self.db.preferences()
        self.db.save(rev, dict(state, auto=False))
        with patch.object(app.threading, "Thread") as thread:
            m.tick()
            self.clock.return_value += 10 * 3600
            m.tick()
            thread.assert_not_called()
            self.assertTrue(m.start())
            thread.assert_called_once()

    def test_backward_clock_correction_does_not_leave_future_refresh(self):
        m = self.monitor
        with patch.object(app.threading, "Thread") as thread:
            m.tick()
            m.running = False
            self.clock.return_value -= 7200
            m.tick()
            self.assertEqual(thread.call_count, 2)
            self.assertEqual(m.next_check, self.clock.return_value + 3600)

    def test_thread_creation_failure_does_not_lock_updates(self):
        m = self.monitor
        with patch.object(app.threading, "Thread") as thread:
            thread.return_value.start.side_effect = [RuntimeError("connection failed"), None]
            with self.assertRaises(RuntimeError):
                m.tick()
            self.assertFalse(m.running)
            self.clock.return_value += 31
            m.tick()
            self.assertTrue(m.running)

    def test_scheduler_recovers_from_local_lock(self):
        m = self.monitor
        ticks = [OSError(SECRET), None]
        calls = []

        def wait(seconds):
            calls.append(seconds)
            if len(calls) == 2:
                m.stop.set()

        with (
            patch.object(m, "tick", side_effect=ticks) as tick,
            patch.object(m.stop, "wait", side_effect=wait),
        ):
            m.schedule()
        self.assertEqual(tick.call_count, 2)
        self.assertIn("OSError", m.status()["lastError"])
        self.assertNotIn(SECRET, str(m.status()))

    def test_partial_failures_keep_valid_markets_and_omit_secrets(self):
        m = self.monitor
        q = dict(source="Example", at=app.iso(NOW), rate=3, unit="APR", available=42)
        with (
            patch.object(app.defi, "refresh", return_value=({"one": q}, ["Warning"])),
            patch.object(app.exchanges, "refresh", side_effect=ValueError(SECRET)),
            patch.object(app.pegs, "refresh", return_value={}),
            redirect_stdout(io.StringIO()) as log,
        ):
            m.refresh()
        data = self.db.read()
        self.assertEqual(data["markets"][0]["quote"]["rate"], 3)
        self.assertFalse(data["markets"][0]["quote"]["stale"])
        self.assertEqual(len(data["runs"][0]["errors"]), 3)
        self.assertNotIn(SECRET, str(data) + log.getvalue())
        self.assertEqual(data["lastSuccess"], app.iso(NOW))
        self.clock.return_value += 60
        with (
            patch.object(app.defi, "refresh", side_effect=TimeoutError()),
            patch.object(app.exchanges, "refresh", return_value=({}, [])),
            patch.object(app.pegs, "refresh", side_effect=ValueError()),
            redirect_stdout(io.StringIO()),
        ):
            m.refresh()
        data = self.db.read()
        self.assertTrue(data["markets"][0]["quote"]["stale"])
        self.assertEqual(data["lastSuccess"], app.iso(NOW))
        self.assertEqual(data["runs"][0]["count"], 0)

    def test_storage_failure_unblocks_manual_updates_and_redacts_errors(self):
        m = self.monitor
        m.running = True
        with (
            patch.object(app.defi, "refresh", return_value=({}, [])),
            patch.object(app.exchanges, "refresh", return_value=({}, [])),
            patch.object(app.pegs, "refresh", return_value={}),
            patch.object(self.db, "record", side_effect=OSError(SECRET)),
            redirect_stderr(io.StringIO()) as log,
        ):
            m.refresh()
        self.assertFalse(m.running)
        self.assertNotIn(SECRET, str(m.status()) + log.getvalue())
        self.assertIn("OSError", m.last_error)

    def test_missing_offline_and_rate_limited_private_tests(self):
        m = self.monitor
        self.assertFalse(m.set_delivery(True))
        self.assertEqual(m.test_delivery("ru"), "missing")
        app.tg.store_credentials(self.root, SECRET, CHAT)
        m.offline = True
        self.assertFalse(m.set_delivery(True))
        self.assertEqual(m.test_delivery("en"), "offline")
        self.assertFalse(m.start())
        with patch.object(app.defi, "refresh") as fetch:
            m.refresh()
            m.tick()
            m.deliver()
            fetch.assert_not_called()
        self.fake.assert_not_called()
        m.offline = False
        self.fake.side_effect = [True, False]
        with patch.object(app.time, "monotonic", return_value=300) as stamp:
            self.assertEqual(m.test_delivery("en"), "sent")
            self.assertIn("Test notification", self.fake.call_args.args[1])
            stamp.return_value += 29
            self.assertEqual(m.test_delivery("ru"), "wait")
            stamp.return_value += 1
            self.assertEqual(m.test_delivery("ru"), "failed")
            self.assertIn("Проверка", self.fake.call_args.args[1])
        self.assertEqual(self.fake.call_count, 2)
        self.assertFalse(self.db.read()["notifications"]["enabled"])
        self.assertTrue(m.set_delivery(True))
        self.assertTrue(m.set_delivery(False))
        self.assertNotIn(SECRET, str(m.status()) + str(self.db.backup()))

    def test_chart_outage_retains_cache_and_private_key_is_not_returned(self):
        m = self.monitor
        pool = self.sample["poolId"]
        m.cache[pool] = (NOW - 3700, [{"rate": 3}])
        with (
            patch.dict(os.environ, {"DEFILLAMA_API_KEY": SECRET}),
            patch.object(app.defi, "_fetch", side_effect=RuntimeError(SECRET)) as fetch,
        ):
            result = m.chart("one")
            self.assertEqual(result["remote"], [{"rate": 3}])
            self.assertTrue(result["warning"])
            self.assertNotIn(SECRET, str(result))
            self.assertIn("pro-api.llama.fi", fetch.call_args.args[0])
            m.by_id["one"]["localHistoryOnly"] = True
            self.assertEqual(m.chart("one")["remote"], [])
            fetch.assert_called_once()

    def setup_cli(self, token=SECRET, chat=CHAT, replace="n", tty=True):
        terminal = Mock()
        terminal.isatty.return_value = tty
        with (
            patch.object(sys, "argv", ["app.py", "--setup-telegram"]),
            patch.object(sys, "stdin", terminal),
            patch("builtins.input", return_value=replace),
            patch("getpass.getpass", side_effect=[token, chat]),
            redirect_stdout(io.StringIO()) as log,
        ):
            app.main()
        self.assertNotIn(SECRET, log.getvalue())
        self.fake.assert_not_called()

    def test_cli_setup_requires_private_terminal_and_valid_input(self):
        with self.assertRaises(SystemExit):
            self.setup_cli(tty=False)
        with self.assertRaises(SystemExit):
            self.setup_cli(chat="-456")
        self.assertIsNone(app.tg.credentials(self.root))

    def test_cli_setup_and_replacement_require_opt_in(self):
        self.setup_cli()
        self.assertEqual(app.tg.credentials(self.root), (SECRET, CHAT))
        db = app.Database(
            self.root / "erebor.sqlite3", app.defi.catalog() + app.exchanges.catalog()
        )
        db.delivery_enabled(True, app.tg.destination((SECRET, CHAT)))
        self.setup_cli(chat="4567")
        self.assertEqual(app.tg.credentials(self.root), (SECRET, CHAT))
        self.assertTrue(db.read()["notifications"]["enabled"])
        self.setup_cli(chat="4567", replace="y")
        self.assertEqual(app.tg.credentials(self.root), (SECRET, "4567"))
        self.assertFalse(db.read()["notifications"]["enabled"])
        self.assertNotIn(SECRET, str(db.backup()))

    def test_cli_server_shutdown_and_port_conflict(self):
        with (
            patch.object(sys, "argv", ["app.py", "--offline", "--no-browser"]),
            patch.object(app, "server_for") as create,
            patch.object(app.threading, "Thread") as thread,
            patch.object(app.webbrowser, "open") as launch,
            redirect_stdout(io.StringIO()),
        ):
            create.return_value.host = "127.0.0.1:8791"
            create.return_value.serve_forever.side_effect = KeyboardInterrupt
            app.main()
            self.assertTrue(create.call_args.args[0].stop.is_set())
            create.return_value.server_close.assert_called_once()
            thread.return_value.start.assert_called_once()
            launch.assert_not_called()
            create.side_effect = OSError()
            with self.assertRaisesRegex(SystemExit, "8792"):
                app.main()

    def test_cli_optional_chat_pairing(self):
        with (
            patch.object(app.tg, "discover_private_chat", side_effect=[None, CHAT]) as lookup,
            patch.object(app.secrets, "token_hex", return_value="a" * 32),
        ):
            with self.assertRaises(SystemExit):
                self.setup_cli(chat="")
            self.assertIsNone(app.tg.credentials(self.root))
            self.setup_cli(chat="")
            lookup.assert_called_with(SECRET, "a" * 32, NOW)
        self.assertEqual(app.tg.credentials(self.root), (SECRET, CHAT))
        self.fake.assert_not_called()

    def test_cli_never_queries_telegram_in_offline_mode(self):
        tty = Mock()
        tty.isatty.return_value = True
        with (
            patch.object(sys, "argv", ["app.py", "--offline", "--setup-telegram"]),
            patch.object(sys, "stdin", tty),
            patch("getpass.getpass", side_effect=[SECRET, ""]),
            patch.object(app.tg, "discover_private_chat") as lookup,
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(SystemExit, "Offline"):
                app.main()
        lookup.assert_not_called()
        self.assertIsNone(app.tg.credentials(self.root))

    def test_pairing_only_accepts_the_unique_private_sender_for_a_live_code(self):
        token = "c" * 32
        user = {"id": int(CHAT), "is_bot": False}
        chat = {"id": int(CHAT), "type": "private"}
        command = {"from": user, "chat": chat, "text": "/start " + token, "date": NOW}
        with patch.object(app.tg, "build_opener") as build:
            request = build.return_value.open
            reply = request.return_value.__enter__.return_value

            def lookup(*rows):
                import json

                reply.read.return_value = json.dumps(
                    {"ok": True, "result": [{"message": row} for row in rows]}
                ).encode()
                return app.tg.discover_private_chat(SECRET, token, NOW - 10)

            for edit in [
                {"text": "/start"},
                {"date": NOW - 600},
                {"from": dict(user, is_bot=True)},
                {"from": dict(user, id=78)},
                {"chat": dict(chat, type="group")},
                {"via_bot": user},
                {"forward_origin": {"type": "user"}},
            ]:
                with self.subTest(edit=edit):
                    self.assertIsNone(lookup(dict(command, **edit)))
            self.assertEqual(lookup(command), CHAT)
            self.assertTrue(request.call_args.args[0].full_url.endswith("/getUpdates"))
            self.assertNotIn(b"offset", request.call_args.args[0].data)
            other = {**command, "chat": dict(chat, id=17), "from": dict(user, id=17)}
            self.assertIsNone(lookup(other, command))
            self.clock.return_value += 600
            self.assertIsNone(lookup(command))
            request.side_effect = OSError(SECRET)
            self.assertIsNone(lookup(command))
        self.fake.assert_not_called()
