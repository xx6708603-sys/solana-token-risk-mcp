"""Five-factor token risk scoring (0-100, higher = riskier).

Pure standard library. This module is importable on its own: feed it a list
of hourly closing prices plus market-cap / liquidity / holder-concentration
inputs and it returns a total score, a letter grade, per-factor subscores,
and plain-language warnings.

Weights: volatility 30, liquidity 25, market cap 15, drawdown 15,
holder concentration 15.

Educational use only. A score is a heuristic summary of a price window,
not a prediction and not investment advice.
"""
from __future__ import annotations

import math
import statistics

HOURS_PER_YEAR = 24 * 365


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def grade_for_score(score: float) -> str:
    """Letter grade: A < 25, B < 45, C < 65, D < 85, otherwise F."""
    if score < 25:
        return "A"
    if score < 45:
        return "B"
    if score < 65:
        return "C"
    if score < 85:
        return "D"
    return "F"


def annualized_volatility(prices: list[float]) -> float:
    """Annualized volatility from hourly log returns (population stdev)."""
    rets = [
        math.log(prices[i] / prices[i - 1])
        for i in range(1, len(prices))
        if prices[i - 1] > 0 and prices[i] > 0
    ]
    if len(rets) < 2:
        return 0.0
    return statistics.pstdev(rets) * math.sqrt(HOURS_PER_YEAR)


def max_drawdown(prices: list[float]) -> float:
    """Worst peak-to-trough decline in the window, as a negative fraction."""
    peak = -math.inf
    worst = 0.0
    for p in prices:
        peak = max(peak, p)
        if peak > 0:
            worst = min(worst, p / peak - 1.0)
    return worst


def score_token(
    prices: list[float],
    market_cap_usd: float,
    liquidity_usd: float,
    top10_holder_share: float | None,
    *,
    liquidity_is_proxy: bool = False,
) -> dict:
    """Score one token.

    prices: hourly closing prices, oldest first (at least 2 points).
    market_cap_usd / liquidity_usd: current USD values, must be > 0.
    top10_holder_share: fraction of supply held by the top 10 holders
        (0-1), or None when unavailable. None is scored neutrally (0.5)
        and flagged in the warnings instead of inventing a number.
    liquidity_is_proxy: set True when liquidity_usd is a stand-in such as
        24h trading volume rather than actual pool liquidity.
    """
    if len(prices) < 2:
        raise ValueError("prices must contain at least 2 points")
    if any(p <= 0 for p in prices):
        raise ValueError("all prices must be > 0")
    if market_cap_usd <= 0:
        raise ValueError("market_cap_usd must be > 0")
    if liquidity_usd <= 0:
        raise ValueError("liquidity_usd must be > 0")
    if top10_holder_share is not None and not 0.0 <= top10_holder_share <= 1.0:
        raise ValueError("top10_holder_share must be in [0, 1] or None")

    vol = annualized_volatility(prices)
    dd = max_drawdown(prices)

    # Each subscore is 0 (calm) .. 1 (extreme); anchors are documented so
    # users can judge whether the calibration fits their own use.
    f_vol = _clamp(vol / 2.5)  # 250% annualized vol -> max
    f_liq = _clamp(1 - math.log10(max(liquidity_usd, 1.0)) / 8)  # $100M -> 0
    f_mcap = _clamp(1 - math.log10(max(market_cap_usd, 1.0)) / 11)  # $100B -> 0
    f_dd = _clamp(abs(dd) / 0.8)  # -80% drawdown -> max
    if top10_holder_share is None:
        f_conc = 0.5
    else:
        f_conc = _clamp((top10_holder_share - 0.1) / 0.6)  # 70% top-10 -> max

    score = round(30 * f_vol + 25 * f_liq + 15 * f_mcap + 15 * f_dd + 15 * f_conc, 1)

    warnings: list[str] = []
    if f_vol > 0.6:
        warnings.append(
            "Very high volatility: the price swings hard, so fixed grid bands "
            "get crossed constantly and stop-outs trigger often."
        )
    if f_liq > 0.5:
        warnings.append(
            "Thin liquidity: your own trades can move the price, and backtest "
            "fills at quoted prices are likely optimistic."
        )
    if liquidity_is_proxy:
        warnings.append(
            "Liquidity figure is a proxy (24h trading volume), not measured "
            "pool liquidity; treat the liquidity subscore as approximate."
        )
    if f_mcap > 0.5:
        warnings.append(
            "Small market cap: prices of small tokens are easier to move and "
            "harder to exit during stress."
        )
    if f_dd > 0.5:
        warnings.append(
            "Deep drawdown inside the window: strategies that buy the dip "
            "deploy capital early and ride the fall."
        )
    if top10_holder_share is None:
        warnings.append(
            "Holder concentration unavailable from the data source; scored "
            "neutrally (0.5). A concentrated holder base would raise the score."
        )
    elif f_conc > 0.5:
        warnings.append(
            "Top 10 holders control a large share of supply: one wallet "
            "selling can gap the price through any grid."
        )
    if not warnings:
        warnings.append("No single dominant risk factor in this window.")

    return {
        "score": score,
        "grade": grade_for_score(score),
        "factors": {
            "volatility": {
                "annualized": round(vol, 4),
                "weight": 30,
                "subscore": round(f_vol, 3),
            },
            "liquidity": {
                "usd": liquidity_usd,
                "is_proxy": liquidity_is_proxy,
                "weight": 25,
                "subscore": round(f_liq, 3),
            },
            "market_cap": {
                "usd": market_cap_usd,
                "weight": 15,
                "subscore": round(f_mcap, 3),
            },
            "drawdown": {
                "max_drawdown": round(dd, 4),
                "weight": 15,
                "subscore": round(f_dd, 3),
            },
            "holder_concentration": {
                "top10_share": top10_holder_share,
                "weight": 15,
                "subscore": round(f_conc, 3),
            },
        },
        "warnings": warnings,
    }
