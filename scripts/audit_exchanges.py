"""Report CEX public feed coverage without opening or writing an Erebor database."""

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exchanges as ex

LINK_HOSTS = {
    "whitebit.com",
    "help.whitebit.com",
    "www.bybit.com",
    "bybit-exchange.github.io",
    "www.okx.com",
    "support.kraken.com",
    "www.gate.com",
    "www.bitget.com",
    "www.binance.com",
    "www.mexc.com",
    "www.kucoin.com",
    "www.htx.com",
}


def check_link(url):
    """Only test HTTP reachability. An HTTP 200 never proves an offer is open."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in LINK_HOSTS:
        return "unapproved link"
    request = Request(url, headers={"User-Agent": "Erebor public product link check"})
    try:
        with build_opener(ex._NoRedirect()).open(request, timeout=8) as reply:
            return f"HTTP {reply.status}"
    except HTTPError as exc:
        exc.close()
        return f"HTTP {exc.code}"
    except (HTTPException, OSError):
        return "network error"


def reason(message):
    if match := re.search(r"HTTP (\d+)", message):
        return f"HTTP {match[1]}"
    if "устарел" in message:
        return "stale or invalid timestamp"
    if "условий" in message:
        return "product or terms unconfirmed"
    return "feed unavailable"


def rate_type(row, quote):
    if quote.get("indicative"):
        return "borrower reference"
    if row["term"]:
        return f"fixed term, {row['term']} d"
    if quote.get("conditional"):
        return "conditional maximum"
    return "flexible estimate"


def audit(*, offline=False, links=False):
    if offline and links:
        raise ValueError("Link checking needs network access.")
    catalogue = ex.catalog()
    inventory = {"feeds": [], "candidates": []}
    if offline:
        quotes = {r["id"]: r["quote"] for r in catalogue if r.get("quote")}
        warnings = []
    else:
        quotes, warnings = ex.refresh(scan=True, inventory=inventory)
    issues = {w.partition(" · ")[0]: reason(w) for w in warnings}
    rows = []
    for row in catalogue:
        source = row.get("liveSource")
        quote = quotes.get(row["id"])
        result = {
            "id": row["id"],
            "venue": row["protocol"],
            "asset": row["asset"],
            "feed": source,
            "url": row["url"],
        }
        if quote:
            result["status"] = "archive" if quote["snapshot"] else "fetched"
            result["type"] = rate_type(row, quote)
            result["coverage"] = ex.coverage(row, quote)
            result["amountLimits"] = (
                "public" if quote.get("maxAmount") is not None else "check terms"
            )
            for field in (
                "at",
                "rate",
                "unit",
                "base",
                "bonus",
                "minAmount",
                "maxAmount",
                "promoDays",
                "source",
                "previousBonusReported",
                "apiBase",
                "crossCheck",
                "storefrontRate",
                "listingRate",
            ):
                if quote.get(field) is not None:
                    result[field] = quote[field]
        elif source:
            result["status"] = "missing"
            result["issue"] = issues.get(source, "no matching quote")
        else:
            result["status"] = "manual"
            result["issue"] = (
                "mixed flexible/fixed offer"
                if row["protocol"] in ("Gate", "Bitget")
                else "verify flexible terms on the exchange"
            )
        rows.append(result)
    for feed in inventory["feeds"]:
        feed["issues"] = [reason(message) for message in feed.pop("warnings")]
    by_venue = {}
    for row in rows:
        stats = by_venue.setdefault(row["venue"], Counter())
        stats[row["status"]] += 1
        if row["status"] == "fetched":
            stats[row["coverage"]] += 1
    report = {
        "checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "offline" if offline else "online",
        "totals": dict(Counter(r["status"] for r in rows)),
        "coverage": dict(Counter(r["coverage"] for r in rows if r["status"] == "fetched")),
        "venues": by_venue,
        "feeds": inventory["feeds"],
        "candidates": inventory["candidates"],
        "scope": "Public offers only. Candidates need product, region and eligibility review. "
        "Discovery is limited to recognized products in the retrieved pages.",
        "cards": rows,
    }
    if links:
        # The public HTML feeds were already checked in refresh().
        urls = sorted(
            {r[k] for r in catalogue for k in ("url", "infoUrl")}
            - {feed["url"] for feed in inventory["feeds"]}
            - set(ex._PAGES.values())
        )
        with ThreadPoolExecutor(max_workers=3) as pool:
            report["additionalLinks"] = dict(zip(urls, pool.map(check_link, urls)))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--offline", action="store_true", help="List bundled snapshots without network access"
    )
    mode.add_argument(
        "--links", action="store_true", help="Check additional official product and help links"
    )
    parser.add_argument("--json", action="store_true", help="Write a machine-readable report")
    parser.add_argument(
        "--strict", action="store_true", help="Exit 1 on missing monitored rates or failed links"
    )
    args = parser.parse_args(argv)
    report = audit(offline=args.offline, links=args.links)
    links = report.get("additionalLinks", {})
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(report["checkedAt"], report["mode"])
        print(report["scope"])
        for item in report["cards"]:
            status = item["status"]
            if "rate" in item:
                description = (
                    f"{item['rate']:g}% {item['unit']}  {item['type']}  "
                    f"{item['coverage']}  {item['at']}"
                )
                if "maxAmount" in item:
                    description += f"  max {item['maxAmount']:g} {item['asset']}"
                if "promoDays" in item:
                    description += f"  promotion {item['promoDays']} d"
                if item.get("crossCheck"):
                    description += f"  {item['crossCheck']}"
            else:
                description = item.get("issue", "verify on the exchange")
            print(f"{item['id']:<26} {status:<9} {description}")
        for feed in report["feeds"]:
            if feed["issues"]:
                print(feed["feed"], ", ".join(feed["issues"]))
        for item in report["candidates"]:
            print("Review only", item["venue"], item["asset"], item["url"])
        for url, status in links.items():
            print(status, url)
        if report["coverage"]:
            print("Live coverage", dict(report["coverage"]))
        print(" / ".join(f"{n} {s}" for s, n in report["totals"].items()))
    missing = report["totals"].get("missing", 0)
    return int(args.strict and (missing > 0 or any(s != "HTTP 200" for s in links.values())))


if __name__ == "__main__":
    sys.exit(main())
