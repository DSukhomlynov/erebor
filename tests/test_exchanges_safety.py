"""CEX integration, product identity and freshness. All HTTP replies are synthetic."""

import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from email.utils import formatdate
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

import exchanges as ex
import storage
import watch
from scripts import audit_exchanges

ROWS = {r["id"][4:]: r for r in ex.catalog()}
NOW = 1_790_000_000
PROMO = "USDC 10% Bonus 10% bonus for 90 days | New users only Flexible Subscribe"
CAP = "Crypto Individual limit Bonus APR USDC 300 10.00%"
BINANCE = (
    "Popular USDT Products Coins Est. APR Duration USDT 1%~9% Flexible/Locked "
    "Simple Earn 5% Max Flexible Subscribe RWUSD RWA 7% Flexible Subscribe "
    "Dual Investment 25% Locked Subscribe Smart Arbitrage 9% Flexible Subscribe"
)
WHITEBIT = "Assets Rate Deposit range USDC 2.5% 1.25 - 1,000 USDC Choose plan"


def parse(key, feed):
    row = ROWS[key]
    return ex._PARSE[row["liveSource"]](feed, row)


def bybit(asset="USDT", **changes):
    return {
        "category": "FlexibleSaving",
        "coin": asset,
        "status": "Available",
        "duration": "",
        "term": 0,
        "estimateApr": "3.50%",
        "minStakeAmount": "2.50",
        "maxStakeAmount": "7500",
        "bonusEvents": [{"coin": "BTC", "apr": "91%"}],
        **changes,
    }


def gate(pid=1, term=3, **changes):
    return {
        "id": pid,
        "asset": "USDT",
        "lock_up_period": term,
        "type": 1,
        "status": 2,
        "sale_status": 1,
        "show_status": 1,
        "min_vip": 0,
        "max_vip": 0,
        "year_rate": "0.015",
        "min_lend_amount": "5.3",
        "user_max_lend_amount": "800",
        "total_lend_amount": "40000",
        **changes,
    }


def response(body, status=200, headers=None):
    if isinstance(body, str):
        body = body.encode()
    if not isinstance(body, bytes):
        body = json.dumps(body).encode()
    result = BytesIO(body)
    result.status = status
    result.headers = headers or {}
    return result


def fixtures():
    now = int(time.time())
    return {
        "WhiteBIT": WHITEBIT + " USDT 2.1% 1 - 330 USDT Choose plan",
        "Bybit": {
            "time": now * 1000,
            "retCode": 0,
            "result": {"list": [bybit(), bybit("USDC")]},
        },
        "OKX": {
            "code": "0",
            "data": [
                {"ccy": "USDT", "preRate": "0.023", "estRate": "0.1"},
                {"ccy": "USDC", "preRate": "0.018", "estRate": "0.3"},
            ],
        },
        "OKX Promo": f"{PROMO} {PROMO.replace('USDC', 'USDT')} {CAP} USDT 600 10%",
        "Kraken": " ".join(
            f"How much can I earn on {asset}? Kraken+ subscribers: Earn up to "
            f"30% APY Non-subscribers: Earn up to 2.75% APY. "
            f"There is a 1,200 {asset} holdings cap. Availability"
            for asset in ("AUSD", "USDG", "USDe")
        ),
        "Gate": (
            "Recommended USDD Flexible 3% Est. APR Subscribe "
            "USDE Flexible 2% Est. APR Subscribe Market All Products"
        ),
        "Gate Fixed": {
            "timestamp": now,
            "code": 0,
            "data": {"list": [gate(), gate(15, 60), gate(16, 90)]},
        },
        "Bitget": (
            "Coin APR Period Action USDC 1.25% Flexible Subscribe now "
            "USDGO 1.00%~2.00% Flexible Flexible Subscribe now"
        ),
        "Binance": "Coin APR Duration(Days) USDC 3% ~ 4% Flexible USDT 1% ~ 9% Flexible/Locked",
        "Binance USDT": BINANCE,
    }


