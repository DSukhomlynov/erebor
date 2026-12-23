"""The public audit must run offline by default and fail safely on malformed feeds."""

import gzip
import io
import json
import os
import time
import unittest
from email.utils import formatdate
from unittest.mock import patch
from urllib.error import HTTPError

import defi
import defi_sources as src
from scripts import audit_defi as audit


class AuditTests(unittest.TestCase):
    def test_default_is_offline_and_flags_real_ambiguities(self):
        with patch.object(defi, "_fetch", side_effect=AssertionError):
            report = audit.audit()
        self.assertFalse(report["issues"])
        self.assertEqual(76, report["totals"]["valid"])
        self.assertEqual({"APR": 46, "APY": 30}, report["units"])
        self.assertEqual(2, len(report["flags"]["deprecated"]))
        self.assertEqual(2, len(report["flags"]["statusUnverified"]))

    def test_ambiguous_uuid_and_invalid_rate(self):
        m = defi.catalog()[0]
        with patch.object(defi, "catalog", return_value=[m, m]):
            self.assertTrue(audit.audit()["issues"])
        self.assertFalse(audit.check_quote(m["quote"] | {"rate": False}, False))
        self.assertFalse(audit.check_quote(None, True))

    def test_partial_feed_and_absent_public_history(self):
        m = defi.catalog()[0]
        with patch.object(defi, "_fetch", side_effect=[[{}, None], {}, TimeoutError()]):
            stats, issues = audit.verify_pools([m], None)
            self.assertEqual(0, stats["pools"])
            self.assertEqual(2, len(issues))
            history, issues = audit.verify_history([m], None)
            self.assertEqual(0, history["verified"])
            self.assertTrue(issues)

    def test_quota_stops_history_and_sanitizes_exception(self):
        error = HTTPError("example", 429, "private diagnostic", {}, None)
        with patch.object(defi, "_fetch", side_effect=error) as remote:
            _, issues = audit.verify_history(defi.catalog(), None)
        self.assertEqual(1, remote.call_count)
        self.assertNotIn("private diagnostic", str(issues))

    def test_live_can_report_sanitized_issues_without_editing_snapshot(self):
        m = defi.catalog()[0]
        with (
            patch.object(defi, "catalog", return_value=[m]),
            patch.object(defi, "refresh", return_value=({}, ["internal data"])),
            patch.object(
                defi, "_fetch", side_effect=[[], [], [dict(timestamp=src.iso(), apy=1, apyBase=1)]]
            ),
        ):
            report = audit.audit(live=True, history=True, feeds=True)
        self.assertTrue(report["issues"])
        self.assertEqual(1, report["history"]["verified"])
        self.assertNotIn("internal data", str(report))
        self.assertTrue(m["quote"]["snapshot"])

    def test_cli_and_complete_primary_feed(self):
        m = defi.catalog()[0]
        row = dict(
            pool=m["poolId"],
            chain=m["chain"],
            symbol=m["feedSymbol"],
            project=m["project"],
            underlyingTokens=[m["assetAddress"]],
            poolMeta=m.get("feedMeta"),
        )
        quote = m["quote"] | dict(snapshot=False, base=None, bonus=None, at=src.iso())
        with (
            patch.object(defi, "catalog", return_value=[m]),
            patch.object(defi, "refresh", return_value=({m["id"]: quote}, [])),
            patch.object(defi, "_fetch", return_value=[row]),
            patch("sys.argv", ["audit_defi.py", "--live", "--feeds"]),
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            self.assertEqual(0, audit.main())
        report = json.loads(output.getvalue())
        self.assertEqual({"pools": 1, "poolsBorrow": 1}, report["feeds"])
        self.assertEqual(1, report["totals"]["valid"])

    def test_history_skips_local_only_and_recovers_after_one_missing_pool(self):
        m = defi.catalog()
        error = HTTPError("example", 404, "missing", {}, None)
        with (
            patch.object(
                defi, "_fetch", side_effect=[error, [dict(timestamp=src.iso(), apy=2, apyBase=2)]]
            ),
            patch.object(audit.time, "sleep") as sleep,
        ):
            totals, issues = audit.verify_history([m[0], m[1], m[12]], None)
        self.assertEqual(dict(compatible=2, verified=1, local_only=1), totals)
        self.assertEqual(1, len(issues))
        sleep.assert_called_once_with(1)


class MoreProviderTests(unittest.TestCase):
    def test_pro_key_is_a_header_and_http_date_is_fresh(self):
        stream = io.BytesIO(b'{"data":[]}')
        stream.headers = {"Date": formatdate(usegmt=True)}
        url = "https://pro-api.llama.fi/yields/v1/pools"
        with patch.object(defi, "build_opener") as opener:
            opener.return_value.open.return_value = stream
            response = defi._fetch(url, deadline=time.monotonic() + 2, key="sentinel")
        self.assertEqual([], response)
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual("sentinel", request.get_header("X-api-key"))
        self.assertEqual(url, request.full_url)

    def test_no_archive_when_morpho_and_aggregate_are_down(self):
        m = next(
            m for m in defi.catalog() if m["project"] == "morpho-blue" and not m.get("merklId")
        )
        with (
            patch.object(defi, "catalog", return_value=[m]),
            patch.object(defi, "_recent_balances", {}),
            patch.object(defi, "_fetch", side_effect=TimeoutError()),
            patch.object(defi, "_morpho_allowed", return_value=True),
        ):
            quotes, warnings = defi.refresh()
        self.assertFalse(quotes)
        self.assertTrue(warnings)

    def test_gzip_graphql_payload_and_data_envelope(self):
        for payload, raw in [(dict(query="{ ok }"), False), (None, True)]:
            stream = io.BytesIO(gzip.compress(json.dumps({"data": {"ok": True}}).encode()))
            stream.headers = {"Content-Encoding": "gzip", "Age": "0"}
            with patch.object(defi, "build_opener") as opener:
                opener.return_value.open.return_value = stream
                data = defi._fetch(
                    "https://example.org", deadline=time.monotonic() + 1, raw=raw, payload=payload
                )
                self.assertEqual({"data": {"ok": True}} if raw else {"ok": True}, data)
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.data, json.dumps(payload).encode() if payload else None)

    def test_expired_read_budget_and_error_status(self):
        for status, clock, error in [
            ("error", [0, 1, 2], ValueError),
            ("success", [0, 10], TimeoutError),
        ]:
            data = io.BytesIO(json.dumps({"status": status, "data": {}}).encode())
            data.headers = {}
            with (
                patch.object(defi, "build_opener") as opener,
                patch.object(defi.time, "monotonic", side_effect=clock),
                self.assertRaises(error),
            ):
                opener.return_value.open.return_value = data
                defi._fetch("https://example.org", deadline=5)

    def test_refusal_closes_the_unread_response_stream(self):
        stream = io.BytesIO(b"private")
        error = HTTPError("example", 403, "unavailable", {}, stream)
        with patch.object(defi, "build_opener") as opener:
            opener.return_value.open.side_effect = error
            with self.assertRaises(HTTPError):
                defi._fetch("https://example.org", deadline=time.monotonic() + 1)
        self.assertTrue(stream.closed)

    def test_http_status_not_remote_body(self):
        def denied(*args, **kwargs):
            raise HTTPError("example", 403, "redacted detail", {}, None)

        with (
            patch.object(defi, "_fetch", side_effect=denied),
            patch.object(defi, "catalog", return_value=[]),
        ):
            quotes, warnings = defi.refresh()
        self.assertFalse(quotes)
        self.assertIn("403", str(warnings))
        self.assertNotIn("redacted detail", str(warnings))

    def test_morpho_selectors_and_ceiling(self):
        m = next(m for m in defi.catalog() if m["project"] == "morpho-blue")
        with self.assertRaises(ValueError):
            defi._selector(m | {"vaultAddress": "../other"})
        with self.assertRaises(ValueError):
            defi._morpho_balances(m | {"assetAddress": "bad"}, 1)
        metadata = {"chain_id": defi._CHAINS[m["chain"]], "address": m["vaultAddress"]}
        with patch.object(
            defi, "_fetch", return_value=metadata | dict(lookback="one_day", apy=0.03)
        ):
            self.assertIsNone(defi._morpho_native(m, 1))
        for free, total in [(2, 1), (1, 10**60)]:
            state = metadata | dict(total_assets=total, withdrawable_assets=free)
            price = metadata | dict(address=m["assetAddress"], timestamp=time.time(), price=1)
            with patch.object(defi, "_fetch", side_effect=[state, price]):
                self.assertIsNone(defi._morpho_balances(m, 1))

    def test_morpho_refresh_throttle_and_direct_balances(self):
        with (
            patch.object(defi, "_next_morpho", 0),
            patch.object(defi.time, "monotonic", side_effect=[0, 50, 60]),
        ):
            self.assertTrue(defi._morpho_allowed())
            self.assertFalse(defi._morpho_allowed())
            self.assertTrue(defi._morpho_allowed())
        m = next(
            m for m in defi.catalog() if m["project"] == "morpho-blue" and not m.get("merklId")
        )
        row = dict(
            pool=m["poolId"],
            project=m["project"],
            symbol=m["feedSymbol"],
            chain=m["chain"],
            underlyingTokens=[m["assetAddress"]],
            apy=4,
            apyBase=4,
            tvlUsd=250,
        )
        with (
            patch.dict(os.environ, {"DEFILLAMA_API_KEY": ""}),
            patch.object(defi, "catalog", return_value=[m]),
            patch.object(defi, "_morpho_allowed", return_value=True),
            patch.object(defi, "_recent_balances", {}),
            patch.object(defi.campaigns, "scan", return_value=({}, 1, True)),
            patch.object(defi, "_morpho_balances", return_value=(245, 7)),
            patch.object(defi, "_fetch", return_value=[row]),
        ):
            quotes, warnings = defi.refresh()
        self.assertFalse(warnings)
        q = quotes[m["id"]]
        self.assertEqual((245, 7, "Morpho"), (q["volume"], q["available"], q["liquiditySource"]))


if __name__ == "__main__":
    unittest.main()
