"""Regression tests for identity, historical comparability and the public transport."""

import gzip
import io
import math
import time
import unittest
from unittest.mock import patch

import defi
import defi_sources as direct


def select(project, **keys):
    return next(
        m
        for m in defi.catalog()
        if m["project"] == project and all(m.get(k) == v for k, v in keys.items())
    )


def feed_row(m, **overrides):
    return (
        dict(
            pool=m["poolId"],
            chain=m["chain"].removesuffix(" Mainnet"),
            project=m["project"],
            symbol=m["feedSymbol"],
            poolMeta=m.get("feedMeta"),
            underlyingTokens=[m["assetAddress"]],
            apy=5,
            apyBase=5,
            apyReward=None,
            apyMean30d=5.1,
            apyPct1D=0.5,
        )
        | overrides
    )


class IdentityTests(unittest.TestCase):
    def test_each_market_is_bound_to_a_single_token_and_feed(self):
        for m in defi.catalog():
            with self.subTest(market=m["id"]):
                row = feed_row(m)
                self.assertTrue(defi._match(m, row))
                for changes in [
                    {"underlyingTokens": None},
                    {"underlyingTokens": []},
                    {"underlyingTokens": [m["assetAddress"], "unrelated"]},
                    {"poolMeta": "different market"},
                    {"exposure": "multi"},
                    {"project": "different"},
                    {"symbol": "suspicious"},
                    {"timestamp": time.time() + 600},
                ]:
                    self.assertFalse(defi._match(m, row | changes))
                if m.get("vaultAddress") or m.get("receiptAddress"):
                    self.assertFalse(defi._match(m, row | {"poolTokenAddress": "wrong"}))

    def test_limits_on_partial_or_inconsistent_rows(self):
        m = select("aave-v4")
        for changes in [
            dict(poolMeta=None),
            dict(underlyingTokens=[None]),
            dict(apyBase=None),
            dict(totalSupplyUsd=1, tvlUsd=100),
        ]:
            self.assertIsNone(defi._defillama_quote(m, feed_row(m, **changes)))
        self.assertEqual("", defi._rewards(m, {"rewardTokens": [None]}))

    def test_token_case_and_cross_chain_rewards(self):
        evm = select("aave-v3", chain="Plasma")
        sol = select("jupiter-lend")
        sui = select("fluid-lending", chain="Sui")
        self.assertTrue(direct.same_token(evm["assetAddress"].upper(), evm["assetAddress"]))
        for m in (sol, sui):
            self.assertFalse(direct.same_token(m["assetAddress"].swapcase(), m["assetAddress"]))
        wxpl = "0x461b1d4ae26b4f4cb627c18ad85f223ef8a0dd18"
        self.assertEqual("WXPL", defi._rewards(evm, {"rewardTokens": [wxpl, wxpl]}))
        self.assertEqual("", defi._rewards(sol, {"rewardTokens": [wxpl]}))
        self.assertEqual("", defi._rewards(evm, {"rewardTokens": [wxpl, "unidentified"]}))

    def test_missing_direct_rate_does_not_assign_vault_or_hub_bonus(self):
        local = [m for m in defi.catalog() if m.get("localHistoryOnly")]
        self.assertEqual(len(local), 14)
        for m in local:
            row = feed_row(m, apyBase=3, apyReward=2, rewardTokens=[m["assetAddress"]])
            q = defi._defillama_quote(m, row)
            self.assertEqual(
                (3, None, None, None), (q["rate"], q["bonus"], q["delta24"], q["avg30"])
            )
            self.assertFalse(q["conditional"])
            self.assertEqual([], defi.chart_points([row | {"timestamp": direct.iso()}], m))


