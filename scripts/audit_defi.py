"""Audit public DeFi coverage without reading or modifying an Erebor database."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import defi
import defi_sources as src


def check_catalog(markets):
    """Check selector uniqueness, reference URLs, ratings and archive consistency."""
    issues = []
    for field in ("id", "poolId"):
        if len({m[field] for m in markets}) != len(markets):
            issues.append("duplicate " + field)
    selectors = set()
    for m in markets:
        try:
            src.require(str(UUID(m["poolId"])) == m["poolId"])
            src.require(m["kind"] == "defi" and m["assetAddress"])
            address = (
                m.get("spokeAddress")
                or m.get("vaultAddress")
                or m.get("reserveAddress")
                or m["receiptAddress"]
            )
            selector = (m["project"], m["chain"], address, m.get("reserveIndex"))
            src.require(address and selector not in selectors)
            selectors.add(selector)
            src.require(
                len(m["factors"]) == 4
                and m["score"] == sum(int(x) * w for x, w in zip(m["factors"], (3, 3, 2, 2))) / 10
            )
            for link in [m[k] for k in ("url", "infoUrl", "depositUrl", "campaignUrl") if k in m]:
                parts = urlsplit(link)
                src.require(parts.scheme == "https" and parts.hostname and not parts.username)
            src.require((m.get("vaultAddress") or m["poolId"]) in m["url"])
            src.require(m["quote"]["snapshot"] is True)
        except src.INVALID:
            issues.append(m["id"] + " invalid catalogue record")
    return issues


def check_quote(q, live):
    try:
        src.require(q["snapshot"] is not live and q["unit"] in {"APR", "APY"})
        src.require(defi._number(q["rate"]) is not None)
        src.require(0 < src.timestamp(q["at"]) <= time.time() + 300)
        src.require(not live or src.fresh(q["at"]))
        if q["base"] is not None:
            src.require(abs(q["base"] + (q["bonus"] or 0) - q["rate"]) <= 0.0001)
        if q.get("bonus"):
            src.require(q["conditional"] and q["base"] is not None)
        if "publicRate" in q:
            src.require(q["publicUnit"] in {"APR", "APY"} and not q.get("bonusUnverified"))
            src.require(
                abs(
                    src._number(q["publicBase"])
                    + src._number(q["publicBonus"])
                    - src._number(q["publicRate"])
                )
                <= 0.0001
            )
        if q.get("bonusEnd"):
            src.require(q["campaignId"] and q.get("bonus"))
            src.require(
                src.timestamp(q.get("bonusStart", q["at"]))
                <= src.timestamp(q["at"])
                < src.timestamp(q["bonusEnd"])
            )
        for key in ("volume", "available"):
            src.require(q.get(key) is None or defi._usd(q[key]) is not None)
        if q.get("available") is not None and q.get("volume") is not None:
            src.require(q["available"] <= q["volume"])
        return True
    except src.INVALID:
        return False


def verify_pools(markets, key):
    """Check all UUIDs even for markets with a preferred direct rate source."""
    pool_ids = {m["poolId"] for m in markets}
    result = {}
    issues = []
    for name in ("pools", "poolsBorrow"):
        try:
            rows = defi._feed(name, pool_ids, time.monotonic() + 30, key)
        except src.UNAVAILABLE as exc:
            issues.append(name + " " + type(exc).__name__)
            continue
        matches = 0
        for m in markets:
            if m["poolId"] not in rows and name == "poolsBorrow":
                continue  # This endpoint intentionally has partial coverage.
            if defi._match(m, rows.get(m["poolId"])):
                matches += 1
            else:
                issues.append(m["id"] + " missing or ambiguous in " + name)
        result[name] = matches
    return result, issues


def verify_history(markets, key):
    """Request comparable series serially, stopping on an authorization or quota error."""
    host = "https://pro-api.llama.fi/yields/v1/" if key else "https://yields.llama.fi/"
    selected = [m for m in markets if not m.get("localHistoryOnly")]
    issues = []
    matches = 0
    for i, m in enumerate(selected):
        if i:
            time.sleep(1)
        try:
            rows = defi._fetch(
                host + "chart/" + str(UUID(m["poolId"])),
                key=key,
                max_bytes=5_000_000,
                deadline=time.monotonic() + 11,
                timeout=10,
            )
            points = defi.chart_points(rows, m)
            src.require(points and all(p["unit"] == m["quote"]["unit"] for p in points))
            matches += 1
        except HTTPError as exc:
            exc.close()
            issues.append(m["id"] + " history HTTP " + str(exc.code))
            if exc.code in (401, 403, 429):
                issues.append("stopped after refusal or quota error")
                break
        except src.UNAVAILABLE as exc:
            issues.append(m["id"] + " history " + type(exc).__name__)
    return dict(
        compatible=len(selected), verified=matches, local_only=len(markets) - len(selected)
    ), issues


def audit(*, live=False, feeds=False, history=False, cards=False):
    markets = defi.catalog()
    issues = check_catalog(markets)
    if issues:
        return {"issues": issues}
    report = {
        "at": src.iso(),
        "mode": "live" if live else "archive",
        "markets": len(markets),
        "networks": len({m["chain"] for m in markets}),
        "assets": len({m["asset"] for m in markets}),
    }
    if live:
        inventory = {}
        quotes, warnings = defi.refresh(inventory=inventory)
        report["merkl"] = inventory
        if warnings:
            issues.append(f"{len(warnings)} live provider warning(s)")
    else:
        quotes = {m["id"]: m["quote"] for m in markets}
    if cards:
        fields = (
            "at",
            "source",
            "base",
            "bonus",
            "rate",
            "unit",
            "publicBase",
            "publicBonus",
            "publicRate",
            "publicUnit",
            "publicSource",
            "reward",
            "bonusEnd",
            "opportunityId",
            "campaignScan",
            "vaultNet7d",
            "siteApy",
            "siteApr",
            "vaultRewardNow",
            "merklApr",
            "bonusUnverified",
            "statusUnverified",
        )
        report["cards"] = {
            m["id"]: {k: v for k, v in quotes.get(m["id"], {}).items() if k in fields}
            for m in markets
        }
    by_protocol = {}
    for m in markets:
        entry = by_protocol.setdefault(
            m["protocol"], dict(total=0, valid=0, balances=0, campaigns=0, dated=0)
        )
        entry["total"] += 1
        q = quotes.get(m["id"])
        if not check_quote(q, live):
            issues.append(m["id"] + " missing or invalid quote")
            continue
        entry["valid"] += 1
        entry["balances"] += q.get("available") is not None
        entry["campaigns"] += bool(q.get("bonus"))
        entry["dated"] += bool(q.get("bonusEnd"))
    report["protocols"] = by_protocol
    report["sources"] = dict(Counter(q["source"] for q in quotes.values()))
    report["units"] = dict(Counter(q["unit"] for q in quotes.values()))
    report["totals"] = {
        k: sum(entry[k] for entry in by_protocol.values())
        for k in ("total", "valid", "balances", "campaigns", "dated")
    }
    report["flags"] = {
        k: sorted(mid for mid, q in quotes.items() if q.get(k))
        for k in (
            "frozen",
            "withdrawPaused",
            "supplyUnavailable",
            "statusUnverified",
            "deprecated",
            "bonusUnverified",
        )
    }
    key = os.getenv("DEFILLAMA_API_KEY", "").strip() or None
    if feeds:
        report["feeds"], errors = verify_pools(markets, key)
        issues.extend(errors)
    if history:
        report["history"], errors = verify_history(markets, key)
        issues.extend(errors)
    report["issues"] = issues
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="fetch public rates and operational flags instead of the archive",
    )
    parser.add_argument(
        "--feeds",
        action="store_true",
        help="also download both aggregate feeds for independent identity checks",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="also check compatible remote charts (at least one minute)",
    )
    parser.add_argument(
        "--cards", action="store_true", help="include public and accounting rates per market"
    )
    report = audit(**vars(parser.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
