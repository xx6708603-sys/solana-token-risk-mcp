"""Minimal CoinGecko public-API client (standard library only).

Uses the keyless public endpoints under https://api.coingecko.com/api/v3.
The public tier is rate-limited (roughly 5-15 calls/minute depending on
load); failures raise CoinGeckoError with the HTTP status or network
reason instead of returning invented data.

Note on coverage: the public API exposes price history, market cap and
24h volume, but not DEX pool liquidity or holder concentration. Callers
must treat 24h volume as a liquidity proxy and concentration as
unavailable in live mode.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.coingecko.com/api/v3"
TIMEOUT_SECONDS = 15
USER_AGENT = "solana-token-risk-mcp/0.1 (educational; stdlib urllib)"


class CoinGeckoError(RuntimeError):
    """Raised when the CoinGecko API cannot provide the requested data."""


def _get_json(path: str, params: dict) -> object:
    url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        hint = " (rate limited; wait and retry)" if e.code == 429 else ""
        raise CoinGeckoError(f"CoinGecko HTTP {e.code} for {path}{hint}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise CoinGeckoError(f"CoinGecko request failed for {path}: {e}") from e
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise CoinGeckoError(f"CoinGecko returned invalid JSON for {path}: {e}") from e


def fetch_hourly_prices(coingecko_id: str, days: int = 30) -> list[float]:
    """Hourly closing prices for the last `days` days via market_chart.

    Returns prices oldest-first. Raises CoinGeckoError on HTTP errors
    (including 429 rate limits), network failures, invalid JSON, or a
    payload with fewer than 2 usable price points.
    """
    data = _get_json(
        f"/coins/{urllib.parse.quote(coingecko_id)}/market_chart",
        {"vs_currency": "usd", "days": days},
    )
    if not isinstance(data, dict) or "prices" not in data:
        raise CoinGeckoError(f"unexpected market_chart payload for {coingecko_id!r}")
    prices = [float(p[1]) for p in data["prices"] if len(p) >= 2 and float(p[1]) > 0]
    if len(prices) < 2:
        raise CoinGeckoError(f"not enough price points for {coingecko_id!r}")
    return prices


def fetch_market_data(coingecko_id: str) -> dict:
    """Market cap and 24h volume via coins/markets.

    Returns {market_cap_usd, volume_24h_usd, symbol, name}. Raises
    CoinGeckoError when the API fails or has no complete row for the id.
    """
    data = _get_json(
        "/coins/markets",
        {"vs_currency": "usd", "ids": coingecko_id},
    )
    if not isinstance(data, list) or not data:
        raise CoinGeckoError(f"CoinGecko has no market data for id {coingecko_id!r}")
    row = data[0]
    market_cap = row.get("market_cap")
    volume_24h = row.get("total_volume")
    if not market_cap or not volume_24h:
        raise CoinGeckoError(f"incomplete market data for {coingecko_id!r}")
    return {
        "market_cap_usd": float(market_cap),
        "volume_24h_usd": float(volume_24h),
        "symbol": str(row.get("symbol", "")).upper(),
        "name": row.get("name", coingecko_id),
    }
