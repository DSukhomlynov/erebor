"""Public spot prices, keyed by exact CoinGecko IDs rather than ticker searches.

An asset-wide price is a signal to investigate, not a redemption price, local
pool quote, exchange rate for the ledger or evidence of a bridge's solvency.
https://docs.coingecko.com/reference/simple-price
"""

from __future__ import annotations

import json
import math
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

# USD and EUR pairs come from a single response. EUR assets never use USD as par.
IDS = {
    "USDC": "usd-coin",
    "USDT": "tether",
    "USDT0": "usdt0",
    "PYUSD": "paypal-usd",
    "USDG": "global-dollar",
    "USDS": "usds",
    "DAI": "dai",
    "EURC": "euro-coin",
    "RLUSD": "ripple-usd",
    "EURCV": "societe-generale-forge-eurcv",
    "GHO": "gho",
    "USDtb": "usdtb",
    "AUSD": "agora-dollar",
    "USD0": "usual-usd",
    "USDsui": "usdsui",
    "USDGO": "usdgo",
    "USDe": "ethena-usde",
    "USDD": "usdd",
}
EURO = frozenset({"EURC", "EURCV"})
MAX_SOURCE_AGE = 3600
MAX_DISPLAY_AGE = 5400


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def parse(raw, now):
    if not isinstance(raw, dict):
        raise ValueError("Malformed price feed")
    out = {}
    for symbol, identifier in IDS.items():
        quote = raw.get(identifier)
        if not isinstance(quote, dict):
            continue
        currency = "EUR" if symbol in EURO else "USD"
        value = quote.get(currency.lower())
        at = quote.get("last_updated_at")
        if (
            type(value) in (float, int)
            and 0 < value <= 100
            and math.isfinite(value)
            and type(at) is int
            and now - MAX_SOURCE_AGE <= at <= now + 120
        ):
            out[symbol] = {
                "price": value,
                "currency": currency,
                "deviation": round((value - 1) * 100, 6),
                "timestamp": at,
                "source": "CoinGecko",
                "coinId": identifier,
            }
    return out


def refresh():
    params = urlencode(
        {
            "ids": ",".join(IDS.values()),
            "vs_currencies": "usd,eur",
            "include_last_updated_at": "true",
            "precision": "full",
        },
        safe=",",
    )
    request = Request(
        "https://api.coingecko.com/api/v3/simple/price?" + params,
        headers={"Accept": "application/json", "User-Agent": "EREBOR/0.2"},
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=9) as response:
            body = response.read(65537)
    except HTTPError as exc:
        exc.close()
        raise
        if len(body) > 65536:
            raise ValueError("Oversized price response")
    return parse(json.loads(body), time.time())