class RateTests(unittest.TestCase):
    def test_compounding_is_inverted_per_observation_and_delta(self):
        for m, n in [
            (select("jupiter-lend"), 365),
            (select("sky-lending", feedSymbol="SUSDS"), 31536000),
            (select("sky-lending", feedSymbol="SDAI"), 31536000),
            (select("sky-lending", feedSymbol="STUSDS"), 31536000),
            (select("spark-savings"), 31536000),
        ]:
            with self.subTest(project=m["project"], symbol=m["feedSymbol"]):

                def compound(apr):
                    return 100 * math.expm1(n * math.log1p(apr / 100 / n))

                row = feed_row(
                    m,
                    apy=compound(6),
                    apyBase=compound(6),
                    apyPct1D=compound(6) - compound(5),
                    timestamp=direct.iso(),
                )
                q = defi._defillama_quote(m, row)
                self.assertEqual(
                    ("APR", 6, 6, 1, None),
                    (q["unit"], q["rate"], q["base"], q["delta24"], q["avg30"]),
                )
                (point,) = defi.chart_points([row], m)
                self.assertEqual((q["unit"], q["rate"]), (point["unit"], point["rate"]))

    def test_suilend_converts_base_only_and_omits_unrecoverable_delta(self):
        m = select("suilend")
        row = feed_row(m, apy=7.5, apyBase=5, apyReward=2.5, timestamp=direct.iso())
        q = defi._defillama_quote(m, row)
        self.assertAlmostEqual(q["base"], 4.87901642, places=6)
        self.assertAlmostEqual(q["rate"], q["base"] + 2.5)
        self.assertIsNone(q["delta24"])
        self.assertIsNone(q["avg30"])
        self.assertEqual(q["rate"], defi.chart_points([row], m)[0]["rate"])

    def test_no_generic_conversion_or_unsupported_chart_units(self):
        self.assertEqual("APR", defi._unit(select("sky-lending", feedSymbol="USDS")))
        self.assertEqual("APY", defi._unit(select("kamino-lend")))
        m = select("spark-savings")
        for bad in (dict(apyBase=None), dict(apyBase=3, apyReward=2), dict(apy=-100, apyBase=-100)):
            row = feed_row(m, timestamp=direct.iso(), **bad)
            self.assertEqual([], defi.chart_points([row], m))

    def test_sort_deduplicate_and_remove_conflicting_or_old_points(self):
        m = select("compound-v3")
        now = time.time()
        first, second, conflict = (
            feed_row(m, timestamp=direct.iso(now - d)) for d in (400, 330, 60)
        )
        duplicate = first | {"timestamp": first["timestamp"].replace("Z", "+00:00")}
        invalid = [
            None,
            True,
            {},
            first | {"timestamp": "bad"},
            second | {"timestamp": direct.iso(now - 32 * 86400)},
            second | {"timestamp": direct.iso(now + 600)},
            second | {"apy": float("inf")},
            second | {"apyReward": -1},
            conflict | {"apy": 9, "apyBase": 9},
            conflict,
        ]
        points = defi.chart_points([second, first, duplicate, conflict, *invalid], m)
        self.assertEqual([first["timestamp"], second["timestamp"]], [p["at"] for p in points])
        self.assertEqual(["APR", "APR"], [p["unit"] for p in points])
        with self.assertRaises(ValueError):
            defi.chart_points({"data": []}, m)


class TransportTests(unittest.TestCase):
    def test_unambiguous_timestamps(self):
        now = int(time.time())
        for value in (now, now * 1000, str(now), str(now * 1000), direct.iso(now)):
            self.assertTrue(direct.fresh(value))
        for value in (
            True,
            None,
            {},
            [],
            now - 10801,
            now + 301,
            direct.iso(now)[:-1],
            "1e50",
            "0" * 100,
        ):
            self.assertFalse(direct.fresh(value))

    def test_stale_http_headers_and_gzip_size_limit(self):
        for headers, limit in [
            ({"Age": "10801"}, 120),
            ({"Age": "-1"}, 120),
            ({"Date": "Fri, 01 Jan 2021 01:00:00 GMT"}, 120),
            ({"Date": "not a valid date"}, 120),
            ({"Content-Encoding": "gzip"}, 10),
        ]:
            stream = io.BytesIO(gzip.compress(b'{"data":[12]}'))
            stream.headers = {"Content-Encoding": "gzip", **headers}
            with self.subTest(headers=headers), patch.object(defi, "build_opener") as opener:
                opener.return_value.open.return_value = stream
                with self.assertRaises(ValueError):
                    defi._fetch(
                        "https://example.com", deadline=time.monotonic() + 5, max_bytes=limit
                    )

    def test_direct_endpoints_cannot_receive_pro_credential(self):
        with patch.object(defi, "build_opener") as opener:
            with self.assertRaises(ValueError):
                defi._fetch(
                    "https://api.aave.com/graphql", deadline=time.monotonic() + 5, key="secret"
                )
            with self.assertRaises(TimeoutError):
                defi._fetch("https://example.com", deadline=time.monotonic() - 1)
            opener.assert_not_called()
        self.assertIsNone(
            defi._NoRedirect().redirect_request(None, None, 301, "", "", "https://other")
        )

    def test_balances_are_not_renewed_by_repeated_failures(self):
        with (
            patch.object(defi, "_recent_balances", {}),
            patch.object(defi.time, "monotonic", side_effect=[0, 30, 61]),
        ):
            self.assertEqual((120, 60), defi._balances_for_display("m", (120, 60)))
            self.assertEqual((120, 60), defi._balances_for_display("m", None))
            self.assertIsNone(defi._balances_for_display("m", None))


if __name__ == "__main__":
    unittest.main()