class Catalogue(unittest.TestCase):
    def test_rate_alerts_reject_all_caps_references_fixed_terms_and_archives(self):
        samples = fixtures()
        acceptable = set()
        for key, row in ROWS.items():
            with self.subTest(card=key):
                archive = storage.decorate(row, row.get("quote"), {}, True)
                self.assertIsNone(watch.effective_apr(archive))
                if "liveSource" not in row:
                    continue
                quote = parse(key, samples[row["liveSource"]])
                fresh = storage.decorate(row, quote, {}, True)
                expired = storage.decorate(row, quote, {}, False)
                self.assertIsNone(watch.effective_apr(expired))
                if watch.effective_apr(fresh) is not None:
                    acceptable.add(key)
        self.assertEqual(
            acceptable,
            {
                "whitebit-usdt",
                "whitebit-usdc",
                "bybit-usdt",
                "bybit-usdc",
                "gate-usdd",
                "gate-usde",
            },
        )

    def test_every_card_has_a_deliberate_mode_and_verified_score_formula(self):
        manual = {
            "gate-usdt",
            "bitget-usdt",
            "mexc-usdt",
            "mexc-usdc",
            "kucoin-usdt",
            "kucoin-usdc",
            "htx-usdt",
            "htx-usdc",
        }
        self.assertEqual({k for k, r in ROWS.items() if not r.get("liveSource")}, manual)
        self.assertEqual(set(ex._PARSE), ex._PAGES.keys() | ex._API.keys())
        self.assertEqual(set(ex._PARSE), set(fixtures()))
        self.assertEqual(len(ROWS), 28)
        for key, r in ROWS.items():
            with self.subTest(card=key):
                for url in (r["url"], r["infoUrl"]):
                    parsed = urlsplit(url)
                    self.assertEqual(parsed.scheme, "https")
                    self.assertTrue(parsed.hostname)
                    self.assertFalse(parsed.username or parsed.password)
                self.assertRegex(r["factors"], r"^[0-9]{4}$")
                weighted = sum(w * int(d) for w, d in zip([3, 3, 2, 2], r["factors"]))
                self.assertEqual(weighted / 10, r["score"])
                if key in manual:
                    self.assertIsNone(r["quote"])
                    self.assertEqual(r["status"], "check")
                    continue
                if r["liveSource"] in ex._PAGES:
                    self.assertEqual(r["url"], ex._PAGES[r["liveSource"]])
                q = r["quote"]
                self.assertTrue(q["snapshot"])
                self.assertTrue(storage.decorate(r, q, {}, True)["quote"]["stale"])
                self.assertEqual(bool(r["term"]), r["liveSource"] == "Gate Fixed")
                self.assertEqual(bool(q.get("indicative")), r["liveSource"] == "OKX")
                if q.get("maxAmount") is not None:
                    self.assertGreater(q["maxAmount"], 0)
                    self.assertLessEqual(q.get("minAmount", 0), q["maxAmount"])
                if r["liveSource"] in ("Kraken", "Bitget", "Binance", "Binance USDT", "OKX Promo"):
                    self.assertTrue(q["conditional"])

    @patch.object(ex, "build_opener")
    def test_refresh_to_database_all_sources_then_a_partial_failure(self, opener):
        samples = fixtures()
        urls = {url: name for name, url in (ex._API | ex._PAGES).items()}

        def get(req, timeout):
            self.assertEqual(req.get_method(), "GET")
            self.assertNotIn("Authorization", req.headers)
            self.assertNotIn("Cookie", req.headers)
            self.assertGreater(timeout, 0)
            name = urls[req.full_url]
            if name not in samples:
                raise HTTPError(req.full_url, 403, "restricted", None, None)
            return response(samples[name])

        opener.return_value.open.side_effect = get
        updates, errors = ex.refresh()
        self.assertFalse(errors)
        self.assertEqual(len(updates), 20)
        self.assertEqual(opener.return_value.open.call_count, len(urls))
        self.assertEqual(set(updates), {r["id"] for r in ROWS.values() if r.get("liveSource")})
        self.assertTrue(all(storage.valid_quote(q) for q in updates.values()))
        self.assertFalse(any(q.get("snapshot") for q in updates.values()))
        self.assertEqual(updates["cex-binance-usdt"]["rate"], 5)
        self.assertEqual(updates["cex-okx-usdt"]["rate"], 2.3)
        self.assertTrue(updates["cex-okx-usdt"]["indicative"])
        self.assertEqual(updates["cex-okx-bonus-usdt"]["rate"], 10)
        self.assertEqual(updates["cex-bybit-usdt"]["base"], 3.5)
        with tempfile.TemporaryDirectory() as folder:
            db = storage.Database(Path(folder) / "rates.sqlite3", ex.catalog())
            self.assertEqual(db.record(updates, errors), 20)
            samples.pop("Bybit")
            samples["OKX"]["data"][0]["preRate"] = "Unavailable"
            updates, errors = ex.refresh()
            self.assertEqual(len(errors), 2)
            self.assertEqual(db.record(updates, errors), 17)
            rows = {m["id"]: m for m in db.read()["markets"]}
            old = rows["cex-bybit-usdt"]["quote"]
            self.assertTrue(old["stale"])
            self.assertFalse(old["snapshot"])
            self.assertEqual(old["rate"], 3.5)
            self.assertTrue(rows["cex-okx-usdt"]["quote"]["stale"])
            self.assertFalse(rows["cex-okx-usdc"]["quote"]["stale"])
            self.assertIsNone(rows["cex-htx-usdt"]["quote"])
            self.assertEqual([x["rate"] for x in db.history("cex-bybit-usdt")], [3.5])


