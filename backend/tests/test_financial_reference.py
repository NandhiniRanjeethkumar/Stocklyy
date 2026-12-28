"""Independent reference calculation validation tests (Module 10).

Verifies technical, risk, and fundamental financial calculations against
from-scratch independent reference implementations in NumPy/pure Python.
"""
import math

import numpy as np
import pandas as pd
import pytest

from app.analysis.fundamentals import analyze_fundamentals
from app.analysis.risk import analyze_risk
from app.analysis.technical import (
    compute_ema,
    compute_historical_volatility,
    compute_macd,
    compute_rsi,
    compute_sma,
)
from app.data.fundamentals import Fundamentals
from app.data.prices import PriceData


def _ref_sma(values: list[float], period: int) -> list[float | None]:
    out: list[float | None] = []
    for i in range(len(values)):
        if i + 1 < period:
            out.append(None)
        else:
            out.append(sum(values[i - period + 1 : i + 1]) / period)
    return out


def _ref_ema(values: list[float], span: int) -> list[float]:
    alpha = 2.0 / (span + 1.0)
    ema = [values[0]]
    for x in values[1:]:
        ema.append(alpha * x + (1.0 - alpha) * ema[-1])
    return ema


def _ref_wilder_rsi(values: list[float], period: int = 14) -> float:
    """Standard Wilder EMA RSI computed independently from raw closes."""
    deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(d, 0.0) for d in deltas]
    losses = [max(-d, 0.0) for d in deltas]
    alpha = 1.0 / period
    avg_gain = gains[0]
    avg_loss = losses[0]
    for g, l in zip(gains[1:], losses[1:]):
        avg_gain = alpha * g + (1.0 - alpha) * avg_gain
        avg_loss = alpha * l + (1.0 - alpha) * avg_loss
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _make_price_data(closes: np.ndarray) -> PriceData:
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=len(closes))
    df = pd.DataFrame(
        {
            "open": closes * 0.999,
            "high": closes * 1.005,
            "low": closes * 0.995,
            "close": closes,
            "volume": 500_000.0,
        },
        index=idx,
    )
    return PriceData(df, "REF", "reference-test")


def test_sma_ema_macd_and_rsi_match_independent_reference():
    rng = np.random.default_rng(123)
    closes = 100.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, size=260)))
    raw = closes.tolist()
    series = pd.Series(raw)

    # 1. SMA(20)
    sma20 = compute_sma(series, 20)
    ref_sma20 = _ref_sma(raw, 20)
    for i in range(19, len(raw)):
        assert sma20.iloc[i] == pytest.approx(ref_sma20[i], rel=1e-9)

    # 2. EMA(12) & EMA(26) & MACD(12,26,9)
    ema12 = compute_ema(series, 12)
    ema26 = compute_ema(series, 26)
    ref_ema12 = _ref_ema(raw, 12)
    ref_ema26 = _ref_ema(raw, 26)
    assert ema12.iloc[-1] == pytest.approx(ref_ema12[-1], rel=1e-9)
    assert ema26.iloc[-1] == pytest.approx(ref_ema26[-1], rel=1e-9)

    macd, sig, hist = compute_macd(series)
    ref_macd_series = [a - b for a, b in zip(ref_ema12, ref_ema26)]
    ref_sig_series = _ref_ema(ref_macd_series, 9)
    assert macd.iloc[-1] == pytest.approx(ref_macd_series[-1], rel=1e-9)
    assert sig.iloc[-1] == pytest.approx(ref_sig_series[-1], rel=1e-9)
    assert hist.iloc[-1] == pytest.approx(ref_macd_series[-1] - ref_sig_series[-1], rel=1e-9)

    # 3. Wilder RSI(14)
    rsi = compute_rsi(series, 14)
    ref_rsi = _ref_wilder_rsi(raw, 14)
    assert rsi.iloc[-1] == pytest.approx(ref_rsi, abs=1e-6)


