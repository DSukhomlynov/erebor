"""Deterministic tests of the notification state machine, no bot credentials."""

import copy
import io
import json
import math
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import defi
import exchanges
import pegs
import storage
import telegram_delivery as telegram
import watch

NOW = int(datetime(2026, 12, 20, 12, tzinfo=timezone.utc).timestamp())


def spot(at=NOW, price=1):
    return pegs.parse({"usd-coin": {"last_updated_at": at, "usd": price}}, at)


def quote(at=NOW, rate=4, **values):
    return {
        "rate": rate,
        "unit": "APR",
        "available": 120,
        "volume": 800,
        "at": storage.iso(at),
        "source": "Provider",
        **values,
    }


def market():
    return {
        "id": "one",
        "score": 8.1,
        "chain": "Base",
        "protocol": "Example",
        "market": "Main",
        "kind": "defi",
        "term": 0,
        "asset": "USDC",
        "status": "watch",
        "blocked": False,
        "quote": quote(),
    }


def preferences():
    state = storage.empty()
    state["stars"] = ["one"]
    state["alerts"]["quiet"] = False
    return state


class PriceTests(unittest.TestCase):
    def test_catalog_has_explicit_identifier_for_each_asset(self):
        currencies = {m["asset"] for m in defi.catalog() + exchanges.catalog()}
        self.assertEqual(currencies, set(pegs.IDS))
        self.assertEqual(len(pegs.IDS), len(set(pegs.IDS.values())))
        self.assertNotEqual(pegs.IDS["USDT"], pegs.IDS["USDT0"])
        self.assertEqual(pegs.IDS["USDS"], "usds")

    def test_currency_and_age_gates(self):
        result = pegs.parse(
            {
                "tether": {"usd": 0.978, "last_updated_at": NOW},
                "arq-usds": {"usd": 1, "last_updated_at": NOW},
                "usdt0": {"usd": 0.998, "last_updated_at": NOW - 3601},
                "euro-coin": {"usd": 1.1, "eur": 0.9998, "last_updated_at": NOW},
                "societe-generale-forge-eurcv": {"usd": 1.1, "last_updated_at": NOW},
                "usd-coin": {"usd": 1, "last_updated_at": NOW + 121},
            },
            NOW,
        )
        self.assertEqual(set(result), {"USDT", "EURC"})
        self.assertEqual(result["EURC"]["currency"], "EUR")
        self.assertEqual(result["EURC"]["deviation"], -0.02)
        self.assertEqual(result["USDT"]["deviation"], -2.2)

    def test_private_and_public_transports_close_failed_requests(self):
        for provider, call in [
            (pegs, pegs.refresh),
            (telegram, lambda: telegram.send(("12345:" + "x" * 35, "42"), "test")),
            (telegram, lambda: telegram.discover_private_chat("12345:" + "x" * 35, "a" * 32, NOW)),
        ]:
            body = io.BytesIO(b"private")
            with patch.object(provider, "build_opener") as opener:
                opener.return_value.open.side_effect = HTTPError(
                    "example", 401, "refused", {}, body
                )
                if provider is pegs:
                    with self.assertRaises(HTTPError):
                        call()
                else:
                    self.assertFalse(call())
            self.assertTrue(body.closed)
        self.assertIsNone(pegs._NoRedirect().redirect_request(None))
        with (
            patch.object(pegs, "build_opener") as opener,
            patch.object(pegs.time, "time", return_value=NOW),
        ):
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps(
                {"usd-coin": {"usd": 1, "last_updated_at": NOW}}
            ).encode()
            self.assertEqual(pegs.refresh(), spot())

    def test_malformed_data_cannot_trigger_alerts(self):
        with self.assertRaises(ValueError):
            pegs.parse([], NOW)
        for value in [math.nan, math.inf, None, "1", True, 0, -1, 9**201]:
            self.assertEqual(spot(price=value), {})
        self.assertEqual(pegs.parse({"usd-coin": []}, NOW), {})
        with patch("pegs.build_opener") as opener:
            reader = opener.return_value.open.return_value.__enter__.return_value
            reader.read.return_value = b"x" * 65537
            with self.assertRaises(ValueError):
                pegs.refresh()


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.market = market()
        self.state = preferences()
        self.prices = spot()
        self.obs = {}
        self.time = NOW

    def evaluate(self, rate=None, **values):
        if rate is not None:
            self.market["quote"]["rate"] = rate
        self.market["quote"].update(values)
        self.obs, events = watch.evaluate(
            [self.market], self.state, self.prices, self.obs, self.time
        )
        self.time += 30
        return [e["code"] for e in events]

    def test_above_threshold_then_manual_refresh_three_times(self):
        self.assertEqual(self.evaluate(4.99), [])
        self.assertEqual(self.evaluate(5), ["above"])
        for _ in range(3):
            self.assertEqual(self.evaluate(5), [])
        self.assertEqual(self.evaluate(4.9), ["below"])
        self.assertEqual(self.evaluate(5.1), ["above"])

    def test_unchanged_rule_and_moves(self):
        self.assertEqual(self.evaluate(5), [])
        self.assertEqual(self.evaluate(6.5), ["rise"])
        self.assertEqual(self.evaluate(5.4), ["fall"])
        self.state["alerts"]["apr"] = 9
        self.assertEqual(self.evaluate(9.1), [])
        self.assertEqual(self.evaluate(11, source="Other"), [])

    def test_ineligible_rates_dont_trigger(self):
        cases = [
            {"stale": True},
            {"snapshot": True},
            {"unit": "APY"},
            {"days": 30},
            {"indicative": True},
            {"conditional": True},
            {"available": None},
        ]
        for values in cases:
            with self.subTest(values=values):
                self.setUp()
                self.evaluate(4)
                self.assertEqual(self.evaluate(6, **values), [])
        for prop, val in [("score", 6), ("manual", True), ("term", 10), ("indicative", True)]:
            self.setUp()
            self.evaluate(4)
            self.market[prop] = val
            self.assertEqual(self.evaluate(7), [])

    def test_only_confirmed_apr_is_compared(self):
        self.evaluate(4)
        self.assertEqual(self.evaluate(4, possible=9, base=4, conditional=True, bonus=5), [])
        self.assertEqual(self.evaluate(5.1, possible=10.1, base=5.1), ["above"])
        self.market["kind"] = "cex"
        self.assertIsNone(watch.effective_rate(self.market, self.state["alerts"]))

    def test_stale_source_never_converted_to_zero_or_a_new_lead(self):
        self.evaluate(4)
        self.assertEqual(self.evaluate(4, stale=True), [])
        self.assertEqual(self.evaluate(9, stale=False), [])
        self.assertEqual(self.evaluate(9), [])
        self.time += 9000
        self.assertEqual(self.evaluate(3), [])

    def test_threshold_cannot_be_triggered_by_price_outage(self):
        self.evaluate(4)
        self.prices = {}
        self.assertEqual(self.evaluate(7), [])
        self.prices = spot()
        self.assertEqual(self.evaluate(7), [])

    def test_peg_hysteresis_across_price_outage(self):
        self.prices = spot(price=0.99)
        self.assertEqual(self.evaluate(4), ["depeg"])
        self.assertEqual(self.evaluate(8), [])
        self.prices = {}
        self.evaluate()
        self.prices = spot(price=0.975)
        self.assertEqual(self.evaluate(8), [])
        self.prices = spot(price=0.999)
        self.assertIn("peg_ok", self.evaluate(8))
        self.assertEqual(self.evaluate(8), [])

    def test_peg_is_a_single_signal_per_asset(self):
        other = dict(self.market, id="two")
        self.state["alerts"]["scope"] = "all"
        _, events = watch.evaluate([self.market, other], self.state, spot(price=0.95), {}, NOW)
        self.assertEqual([e["code"] for e in events], ["depeg"])

    def test_suppress_blocked_entry_and_send_risk_once(self):
        self.evaluate(4)
        self.market["blocked"] = True
        self.assertEqual(self.evaluate(8, available=0), ["blocked"])
        self.assertEqual(self.evaluate(8.1, available=0), [])
        self.assertEqual(self.evaluate(8.1, withdrawPaused=True), ["blocked"])

    def test_drop_measured_from_last_observation(self):
        self.evaluate(4)
        self.assertEqual(self.evaluate(4, available=90), ["depth"])
        self.assertEqual(self.evaluate(4, available=90), [])
        self.assertEqual(self.evaluate(4, available=None), [])
        self.assertEqual(self.evaluate(4, available=10), [])

    def test_expiring_bonus_and_final_cutoff_once(self):
        end = storage.iso(self.time + 120)
        self.assertEqual(self.evaluate(5, bonusEnd=end, bonus=1), ["expiry"])
        self.assertEqual(self.evaluate(5), [])
        self.time += 70
        self.assertEqual(self.evaluate(5, bonus=0, bonusEnd=None), ["expired"])
        self.assertEqual(self.evaluate(5), [])

    def test_apy_requires_opt_in_and_its_own_threshold(self):
        self.assertEqual(self.evaluate(3, unit="APY"), [])
        self.assertEqual(self.evaluate(6, unit="APY"), [])
        self.state["alerts"].update(apyEnabled=True, apy=8, movement=False)
        self.assertEqual(self.evaluate(4, unit="APY"), [])
        self.assertEqual(self.evaluate(5.5), [])
        self.assertEqual(self.evaluate(8), ["above"])
        self.assertEqual(self.evaluate(7.5), ["below"])
        self.assertEqual(self.evaluate(9, days=7), [])
        self.assertEqual(self.evaluate(4, days=0), [])
        self.assertEqual(self.evaluate(9, unit="APR"), [])
        self.assertEqual(self.evaluate(4, unit="APR"), ["below"])
        self.assertEqual(self.evaluate(10, unit="APY"), [])

    def test_apy_opt_in_preserves_ongoing_risks_and_apr_observations(self):
        self.prices = spot(price=0.95)
        self.market["blocked"] = True
        self.assertCountEqual(self.evaluate(4), ["depeg", "blocked"])
        self.state["alerts"].update(apyEnabled=True)
        self.assertEqual(self.evaluate(4), [])
        self.prices = spot()
        self.market["blocked"] = False
        self.state["alerts"].update(apy=8)
        self.assertCountEqual(self.evaluate(5.5), ["peg_ok", "above"])

    def test_digest_does_not_rank_different_units_against_each_other(self):
        self.state["alerts"].update(scope="all")
        items = [
            dict(market(), id=str(k), quote=quote(unit="APR" if k < 4 else "APY", rate=k))
            for k in range(8)
        ]
        result = watch.summary(items, self.state, spot())
        self.assertEqual([r["value"] for r in result["leads"]], [3, 2, 1])
        self.state["alerts"]["apyEnabled"] = True
        result = watch.summary(items, self.state, spot())
        self.assertEqual([r["value"] for r in result["leads"]], [3, 2, 1, 7, 6, 5])
        msg = telegram.message(result, {m["id"]: m for m in items}, "en")
        self.assertEqual(msg.count(" APR"), 3)
        self.assertEqual(msg.count(" APY"), 3)

    def test_default_scope_and_per_card_override(self):
        m, s = self.market, storage.empty()
        self.assertFalse(watch.selected(m, s))
        s["notes"]["one"] = {"watch": True}
        self.assertTrue(watch.selected(m, s))
        s["hidden"].append("one")
        self.assertFalse(watch.selected(m, s))
        s["hidden"].clear()
        s["alerts"]["scope"] = "all"
        s["notes"]["one"] = {"watch": False}
        self.assertFalse(watch.selected(m, s))

    def test_new_market_only_after_first_catalog_baseline(self):
        self.state["alerts"]["scope"] = "all"
        self.evaluate(8)
        self.market["id"] = "new-id"
        self.assertEqual(self.evaluate(8), ["new"])
        self.assertEqual(self.evaluate(8), [])

    def test_settings_are_strict(self):
        for key, val in [
            ("quiet", 1),
            ("quietStart", 8),
            ("language", "el"),
            ("scope", "bad"),
            ("apr", True),
            ("apy", -1),
            ("apyEnabled", 1),
            ("move", 0),
            ("expiry", 2.5),
            ("extra", 3),
        ]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    watch.validate({**watch.defaults(), key: val})

    def test_clock_boundaries_and_windows_fallback(self):
        s = watch.defaults()
        self.assertTrue(watch.quiet(s, NOW + 9 * 3600))  # 23:00 winter
        self.assertFalse(watch.quiet(s, NOW - 6 * 3600))  # 08:00 winter
        s.update(quietStart=11, quietEnd=16)
        self.assertTrue(watch.quiet(s, NOW))
        s.update(daily=True, digestHour=10)
        self.assertIsNone(watch.digest_date(s, NOW))
        self.assertEqual(watch.digest_date(s, NOW + 3 * 3600), "2026-12-20")
        with patch.object(watch, "ZoneInfo") as zone:
            from zoneinfo import ZoneInfo

            zone.side_effect = watch.ZoneInfoNotFoundError()
            zone.from_file.side_effect = ZoneInfo.from_file
            fallback = watch.kyiv_zone()
        for month in [1, 4, 7, 11]:
            at = datetime(2026, month, 1, 12, tzinfo=timezone.utc)
            self.assertEqual(at.astimezone(fallback).hour, at.astimezone(watch.KYIV).hour)