class Freshness(unittest.TestCase):
    def test_header_date_age_and_warning(self):
        ex._check_headers({}, NOW)
        ex._check_headers({"Age": "900", "Date": formatdate(NOW)}, NOW)
        ex._check_headers({"Date": formatdate(NOW, usegmt=True)}, NOW)
        for headers in (
            {"Age": "-1"},
            {"Age": "901"},
            {"Age": "NaN"},
            {"Warning": '110 cache "Response is stale"'},
            {"Warning": '199 cache "Other", 111 cache "Revalidation failed"'},
            {"Date": "not a date"},
            {"Date": formatdate(NOW - 901)},
            {"Date": formatdate(NOW + 301)},
        ):
            with self.subTest(headers=headers), self.assertRaises(ex._StaleResponse):
                ex._check_headers(headers, NOW)

    @patch.object(ex.time, "time", return_value=NOW)
    @patch.object(ex, "build_opener")
    def test_api_timestamps_with_correct_units(self, opener, _clock):
        for name, row, key, scale in (
            ("Gate Fixed", "gate-60-usdt", "timestamp", 1),
            ("Bybit", "bybit-usdc", "time", 1000),
        ):
            original = fixtures()[name]
            for stamp in (
                None,
                True,
                -1,
                NOW * scale * 1000,
                (NOW - 901) * scale,
                (NOW + 301) * scale,
            ):
                with self.subTest(feed=name, stamp=stamp):
                    opener.return_value.open.return_value = response({**original, key: stamp})
                    quotes, errors = ex._load(name, [ROWS[row]])
                    self.assertFalse(quotes)
                    self.assertIn("устарел", errors[0])
            opener.return_value.open.return_value = response(original)
            quotes, errors = ex._load(name, [ROWS[row]])
            self.assertFalse(errors)
            self.assertTrue(quotes)

    def test_response_size_and_deadline(self):
        for raw, headers in (
            (b"xx", {"Content-Length": "1"}),
            (b"xx", {"Content-Length": "3"}),
            (b"x", {"Content-Length": "nan"}),
            (b"x", {"Content-Length": str(ex._LIMIT + 1)}),
            (b"", {}),
            (b"x" * (ex._LIMIT + 1), {}),
        ):
            with self.subTest(size=len(raw), headers=headers), self.assertRaises(ValueError):
                ex._read_body(response(raw, headers=headers), time.monotonic() + 10)
        with self.assertRaises(TimeoutError):
            ex._read_body(response(b"ok"), time.monotonic() - 1)
        self.assertEqual(ex._read_body(response(b"a"), time.monotonic() + 10), b"a")

    @patch.object(ex, "build_opener")
    def test_ambiguous_http_responses_and_regional_restrictions(self, opener):
        for status, raw in (
            (202, WHITEBIT),
            (204, ""),
            (206, WHITEBIT),
            (200, "<script>0</script>"),
            (200, b"\xff"),
            (200, "This product is unavailable in your current country/region " + WHITEBIT),
        ):
            with self.subTest(status=status, raw=raw):
                opener.return_value.open.return_value = response(raw, status)
                updates, warnings = ex._load("WhiteBIT", [ROWS["whitebit-usdc"]])
                self.assertFalse(updates)
                self.assertEqual(len(warnings), 1)
                if status != 200:
                    self.assertIn(str(status), warnings[0])
        opener.return_value.open.return_value = response([])
        with self.assertRaises(ValueError):
            ex._download("OKX", [ROWS["okx-usdt"]])
        opener.return_value.open.return_value = response(
            '{"code":"0","data":[{"ccy":"USDT","preRate":"0.01","preRate":"0.9"}]}'
        )
        with self.assertRaisesRegex(ValueError, "Ambiguous API"):
            ex._download("OKX", [ROWS["okx-usdt"]])

    @patch.object(ex, "build_opener")
    def test_only_pinned_public_sources(self, opener):
        custom = dict(ROWS["whitebit-usdt"], url="https://example.org/earn")
        with self.assertRaises(ValueError):
            ex._download("WhiteBIT", [custom])
        opener.assert_not_called()
        self.assertIsNone(ex._NoRedirect().redirect_request(None, newurl=custom["url"]))


