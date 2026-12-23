"""Compare Fluid EVM and Jupiter lending lists with the rated catalogue, read-only.

New receipts are review candidates, even when the underlying mint is already
tracked. Symbols are discovery hints only. No candidate becomes a rated market.
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import defi
import defi_sources as src


def inspect(chain, markets, rows):
    report = dict(expected=len(markets), received=len(rows), tracked={}, candidates=[], issues=[])
    for market in markets:
        try:
            quote = src._fluid_row(market, rows, strict=False)
            report["tracked"][market["id"]] = quote
            if quote.get("bonusUnverified"):
                report["issues"].append(market["id"] + " incomplete rewards")
        except src.INVALID:
            report["issues"].append(market["id"] + " missing or ambiguous native quote")
    report["candidates"] = src.fluid_candidates(chain, markets, rows, report["issues"])
    return report


def audit():
    groups = {}
    for m in defi.catalog():
        if m["project"] in ("fluid-lending", "jupiter-lend") and m["chain"] != "Sui":
            groups.setdefault(m["chain"], []).append(m)
    deadline = time.monotonic() + 20

    def check(chain):
        try:
            rows = src._fluid_tokens(src._CHAIN[chain], defi._fetch, deadline)
            return inspect(chain, groups[chain], rows)
        except src.UNAVAILABLE as exc:
            return {"expected": len(groups[chain]), "issues": [type(exc).__name__]}

    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(groups, pool.map(check, groups)))


if __name__ == "__main__":
    report = audit()
    print(json.dumps(report, indent=2))
    raise SystemExit(int(any(entry["issues"] for entry in report.values())))
