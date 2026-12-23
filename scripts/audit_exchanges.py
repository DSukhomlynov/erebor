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
    if offline:
        quotes = {r["id"]: r["quote"] for r in catalogue if r.get("quote")}
        warnings = []
    else:
        quotes, warnings = ex.refresh()
    issues = {w.partition(" · ")[0]: reason(w) for w in warnings}
    rows = []
    for row in catalogue:
        source = row.get("liveSource")
        quote = quotes.get(row["id"])
        result = {"id": row["id"], "venue": row["protocol"], "feed": source, "url": row["url"]}
        if quote:
            result["status"] = "archive" if quote["snapshot"] else "fetched"
            result["type"] = rate_type(row, quote)
            for field in ("at", "rate", "unit", "minAmount", "maxAmount", "promoDays"):
                if quote.get(field) is not None:
                    result[field] = quote[field]
        elif source:
            result["status"] = "missing"
            result["issue"] = issues.get(source, "no matching quote")
        else:
            result["status"] = "manual"
        rows.append(result)
    report = {
        "checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "offline" if offline else "online",
        "totals": dict(Counter(r["status"] for r in rows)),
        "cards": rows,
    }
    if links:
        # The public HTML feeds were already checked in refresh().
        urls = sorted(
            {r[k] for r in catalogue for k in ("url", "infoUrl")} - set(ex._PAGES.values())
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
        for item in report["cards"]:
            status = item["status"]
            if "rate" in item:
                description = f"{item['rate']:g}% {item['unit']}  {item['type']}  {item['at']}"
            else:
                description = item.get("issue", "verify on the exchange")
            print(f"{item['id']:<26} {status:<9} {description}")
        for url, status in links.items():
            print(status, url)
        print(" / ".join(f"{n} {s}" for s, n in report["totals"].items()))
    missing = report["totals"].get("missing", 0)
    return int(args.strict and (missing > 0 or any(s != "HTTP 200" for s in links.values())))


if __name__ == "__main__":
    sys.exit(main())