def test_risk_volatility_drawdown_var_cvar_beta_match_reference():
    rng = np.random.default_rng(77)
    bench_rets = rng.normal(0.0003, 0.011, size=260)
    stock_rets = 1.25 * bench_rets + rng.normal(0.0, 0.012, size=260)

    stock_closes = np.concatenate([[100.0], 100.0 * np.cumprod(1.0 + stock_rets)])
    bench_closes = np.concatenate([[1000.0], 1000.0 * np.cumprod(1.0 + bench_rets)])

    stock_pd = _make_price_data(stock_closes)
    bench_pd = _make_price_data(bench_closes)

    res = analyze_risk(stock_pd, 400, benchmark=bench_pd)
    m = res.metrics

    # Independent NumPy calculations
    r = np.diff(stock_closes) / stock_closes[:-1]
    rb = np.diff(bench_closes) / bench_closes[:-1]

    ref_ann_vol = float(np.std(r, ddof=1) * math.sqrt(252))
    assert m["annual_volatility"] == pytest.approx(ref_ann_vol, abs=1e-4)

    # Rolling 20D annual volatility check (analysis/technical computes log returns)
    log_r = np.diff(np.log(stock_closes))
    roll20 = compute_historical_volatility(pd.Series(stock_closes), 20)
    ref_roll20_last = float(np.std(log_r[-20:], ddof=1) * math.sqrt(252))
    assert roll20.iloc[-1] == pytest.approx(ref_roll20_last, rel=1e-6)

    # Max drawdown = min(price / running_max - 1)
    running_max = np.maximum.accumulate(stock_closes)
    drawdowns = stock_closes / running_max - 1.0
    ref_max_dd = float(np.min(drawdowns))
    assert m["max_drawdown"] == pytest.approx(ref_max_dd, abs=1e-4)

    # 95% Historical VaR & CVaR (magnitudes)
    q5 = float(np.quantile(r, 0.05))
    tail = r[r <= q5]
    ref_var95 = max(0.0, -q5)
    ref_cvar95 = max(0.0, -float(np.mean(tail)))
    assert m["var95_1d"] == pytest.approx(ref_var95, abs=1e-4)
    assert m["cvar95_1d"] == pytest.approx(ref_cvar95, abs=1e-4)

    # Downside deviation: sqrt(mean(min(r, 0)^2)) * sqrt(252)
    ref_down_dev = float(np.sqrt(np.mean(np.minimum(r, 0.0) ** 2)) * math.sqrt(252))
    assert m["downside_deviation"] == pytest.approx(ref_down_dev, abs=1e-4)

    # Beta = cov(r, rb) / var(rb)
    cov_mat = np.cov(r, rb, ddof=1)
    ref_beta = float(cov_mat[0, 1] / cov_mat[1, 1])
    assert m["beta"] == pytest.approx(ref_beta, abs=1e-2)


def test_fundamental_ratios_match_statement_reference_formulas():
    stmts = {
        "source": "Reference Statements",
        "retrieved_at": "2026-12-28T00:00:00Z",
        "income_statement": {
            "periods": ["2026-03-31", "2025-03-31"],
            "rows": [
                {"item": "Total revenue", "values": [1250.0, 1000.0]},
                {"item": "Operating income", "values": [250.0, 180.0]},
                {"item": "Net income", "values": [187.5, 130.0]},
            ],
        },
        "balance_sheet": {
            "periods": ["2026-03-31", "2025-03-31"],
            "rows": [
                {"item": "Total assets", "values": [2000.0, 1800.0]},
                {"item": "Total liabilities", "values": [900.0, 850.0]},
                {"item": "Total debt", "values": [440.0, 420.0]},
                {"item": "Stockholders' equity", "values": [1100.0, 950.0]},
            ],
        },
        "cash_flow": {
            "periods": ["2026-03-31", "2025-03-31"],
            "rows": [{"item": "Free cash flow", "values": [195.0, 140.0]}],
        },
    }
    headline = Fundamentals(
        source="Reference Headline",
        as_of="2026-03-31",
        metrics={
            "market_cap": 3750.0,
            "trailing_pe": 20.0,
            "price_to_book": 3.409,
            "revenue_growth": None,
            "net_margin": None,
            "roe": None,
            "debt_to_equity": None,
            "currency": "USD",
        },
    )
    analysis = analyze_fundamentals("NASDAQ", "AAPL", statements=stmts, headline=headline, peers_override=[])
    ratios = {r.name: r.value for r in analysis.ratios}

    assert ratios["Revenue Growth (YoY)"] == pytest.approx((1250.0 - 1000.0) / 1000.0, rel=1e-6)
    assert ratios["Net Profit Margin"] == pytest.approx(187.5 / 1250.0, rel=1e-6)
    assert ratios["Return on Equity (ROE)"] == pytest.approx(187.5 / 1100.0, rel=1e-6)
    assert ratios["Return on Assets (ROA)"] == pytest.approx(187.5 / 2000.0, rel=1e-6)
    assert ratios["Debt-to-Equity"] == pytest.approx(440.0 / 1100.0, rel=1e-6)
    assert ratios["Liabilities-to-Assets"] == pytest.approx(900.0 / 2000.0, rel=1e-6)
    assert ratios["Trailing P/E"] == pytest.approx(20.0, rel=1e-6)
