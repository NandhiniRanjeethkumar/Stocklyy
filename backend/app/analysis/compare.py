"""Side-by-side multi-company comparison helper reusing existing agent analyzers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
from typing import Any

import pandas as pd

from ..data import company, fundamentals as fund_data, macro as macro_data, news as news_data, prices
from ..stocks import PERIOD_DAYS, find_stock, provider_symbol
from .fundamentals import analyze_fundamentals
from .news_sentiment import analyze_news_sentiment
from .risk import analyze_risk
from .technical import MIN_REQUIRED_DAYS, analyze_technical

log = logging.getLogger(__name__)

_WEIGHTS = {
    "technical": 0.30,
    "fundamental": 0.30,
    "sentiment": 0.25,
    "risk": 0.15,
}


def _safe_float(val: Any, digits: int | None = None) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return round(f, digits) if digits is not None else f


def _downsample_return_series(close: pd.Series, max_points: int = 80) -> list[dict[str, Any]]:
    if len(close) < 1:
        return []
    first = float(close.iloc[0])
    if first == 0:
        return []
    step = max(1, len(close) // max_points)
    indices = list(range(0, len(close), step))
    if indices[-1] != len(close) - 1:
        indices.append(len(close) - 1)
    return [
        {
            "date": close.index[i].strftime("%Y-%m-%d"),
            "return_pct": round((float(close.iloc[i]) / first - 1.0) * 100.0, 2),
            "close": round(float(close.iloc[i]), 2),
        }
        for i in indices
    ]


def _analyze_one_stock(market: str, ticker: str, period: str, days: int) -> dict[str, Any]:
    stock = find_stock(market, ticker)
    company_name = stock["company_name"] if stock else ticker
    currency = "INR" if market in {"NSE", "BSE"} else "USD"
    sector = None
    industry = None
    warnings: list[str] = []

    profile_payload: dict[str, Any] | None = None
    try:
        prof = company.get_profile(market, ticker)
        profile_payload = prof.payload
        company_name = prof.payload.get("name") or company_name
        currency = prof.payload.get("currency") or currency
        sector = prof.payload.get("sector")
        industry = prof.payload.get("industry")
    except Exception as exc:
        log.debug("Compare profile skipped for %s %s: %s", market, ticker, exc)

    price_data = None
    latest_close = None
    day_change_pct = None
    period_return_pct = None
    return_series: list[dict[str, Any]] = []
    tech_dict: dict[str, Any] | None = None

    try:
        price_data = prices.get_prices(market, ticker, days)
        frame = price_data.frame
        window = frame[frame.index >= frame.index[-1] - pd.Timedelta(days=days)]
        close = window["close"].dropna()
        if len(close) >= 1:
            latest_close = round(float(close.iloc[-1]), 2)
            return_series = _downsample_return_series(close)
            if len(close) >= 2 and float(close.iloc[-2]) != 0:
                day_change_pct = round((float(close.iloc[-1]) / float(close.iloc[-2]) - 1.0) * 100.0, 2)
            if float(close.iloc[0]) != 0:
                period_return_pct = round((float(close.iloc[-1]) / float(close.iloc[0]) - 1.0) * 100.0, 2)
        if len(frame["close"].dropna()) >= MIN_REQUIRED_DAYS:
            tech_dict = analyze_technical(
                price_data, days, market=market, ticker=ticker, period_label=period
            ).to_dict()
    except Exception as exc:
        warnings.append(f"Price/technical data unavailable ({exc}).")

    fund_dict: dict[str, Any] | None = None
    try:
        head = fund_data.get_fundamentals(market, ticker)
        stmts = None
        try:
            stmts = company.get_statements(market, ticker).payload
        except Exception:
            pass
        fund_dict = analyze_fundamentals(
            market, ticker, statements=stmts, headline=head, profile=profile_payload, peers_override=[]
        ).to_dict()
    except Exception as exc:
        warnings.append(f"Fundamentals unavailable ({exc}).")

    risk_dict: dict[str, Any] | None = None
    if price_data is not None:
        try:
            bench = None
            try:
                bench = prices.get_benchmark(market, days)
            except Exception:
                pass
            vol_idx = None
            try:
                vol_idx = macro_data.get_volatility_index(market)
            except Exception:
                pass
            risk_dict = analyze_risk(
                price_data,
                days,
                benchmark=bench,
                vol_index=vol_idx,
                profile=profile_payload,
                fundamentals_analysis=fund_dict,
                technical_analysis=tech_dict,
                period_label=period,
            ).to_dict()
        except Exception as exc:
            warnings.append(f"Risk metrics unavailable ({exc}).")

    news_dict: dict[str, Any] | None = None
    try:
        nd = news_data.get_news(market, ticker, company_name)
        news_dict = analyze_news_sentiment(
            nd, days, market=market, ticker=ticker, company_name=company_name, period_label=period
        ).to_dict()
    except Exception as exc:
        warnings.append(f"News sentiment unavailable ({exc}).")

    hm = (fund_dict or {}).get("headline_metrics") or {}
    ind = (tech_dict or {}).get("indicators") or {}
    rm = (risk_dict or {}).get("metrics") or {}

    agent_scores = {
        "technical": _safe_float((tech_dict or {}).get("score"), 2),
        "fundamental": _safe_float((fund_dict or {}).get("score"), 2),
        "sentiment": _safe_float((news_dict or {}).get("score"), 2),
        "risk": _safe_float((risk_dict or {}).get("score"), 2),
    }
    weighted_sum = 0.0
    weight_total = 0.0
    for key, w in _WEIGHTS.items():
        s = agent_scores[key]
        if s is not None:
            weighted_sum += s * w
            weight_total += w
    composite_score = round(weighted_sum / weight_total, 2) if weight_total > 0 else None

    return {
        "market": market,
        "ticker": ticker,
        "symbol": provider_symbol(market, ticker),
        "company_name": company_name,
        "sector": sector,
        "industry": industry,
        "currency": currency,
        "latest_close": latest_close,
        "day_change_pct": day_change_pct,
        "period_return_pct": period_return_pct,
        "composite_score": composite_score,
        "scores": {
            "technical": agent_scores["technical"],
            "fundamental": agent_scores["fundamental"],
            "sentiment": agent_scores["sentiment"],
            "risk": agent_scores["risk"],
            "technical_signal": (tech_dict or {}).get("trend_signal"),
            "fundamental_stance": (fund_dict or {}).get("stance"),
            "sentiment_label": (news_dict or {}).get("label"),
            "risk_label": (risk_dict or {}).get("label"),
        },
        "fundamentals": {
            "market_cap": _safe_float(hm.get("market_cap") or (profile_payload or {}).get("market_cap")),
            "trailing_pe": _safe_float(hm.get("trailing_pe"), 2),
            "price_to_book": _safe_float(hm.get("price_to_book"), 2),
            "roe": _safe_float(hm.get("roe"), 4),
            "net_margin": _safe_float(hm.get("net_margin"), 4),
            "revenue_growth": _safe_float(hm.get("revenue_growth"), 4),
            "debt_to_equity": _safe_float(hm.get("debt_to_equity"), 2),
        },
        "technical": {
            "rsi14": _safe_float(ind.get("rsi14"), 2),
            "macd_hist": _safe_float(ind.get("macd_hist"), 3),
            "sma50": _safe_float(ind.get("sma50"), 2),
            "sma200": _safe_float(ind.get("sma200"), 2),
        },
        "risk": {
            "annual_volatility": _safe_float(rm.get("annual_volatility"), 4),
            "max_drawdown": _safe_float(rm.get("max_drawdown"), 4),
            "var95_1d": _safe_float(rm.get("var95_1d"), 4),
            "beta": _safe_float(rm.get("beta"), 2),
            "sharpe_ratio": _safe_float(rm.get("sharpe_ratio"), 2),
        },
        "return_series": return_series,
        "warnings": warnings,
    }


def _pick_extreme(
    rows: list[dict[str, Any]],
    getter,
    *,
    minimize: bool = False,
    positive_only: bool = False,
) -> dict[str, Any] | None:
    best_row = None
    best_val = None
    for row in rows:
        val = getter(row)
        if val is None:
            continue
        if positive_only and val <= 0:
            continue
        if best_val is None or (val < best_val if minimize else val > best_val):
            best_val = val
            best_row = row
    if best_row is None:
        return None
    return {
        "ticker": best_row["ticker"],
        "market": best_row["market"],
        "company_name": best_row["company_name"],
        "value": best_val,
    }


def compare_stocks(targets: list[tuple[str, str]], period: str) -> dict[str, Any]:
    """Compare 2-5 unique stocks across return series, fundamentals, technicals, risk, and sentiment."""
    unique: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for m, t in targets:
        key = (m, t)
        if key not in seen:
            seen.add(key)
            unique.append(key)
    if len(unique) < 2:
        raise ValueError("Select at least 2 different stocks to compare.")

    days = PERIOD_DAYS[period]
    with ThreadPoolExecutor(max_workers=min(len(unique), 4)) as pool:
        futures = [pool.submit(_analyze_one_stock, m, t, period, days) for m, t in unique]
        stocks = [f.result() for f in futures]

    highlights = {
        "top_return": _pick_extreme(stocks, lambda r: r.get("period_return_pct")),
        "highest_composite": _pick_extreme(stocks, lambda r: r.get("composite_score")),
        "strongest_fundamentals": _pick_extreme(stocks, lambda r: r["scores"].get("fundamental")),
        "lowest_volatility": _pick_extreme(stocks, lambda r: r["risk"].get("annual_volatility"), minimize=True),
        "lowest_pe": _pick_extreme(
            stocks, lambda r: r["fundamentals"].get("trailing_pe"), minimize=True, positive_only=True
        ),
    }

    return {
        "period": period,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "stocks": stocks,
        "highlights": highlights,
    }