class MarketIdentity(unittest.TestCase):
    @patch.object(ex, "_download")
    def test_worker_exception_is_local_and_has_no_private_details(self, download):
        def sample(source, rows):
            if source == "Kraken":
                raise RuntimeError("private diagnostics")
            return fixtures()[source]

        download.side_effect = sample
        quotes, warnings = ex.refresh()
        self.assertEqual(len(quotes), 17)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Kraken", warnings[0])
        self.assertNotIn("private", warnings[0])

    def test_api_failure_cannot_supply_an_advertised_rate(self):
        cases = (("okx-usdc", "OKX", "101"), ("gate-3-usdt", "Gate Fixed", 20))
        for key, feed, code in cases:
            sample = fixtures()[feed]
            sample["code"] = code
            self.assertIsNone(parse(key, sample))

    def test_ignore_hidden_and_disabled_markup(self):
        bad = WHITEBIT.replace("2.5%", "33%")
        parser = ex._Text()
        parser.feed(f'<div hidden><strong>{bad}</strong></div><img alt="fake">{WHITEBIT}')
        self.assertEqual(parser.text(), WHITEBIT)
        for attr in (
            "hidden",
            'style="display:none"',
            'aria-hidden="true"',
            'style="visibility: hidden"',
        ):
            parser = ex._Text()
            parser.feed(f"<div {attr}><div>{bad}</div>{bad}</div><span>{WHITEBIT}</span>")
            self.assertEqual(parse("whitebit-usdc", parser.text())["rate"], 2.5)
        for prop in ("disabled", 'aria-disabled="true"'):
            parser = ex._Text()
            parser.feed(WHITEBIT.replace("Choose plan", f"<button {prop}>Choose plan</button>"))
            self.assertIsNone(parse("whitebit-usdc", parser.text()))

    def test_whitebit_range_asset_open_and_unique(self):
        q = parse("whitebit-usdc", WHITEBIT)
        self.assertEqual((q["base"], q["minAmount"], q["maxAmount"]), (2.5, 1.25, 1000))
        for text in (
            WHITEBIT.replace(" USDC 2", " BTC-USDC 2"),
            WHITEBIT.replace(" USDC 2", " VIP USDC 2"),
            WHITEBIT.replace("Choose plan", "Sold out"),
            WHITEBIT + " USDC 1% 3 - 100 USDC Choose plan",
            WHITEBIT + " " + WHITEBIT,
        ):
            self.assertIsNone(parse("whitebit-usdc", text))
        with self.assertRaises(ValueError):
            parse("whitebit-usdc", WHITEBIT.replace("1,000", "1"))

    def test_bybit_non_bonus_estimate_and_exact_product(self):
        sample = fixtures()["Bybit"]
        q = parse("bybit-usdt", sample)
        self.assertEqual(q["rate"], 3.5)
        self.assertEqual(q["base"], 3.5)
        self.assertEqual(q["minAmount"], 2.5)
        self.assertEqual(q["maxAmount"], 7500)
        self.assertIsNone(q["bonus"])
        for change in (
            {"status": "NotAvailable"},
            {"duration": "Fixed"},
            {"term": False},
            {"term": "30"},
            {"coin": "USDT0"},
            {"category": "OnChain"},
            {"status": None},
            {"minStakeAmount": "7501"},
            {"minStakeAmount": "0,002"},
            {"maxStakeAmount": 8.2},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                sample["result"]["list"] = [{**bybit(), **change}]
                parse("bybit-usdt", sample)
        sample["result"]["list"] = [bybit()]
        for code in (False, "0", -1):
            self.assertIsNone(parse("bybit-usdt", {**sample, "retCode": code}))

    def test_gate_restrictions_and_term_match(self):
        def quote(**changes):
            return parse("gate-3-usdt", {"code": 0, "data": {"list": [gate(**changes)]}})

        q = quote(coupon_info={"rate": 33})
        self.assertEqual(q["rate"], 1.5)
        self.assertIsNone(q["bonus"])
        self.assertEqual(q["minAmount"], 5.3)
        self.assertEqual(q["maxAmount"], 800)
        for change in (
            {"sale_start_at": int(time.time()) + 40},
            {"sale_end_at": 1},
            {"show_status": 2},
            {"sale_status": True},
            {"id": True},
            {"type": True},
            {"lock_up_period": 3.0},
            {"max_vip": 1},
            {"asset": "USDT0"},
            {"check_user_crowd_url": "restricted"},
        ):
            with self.subTest(change=change):
                self.assertIsNone(quote(**change))
        with self.assertRaises(ValueError):
            parse("gate-3-usdt", {"code": 0, "data": {"list": [gate(), gate()]}})

    def test_api_fraction_units_and_no_estimate_fallback(self):
        item = fixtures()["OKX"]
        q = parse("okx-usdt", item)
        self.assertEqual(q["rate"], 2.3)
        self.assertTrue(q["indicative"])
        self.assertIsNone(q["base"])
        for value in ("3.5%", "5,25", 0.032, None, "NaN", "-0.4", "1e-2", "", "11.2"):
            item["data"][0]["preRate"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse("okx-usdt", item)
        item["data"][0]["preRate"] = "0.000000001"
        self.assertAlmostEqual(parse("okx-usdt", item)["rate"], 0.0000001, places=10)

    def test_subsidy_limit_is_an_eligibility_cap_not_a_second_rate(self):
        text = PROMO + " " + CAP
        q = parse("okx-bonus-usdc", text)
        self.assertTrue(q["conditional"])
        self.assertEqual((q["rate"], q["maxAmount"], q["promoDays"]), (10, 300, 90))
        self.assertFalse(any(q.get(k) for k in ("base", "bonus", "tiers", "bonusEnd")))
        for bad in (
            text.replace("10%", "12%", 1),
            text.replace("Subscribe", "Sold out"),
            text.replace("90 days", "0 days"),
            text.replace("300", "0"),
            text.replace("New users only", "VIP only"),
            text + " USDC 700 10%",
            text + " " + CAP,
            PROMO + " " + text,
            CAP + " " + PROMO,
        ):
            self.assertIsNone(parse("okx-bonus-usdc", bad))

    def test_kraken_splits_regions_and_caps_by_asset(self):
        q = parse("kraken-ausd", fixtures()["Kraken"])
        self.assertEqual((q["unit"], q["maxAmount"], q["rate"]), ("APY", 1200, 2.75))
        self.assertTrue(q["conditional"])
        text = "How much can I earn on USDe? Kraken+ subscribers: Earn up to 23% APY."
        other = " How much can I earn on AUSD? Non-subscribers: Earn up to 20% APY."
        self.assertIsNone(parse("kraken-usde", text + other))
        text += " Non-subscribers: Earn up to 3% APY."
        self.assertIsNone(parse("kraken-usde", text + " There is a 100 USDG holdings cap."))
        self.assertIsNone(parse("kraken-usde", text + " There is a 0 USDe holdings cap."))
        q = parse("kraken-usde", text + " Earn rewards on any amount of USDe.")
        self.assertIn("Без лимита", q["limit"])
        self.assertNotIn("maxAmount", q)

    def test_gate_flexible_rejects_vip_or_unavailable_product(self):
        valid = "Recommended USDD Flexible 3% Est. APR Subscribe Market All Products"
        self.assertEqual(parse("gate-usdd", valid)["rate"], 3)
        for invalid in (
            valid.replace("USDD", "VIP 2 USDD"),
            valid.replace("USDD", "ETH-USDD"),
            valid.replace("Subscribe", "Sold out"),
            valid.replace("Flexible ", "Flexible/Fixed "),
            valid.replace("Market", "USDD Flexible 7% Est. APR Subscribe Market"),
        ):
            self.assertIsNone(parse("gate-usdd", invalid))

    def test_binance_rejects_headlines_and_other_products(self):
        q = parse("binance-usdt", BINANCE)
        self.assertEqual(q["rate"], 5)
        self.assertTrue(q["conditional"])
        self.assertNotIn("tiers", q)
        for other in (
            BINANCE.replace("USDT", "USDC"),
            BINANCE.replace("Simple Earn", "VIP Simple Earn"),
            BINANCE.replace("5%", "55%"),
            BINANCE.replace("5%", "0.2%"),
            BINANCE.replace("Max Flexible", "Max Locked"),
            BINANCE.replace("Subscribe", "Sold out"),
            BINANCE.replace("Simple Earn", "Dual Investment"),
            BINANCE + " Simple Earn 2% Flexible Subscribe",
        ):
            self.assertIsNone(parse("binance-usdt", other))

    def test_mixed_and_range_failures(self):
        self.assertIsNone(parse("binance-usdc", "Coin APR Duration(Days) VIP 7 USDC 20% Flexible"))
        self.assertEqual(
            parse(
                "binance-usdc", "Coin APR Duration(Days) BTC 1% Flexible/Locked USDC 2% Flexible"
            )["rate"],
            2.0,
        )
        for suffix in ("/Locked", " | Locked", " + Fixed", " 7 days", " VIP", " Sold out"):
            text = "Coin APR Duration(Days) USDC 4% Flexible" + suffix
            self.assertIsNone(parse("binance-usdc", text))
        valid = "Coin APR Period Action USDC 4% Flexible Flexible Subscribe now"
        q = parse("bitget-usdc", valid)
        self.assertTrue(q["conditional"])
        self.assertIsNone(q["base"])
        self.assertNotIn("tiers", q)
        for invalid in (
            valid.replace("USDC", "VIP 3 USDC"),
            valid.replace("USDC", "USDC.e"),
            valid.replace("4%", "7%~4%"),
            valid.replace("Flexible Flexible", "Flexible 30"),
            valid.replace("Subscribe now", "Sold out"),
        ):
            self.assertIsNone(parse("bitget-usdc", invalid))


class PublicAudit(unittest.TestCase):
    def test_public_report_does_not_echo_arbitrary_exception_text(self):
        self.assertEqual(audit_exchanges.reason("ответ устарел"), "stale or invalid timestamp")
        self.assertEqual(audit_exchanges.reason("Нет условий"), "product or terms unconfirmed")
        self.assertEqual(audit_exchanges.reason("private account detail"), "feed unavailable")

    @patch.object(ex, "refresh")
    @patch.object(audit_exchanges, "check_link")
    def test_offline_mode_is_explicit_and_private(self, link, refresh):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(audit_exchanges.main(["--offline", "--json", "--strict"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["totals"], {"archive": 20, "manual": 8})
        self.assertEqual(report["mode"], "offline")
        self.assertEqual(len(report["cards"]), len(ROWS))
        with self.assertRaises(ValueError):
            audit_exchanges.audit(offline=True, links=True)
        link.assert_not_called()
        refresh.assert_not_called()

    @patch.object(ex, "refresh")
    @patch.object(audit_exchanges, "check_link", return_value="HTTP 200")
    def test_strict_mode_and_distinct_help_links(self, link, refresh):
        refresh.return_value = (
            {"cex-okx-usdt": parse("okx-usdt", fixtures()["OKX"])},
            ["Binance USDT · HTTP 202.", "Bybit · HTTP 403."],
        )
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(audit_exchanges.main(["--strict", "--links"]), 1)
        message = output.getvalue()
        self.assertIn("borrower reference", message)
        self.assertIn("HTTP 403", message)
        self.assertIn("HTTP 202", message)
        self.assertNotIn("archive", message)
        requested = [call.args[0] for call in link.call_args_list]
        self.assertEqual(len(requested), len(set(requested)))
        self.assertFalse(set(ex._PAGES.values()).intersection(requested))
        self.assertTrue(all(urlsplit(s).netloc in audit_exchanges.LINK_HOSTS for s in requested))

    @patch.object(audit_exchanges, "build_opener")
    def test_link_checker_limits_requests_and_sanitizes_errors(self, opener):
        for url in (
            "http://www.htx.com/",
            "https://www.htx.com:80/",
            "https://name@www.htx.com/",
            "https://www.htx.com.example.org/",
        ):
            self.assertEqual(audit_exchanges.check_link(url), "unapproved link")
        opener.assert_not_called()
        target = ROWS["kucoin-usdt"]["url"]
        opener.return_value.open.side_effect = [
            response("OK"),
            HTTPError(target, 403, "private", {}, None),
            TimeoutError("private"),
        ]
        self.assertEqual(audit_exchanges.check_link(target), "HTTP 200")
        self.assertEqual(audit_exchanges.check_link(target), "HTTP 403")
        self.assertEqual(audit_exchanges.check_link(target), "network error")


if __name__ == "__main__":
    unittest.main()