class StorageAndDispatch(unittest.TestCase):
    def setUp(self):
        clock = patch.object(time, "time", return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data.sqlite"
        self.db = storage.Database(self.path, [market()])
        self.state = preferences()
        self.rev = self.db.save(0, self.state)

    def batch(self, rate, price=1, **values):
        now = self.clock.return_value
        self.db.record({"one": quote(now, rate, **values)}, [], spot(now, price))
        self.clock.return_value += 30

    def alerts(self):
        return self.db.read()["notifications"]["events"]

    def test_apy_alert_and_delayed_confirmation_keep_the_original_unit(self):
        self.state["alerts"].update(apyEnabled=True, apy=7)
        self.db.save(self.rev, self.state)
        self.db.delivery_enabled(True)
        self.batch(6, unit="APY")
        self.batch(7, unit="APY")
        self.assertEqual(self.alerts()[0]["event"]["unit"], "APY")
        ids, message = self.db.dispatch(self.clock.return_value)
        self.assertTrue(ids)
        self.assertIn("7.00% APY", message)
        self.assertNotIn("APR", message)
        self.db.confirm(ids, True)
        self.batch(5, unit="APY")
        self.batch(5, unit="APR")
        self.assertEqual(self.db.dispatch(self.clock.return_value), ([], ""))
        self.assertEqual(self.alerts()[0]["status"], "expired")

    def test_apy_opt_out_cancels_delayed_alert(self):
        self.state["alerts"].update(apyEnabled=True)
        rev = self.db.save(self.rev, self.state)
        self.db.delivery_enabled(True)
        self.batch(4, unit="APY")
        self.batch(6, unit="APY")
        self.state["alerts"]["apyEnabled"] = False
        self.db.save(rev, self.state)
        self.assertEqual(self.db.dispatch(NOW + 60), ([], ""))
        self.assertEqual(self.alerts()[0]["status"], "cancelled")

    def test_persistent_dedup_and_explicit_enable(self):
        self.batch(4.8)
        self.batch(5.2)
        self.assertEqual([e["status"] for e in self.alerts()], ["local"])
        self.db.delivery_enabled(True)
        self.db = storage.Database(self.path, [market()])
        self.batch(5.2)
        self.assertEqual(self.db.dispatch(NOW + 120), ([], ""))
        self.batch(4.3)
        ids, message = self.db.dispatch(NOW + 150)
        self.assertIn("5.20% → 4.30%", message)
        self.assertEqual(len(ids), 1)
        self.assertEqual(self.db.dispatch(NOW + 180), ([], ""))
        self.db.confirm(ids, True)
        self.assertEqual(self.alerts()[0]["status"], "sent")

    def test_ambiguous_delivery_is_not_replayed(self):
        self.db.delivery_enabled(True)
        self.batch(4)
        self.batch(6)
        ids, _ = self.db.dispatch(NOW + 60)
        self.db = storage.Database(self.path, [market()])
        self.assertEqual(self.db.dispatch(NOW + 90), ([], ""))
        self.db.confirm(ids, False)
        self.assertEqual(self.alerts()[0]["status"], "error")
        self.assertEqual(self.db.dispatch(NOW + 120), ([], ""))

    def test_preferences_changes_cancel_delayed_alerts(self):
        self.db.delivery_enabled(True)
        self.batch(4)
        self.batch(6)
        self.state["hidden"] = ["one"]
        self.db.save(self.rev, self.state)
        self.assertEqual(self.alerts()[0]["status"], "cancelled")
        self.assertEqual(self.db.dispatch(NOW + 100), ([], ""))

    def test_quiet_hour_checks_freshness_and_drops_obsolete_opportunity(self):
        self.state["alerts"].update(quiet=True, quietStart=14, quietEnd=15)
        self.db.save(self.rev, self.state)
        self.db.delivery_enabled(True)
        self.batch(4)
        self.batch(5)
        self.assertEqual(self.db.dispatch(NOW + 60), ([], ""))
        self.batch(4.5)
        self.clock.return_value = NOW + 3600
        ids, message = self.db.dispatch(NOW + 3600)
        self.assertEqual(len(ids), 1)
        self.assertIn("Ниже порога", message)
        self.assertEqual(self.alerts()[-1]["status"], "expired")

    def test_no_entry_alert_when_withdrawals_paused(self):
        self.batch(4.5)
        for flag in ["supplyUnavailable", "withdrawPaused", "statusUnverified"]:
            self.batch(6, **{flag: True})
            m = self.db.read()["markets"][0]
            self.assertTrue(m["blocked"])
            self.assertLess(m["score"], 6)
            self.assertNotIn("above", [e["event"]["code"] for e in self.alerts()])

    def test_local_digest_once_a_day(self):
        self.state["alerts"].update(daily=True)
        self.db.save(self.rev, self.state)
        self.batch(4)
        for offset in (0, 1, 900, 90000):
            self.assertEqual(self.db.dispatch(NOW + offset), ([], ""))
        self.assertEqual([e["event"]["code"] for e in self.alerts()], ["digest"] * 2)

    def test_delivery_is_off_after_backup_restore(self):
        self.state["alerts"].update(daily=True, language="en")
        self.db.save(self.rev, self.state)
        self.db.delivery_enabled(True)
        self.batch(5)
        ids, msg = self.db.dispatch(NOW + 120)
        self.assertTrue(ids)
        self.assertIn("Daily summary", msg)
        b = self.db.backup()
        self.assertFalse({"events", "delivery", "notifications", "prices"}.intersection(b))
        self.db.save(2, b["state"], b["history"], b["ratings"])
        self.assertFalse(self.db.read()["notifications"]["enabled"])

    def test_unknown_campaign_duration_excludes_bonus_from_alerts(self):
        self.db.delivery_enabled(True)
        self.batch(4)
        self.batch(7, base=4, bonus=3)
        self.assertEqual(self.db.dispatch(NOW + 60), ([], ""))
        self.batch(8.1, base=5.1, bonus=3)
        ids, message = self.db.dispatch(NOW + 90)
        self.assertTrue(ids)
        self.assertIn("5.10%", message)
        self.assertNotIn("8.10%", message)

    def test_overrides_do_not_leak_notes_or_liquidity_amounts(self):
        self.state["notes"] = {"one": {"note": "Personal note", "watch": True}}
        self.db.save(self.rev, self.state)
        self.db.delivery_enabled(True)
        self.batch(4, available=1234567)
        self.batch(5, base=3, bonus=2, bonusEnd=storage.iso(NOW + 7 * 86400), available=1200000)
        ids, msg = self.db.dispatch(NOW + 60)
        self.assertTrue(ids)
        self.assertIn("3.00 + 2.00", msg)
        for secret in ["Personal note", "1234567", "1200000", "example.org"]:
            self.assertNotIn(secret, msg)

    def test_score_changes_and_backup(self):
        self.batch(4, available=1)
        self.batch(4, available=1)
        self.batch(5, available=0)
        self.batch(4, available=300)
        self.state["notes"]["one"] = {"score": 6.5}
        rev = self.db.save(self.rev, self.state)
        self.db.save(rev, preferences())
        log = self.db.rating_history("one")
        self.assertEqual(
            [r["cause"] for r in log], ["reset", "personal", "recovered", "status", "liquidity"]
        )
        self.assertEqual(log[0]["old"], 6.5)
        self.assertEqual(log[-1]["new"], 7.6)
        b = json.loads(storage.encode(self.db.backup()))
        second = storage.Database(self.path.with_name("copy.sqlite"), [market()])
        second.save(0, b["state"], b["history"], b["ratings"])
        self.assertEqual(second.rating_history("one"), log)
        for key, val in [(1, -1), (2, -1), (3, True), (4, "spam"), (5, "a" * 200)]:
            bad = copy.deepcopy(b["ratings"])
            bad[0][key] = val
            with self.assertRaises(ValueError):
                second.save(1, b["state"], b["history"], bad)

    def test_price_disappears_but_no_false_zero_or_freshness(self):
        self.batch(4, price=0.99)
        self.db.record({}, ["error"], {})
        data = self.db.read()
        self.assertTrue(data["prices"]["USDC"]["stale"])
        self.assertEqual(data["prices"]["USDC"]["price"], 0.99)
        self.assertEqual(data["lastSuccess"], storage.iso(NOW))
        self.assertEqual(len(self.alerts()), 1)

    def test_legacy_backup_defaults_and_new_controls_are_validated(self):
        state = preferences()
        del state["alerts"]
        state["notes"]["one"] = {"watch": False}
        self.db.save(self.rev, state, [])
        self.assertEqual(self.db.read()["state"]["alerts"], watch.defaults())
        state["notes"]["one"]["watch"] = "no"
        with self.assertRaises(ValueError):
            self.db.save(2, state)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.bot = ("123456:" + ("a" * 32), "1234567")
        env = patch.dict(os.environ, {"EREBOR_TELEGRAM_TOKEN": "", "EREBOR_TELEGRAM_CHAT_ID": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_private_only_and_explicit_env_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(telegram.credentials(tmp))
            for bad in ["-100000", "123.5", "@name", "0", "secret"]:
                with self.assertRaises(ValueError):
                    telegram.store_credentials(tmp, self.bot[0], bad)
            telegram.store_credentials(tmp, *self.bot)
            self.assertEqual(telegram.credentials(tmp), self.bot)
            with patch.dict(os.environ, {"EREBOR_TELEGRAM_TOKEN": "bad"}):
                self.assertIsNone(telegram.credentials(tmp))
            if os.name != "nt":
                self.assertEqual((Path(tmp) / "telegram.json").stat().st_mode & 0o077, 0)

    def test_mocked_send_no_redirect_or_untrusted_markup(self):
        with patch("telegram_delivery.build_opener") as opener:
            obj = opener.return_value
            reader = obj.open.return_value.__enter__.return_value
            reader.read.return_value = b'{"ok":true,"result":{"chat":{"id":1234567}}}'
            self.assertTrue(telegram.send(self.bot, "Test"))
            req = obj.open.call_args[0][0]
            self.assertEqual(req.host, "api.telegram.org")
            self.assertEqual(req.method, "POST")
            self.assertNotIn("parse_mode", json.loads(req.data))
            self.assertNotIn(self.bot[0], str(req.data))
            self.assertIsNone(telegram._NoRedirect().redirect_request(None))
            reader.read.return_value = b'{"ok":true,"result":{"chat":{"id":5}}}'
            self.assertFalse(telegram.send(self.bot, "Test"))
            obj.open.side_effect = ValueError("never expose " + self.bot[0])
            self.assertFalse(telegram.send(self.bot, "Test"))
            self.assertFalse(telegram.send(None, "Test"))
            self.assertFalse(telegram.send(self.bot, "a" * 5000))

    def test_deduplicated_bounded_batches(self):
        rows = [
            (i, NOW, {"code": "blocked", "market": "one", "reason": "zero"}) for i in range(400)
        ]
        ids, text = telegram.pack(rows, {"one": market()}, "en")
        self.assertLess(len(ids), 400)
        self.assertEqual(ids, list(range(len(ids))))
        self.assertLessEqual(len(text.encode("utf-16-le")), 8192)
        self.assertEqual(text.count("No free liquidity"), len(ids))

    def test_event_formats_both_languages(self):
        catalog = {"one": market()}
        events = [
            dict(code=code, asset="USDC", pct=-2, price=0.98, currency="USD", value=0.98)
            for code in ["depeg", "peg_ok"]
        ] + [
            dict(market="one", code="depth", pct=25),
            dict(market="one", code="expiry", end=NOW),
            dict(market="one", code="expired", end=NOW),
            dict(market="one", code="new", value=7),
            dict(market="one", code="blocked", reason="withdraw"),
        ]
        for event in events:
            ru = telegram.message(event, catalog, "ru")
            en = telegram.message(event, catalog, "en")
            self.assertIn("USDC", ru)
            self.assertNotEqual(ru, en)
            self.assertNotRegex(en, "[а-яА-Я]")
