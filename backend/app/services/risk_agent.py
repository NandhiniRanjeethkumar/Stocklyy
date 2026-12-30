"""
Agent 6: Risk & Reliability Agent
Examines multi-dimensional investment risks and audits the reliability of combined research
findings across Agent 3 (Fundamental), Agent 4 (Technical), and Agent 5 (News & Sentiment).

Features implemented:
1. Historical volatility analysis (20d & period annualized volatility, downside deviation, 95% daily VaR)
2. Maximum drawdown calculation (peak-to-trough %, peak/trough dates, current drawdown, recovery status, chart series)
3. Identification of financial and sector-related risks
4. Detection of conflicting findings across agents (Fundamental vs Technical vs News Sentiment)
5. Identification of missing or outdated information across disclosures, OHLCV, and news feeds
6. Analysis of alternative scenarios (Bull / Base / Bear scenario paths anchored on volatility & agent drivers)
7. Explanation of uncertainty, model limits, and findings reliability grading
"""

from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional, Tuple
import uuid

import numpy as np
import pandas as pd

from app.services.fundamental_agent import run_fundamental_agent_analysis
from app.services.news_sentiment_agent import run_news_sentiment_analysis
from app.services.technical_agent import PERIOD_TO_DAYS, run_technical_agent_analysis


SECTOR_RISK_CATALOG: Dict[str, List[Dict[str, str]]] = {
    "Technology": [
        {
            "title": "Valuation Compression & Interest Rate Sensitivity",
            "severity": "Medium",
            "detail": "High-duration tech cash flows experience sharp multiple contraction when real yields or discount rates rise.",
        },
        {
            "title": "Rapid Technological Obsolescence & Capex Cycles",
            "severity": "Medium",
            "detail": "AI platform shifts, cloud pricing competition, and R&D investment cycles can erode legacy product moats.",
        },
        {
            "title": "Antitrust, Data Privacy & Export Controls",
            "severity": "Medium",
            "detail": "Global regulatory scrutiny over platform dominance, cross-border data rules, and semiconductor restrictions.",
        },
    ],
    "Financial Services": [
        {
            "title": "Net Interest Margin (NIM) & Yield Curve Shifts",
            "severity": "High",
            "detail": "Rate cuts or inverted yield curves compress lending spreads and alter deposit repricing dynamics.",
        },
        {
            "title": "Credit Quality & Non-Performing Asset (NPA) Cycles",
            "severity": "High",
            "detail": "Economic slowdowns increase default provisions across retail, SME, and commercial loan books.",
        },
        {
            "title": "Capital Adequacy & Regulatory Compliance",
            "severity": "Medium",
            "detail": "Central bank liquidity mandates, stress-test buffers, and compliance penalties directly constrain payouts.",
        },
    ],
    "Healthcare": [
        {
            "title": "Clinical Trial & Regulatory Approval Uncertainty",
            "severity": "High",
            "detail": "Binary FDA/CDSCO approval outcomes and safety recalls create steep event-driven price gaps.",
        },
        {
            "title": "Patent Cliffs & Generic Pricing Pressure",
            "severity": "Medium",
            "detail": "Loss of exclusivity and government drug-pricing reforms threaten branded gross margins.",
        },
    ],
    "Energy": [
        {
            "title": "Commodity Price Volatility & Refining Spreads",
            "severity": "High",
            "detail": "OPEC+ supply policy, geopolitical disruptions, and global demand swings heavily drive quarterly earnings.",
        },
        {
            "title": "Energy Transition & Carbon Policy Risk",
            "severity": "Medium",
            "detail": "Long-term decarbonization mandates and ESG capital allocation affect terminal asset valuations.",
        },
    ],
    "Consumer Cyclical": [
        {
            "title": "Discretionary Demand & Inflation Sensitivity",
            "severity": "Medium",
            "detail": "Higher household borrowing costs and inflation squeeze discretionary consumer spending.",
        },
        {
            "title": "Inventory Cycles & Supply Chain Disruption",
            "severity": "Medium",
            "detail": "Promotional discounting to clear excess inventory can compress operating margins rapidly.",
        },
    ],
    "Consumer Defensive": [
        {
            "title": "Input Cost Inflation & Margin Pass-Through Lag",
            "severity": "Medium",
            "detail": "Agricultural and packaging cost spikes require pricing power without triggering volume downtrading.",
        },
        {
            "title": "Private-Label & Regional Competition",
            "severity": "Low",
            "detail": "Value-oriented private labels can challenge market share in mature staples categories.",
        },
    ],
    "Industrials": [
        {
            "title": "Macroeconomic Capex & Order-Book Cyclicality",
            "severity": "Medium",
            "detail": "Industrial order intake contracts early during manufacturing PMIs below 50 or infrastructure delays.",
        },
        {
            "title": "Raw Material & Freight Cost Volatility",
            "severity": "Medium",
            "detail": "Fixed-price backlog contracts are vulnerable if steel, energy, or logistics costs surge mid-cycle.",
        },
    ],
    "Basic Materials": [
        {
            "title": "Global Metal/Chemical Cycle & China Demand Exposure",
            "severity": "High",
            "detail": "Realized prices track global industrial construction cycles and import tariff regimes closely.",
        },
    ],
    "Communication Services": [
        {
            "title": "Ad-Spend Cyclicality & Subscriber Churn",
            "severity": "Medium",
            "detail": "Digital advertising budgets tighten quickly in downturns while streaming/telecom ARPU faces fierce competition.",
        },
    ],
    "Utilities": [
        {
            "title": "Leverage Load & Regulated Tariff Lag",
            "severity": "Medium",
            "detail": "Capital-intensive grid upgrades keep debt elevated while rate regulators cap allowed returns on equity.",
        },
    ],
    "Real Estate": [
        {
            "title": "Debt Refinancing & Cap-Rate Expansion Risk",
            "severity": "High",
            "detail": "Higher long-term interest rates raise debt servicing costs and depress property net asset values.",
        },
    ],
}

DEFAULT_SECTOR_RISKS: List[Dict[str, str]] = [
    {
        "title": "Macroeconomic & Equity Beta Sensitivity",
        "severity": "Medium",
        "detail": "Broad market liquidity, inflation surprises, and central bank policy shifts affect valuation multiples.",
    },
    {
        "title": "Competitive Margin & Execution Risk",
        "severity": "Medium",
        "detail": "Market-share pressure or operational cost overruns can weigh on forward return on capital.",
    },
]

RISK_DISCLAIMER_TEXT = (
    "Disclaimer: This is not guaranteed data; it is AI-generated analysis based on past market data and historical predictions. "
    "Volatility, Value-at-Risk (VaR), maximum drawdown, cross-agent checks, and Bull/Base/Bear scenario bands are analytical estimates only."
)


def _safe_float(val: Any, decimals: int = 2) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, decimals)
    except (TypeError, ValueError):
        return None


def analyze_volatility_and_drawdown(
    chart_series: List[Dict[str, Any]],
    tech_volatility_metrics: Optional[Dict[str, Any]] = None,
    currency: str = "USD",
) -> Dict[str, Any]:
    """
    Computes historical volatility diagnostics (daily std, 20d/period annualized vol,
    downside semi-deviation, empirical 95% daily VaR) and full peak-to-trough maximum drawdown
    (worst-case historical capital loss from peak to trough).
    """
    tech_vol = tech_volatility_metrics or {}
    valid_points = [
        {"date": str(p.get("date")), "close": float(p["close"])}
        for p in (chart_series or [])
        if p.get("close") is not None and float(p["close"]) > 0
    ]

    benchmark_capital = 100000 if currency == "INR" else 10000

    if len(valid_points) < 5:
        return {
            "available": False,
            "currency": currency,
            "sessions_analyzed": len(valid_points),
            "daily_std_pct": _safe_float(tech_vol.get("daily_std_pct")),
            "annualized_volatility_20d_pct": _safe_float(tech_vol.get("annualized_volatility_20d_pct")),
            "period_annualized_volatility_pct": _safe_float(tech_vol.get("period_annualized_volatility_pct")),
            "downside_deviation_ann_pct": None,
            "var_95_daily_pct": None,
            "volatility_regime": tech_vol.get("volatility_regime") or "Unavailable",
            "max_drawdown_pct": _safe_float(tech_vol.get("max_drawdown_pct")),
            "current_drawdown_pct": None,
            "peak_date": None,
            "peak_price": None,
            "trough_date": None,
            "trough_price": None,
            "latest_price": None,
            "duration_peak_to_trough_sessions": 0,
            "peak_to_trough_drop_per_share": None,
            "recovery_needed_pct": None,
            "benchmark_capital": benchmark_capital,
            "benchmark_max_loss_amount": None,
            "benchmark_trough_value": None,
            "drawdown_severity": "Unavailable",
            "max_loss_explanation": "Insufficient price sessions to quantify peak-to-trough maximum capital loss.",
            "recovery_status": "Insufficient price history",
            "drawdown_series": [],
        }

    df = pd.DataFrame(valid_points)
    closes = df["close"].astype(float)
    returns = closes.pct_change().dropna()

    daily_std = float(returns.std()) if len(returns) > 1 else 0.0
    period_ann_vol = daily_std * math.sqrt(252) * 100.0
    vol_20d_series = returns.rolling(20).std() * math.sqrt(252) * 100.0
    vol_20d = float(vol_20d_series.iloc[-1]) if pd.notna(vol_20d_series.iloc[-1]) else period_ann_vol

    neg_returns = returns[returns < 0]
    downside_dev_ann = (
        float(np.sqrt(np.mean(np.square(neg_returns)))) * math.sqrt(252) * 100.0
        if len(neg_returns) > 0
        else 0.0
    )
    var_95_daily = float(np.percentile(returns, 5)) * 100.0 if len(returns) >= 5 else 0.0

    # Peak-to-trough Maximum Drawdown calculation
    cum_max = closes.cummax()
    drawdowns = ((closes - cum_max) / cum_max) * 100.0

    trough_idx = int(drawdowns.idxmin())
    max_dd_pct = float(drawdowns.iloc[trough_idx])
    trough_date = str(df.loc[trough_idx, "date"])
    trough_price = float(df.loc[trough_idx, "close"])

    # Peak immediately preceding or at trough
    sub_before_trough = closes.iloc[: trough_idx + 1]
    peak_idx = int(sub_before_trough.idxmax())
    peak_date = str(df.loc[peak_idx, "date"])
    peak_price = float(df.loc[peak_idx, "close"])

    latest_price = float(closes.iloc[-1])
    current_dd_pct = float(drawdowns.iloc[-1])

    duration_sessions = max(0, trough_idx - peak_idx)
    drop_per_share = round(trough_price - peak_price, 2)
    recovery_needed_pct = round(((peak_price / trough_price) - 1.0) * 100.0, 2) if trough_price > 0 else 0.0
    benchmark_max_loss = round(benchmark_capital * (max_dd_pct / 100.0), 2)
    benchmark_trough_val = round(benchmark_capital + benchmark_max_loss, 2)
    abs_dd = abs(max_dd_pct)
    if abs_dd >= 30.0:
        drawdown_severity = "Severe Historical Loss (>30%)"
    elif abs_dd >= 15.0:
        drawdown_severity = "Material Historical Loss (15–30%)"
    elif abs_dd >= 5.0:
        drawdown_severity = "Moderate Pullback (5–15%)"
    else:
        drawdown_severity = "Mild Pullback (<5%)"

    sym = "₹" if currency == "INR" else "$"
    max_loss_explanation = (
        f"Buying at the period peak ({sym}{peak_price:,.2f} on {peak_date}) and holding through the trough "
        f"({sym}{trough_price:,.2f} on {trough_date}, {duration_sessions} sessions later) produced a maximum drawdown of "
        f"{max_dd_pct:.2f}% ({sym}{abs(drop_per_share):,.2f}/share loss). On a {sym}{benchmark_capital:,.0f} investment, "
        f"worst-case capital loss was {sym}{abs(benchmark_max_loss):,.0f} (leaving {sym}{benchmark_trough_val:,.0f}), "
        f"requiring a +{recovery_needed_pct:.2f}% gain from the trough just to break even."
    )

    if current_dd_pct >= -1.5:
        recovery_status = "At or Near Period Highs"
    elif max_dd_pct < -2.0 and current_dd_pct > max_dd_pct * 0.5:
        recovery_status = "Partial Recovery Underway"
    elif max_dd_pct < -2.0:
        recovery_status = "In Material Drawdown Below Peak"
    else:
        recovery_status = "Range-Bound / Minimal Drawdown"

    effective_vol = vol_20d if vol_20d > 0 else period_ann_vol
    if effective_vol >= 35.0:
        vol_regime = "High Volatility"
    elif effective_vol >= 20.0:
        vol_regime = "Moderate Volatility"
    else:
        vol_regime = "Low / Controlled Volatility"

    # Build lightweight chart series for UI visualization (downsample if > 160 points)
    step = max(1, len(df) // 160)
    drawdown_series: List[Dict[str, Any]] = []
    for idx in range(0, len(df), step):
        r_vol = vol_20d_series.iloc[idx - 1] if idx > 0 and idx - 1 < len(vol_20d_series) and pd.notna(vol_20d_series.iloc[idx - 1]) else None
        drawdown_series.append(
            {
                "date": str(df.loc[idx, "date"]),
                "close": round(float(closes.iloc[idx]), 2),
                "peak": round(float(cum_max.iloc[idx]), 2),
                "drawdown_pct": round(float(drawdowns.iloc[idx]), 2),
                "rolling_vol_20d": round(float(r_vol), 2) if r_vol is not None else None,
            }
        )
    if drawdown_series and drawdown_series[-1]["date"] != str(df.iloc[-1]["date"]):
        last_r_vol = vol_20d_series.iloc[-1] if pd.notna(vol_20d_series.iloc[-1]) else None
        drawdown_series.append(
            {
                "date": str(df.iloc[-1]["date"]),
                "close": round(latest_price, 2),
                "peak": round(float(cum_max.iloc[-1]), 2),
                "drawdown_pct": round(current_dd_pct, 2),
                "rolling_vol_20d": round(float(last_r_vol), 2) if last_r_vol is not None else None,
            }
        )

    return {
        "available": True,
        "currency": currency,
        "sessions_analyzed": len(df),
        "daily_std_pct": round(daily_std * 100.0, 2),
        "annualized_volatility_20d_pct": round(vol_20d, 2),
        "period_annualized_volatility_pct": round(period_ann_vol, 2),
        "downside_deviation_ann_pct": round(downside_dev_ann, 2),
        "var_95_daily_pct": round(var_95_daily, 2),
        "volatility_regime": vol_regime,
        "max_drawdown_pct": round(max_dd_pct, 2),
        "current_drawdown_pct": round(current_dd_pct, 2),
        "peak_date": peak_date,
        "peak_price": round(peak_price, 2),
        "trough_date": trough_date,
        "trough_price": round(trough_price, 2),
        "latest_price": round(latest_price, 2),
        "duration_peak_to_trough_sessions": duration_sessions,
        "peak_to_trough_drop_per_share": drop_per_share,
        "recovery_needed_pct": recovery_needed_pct,
        "benchmark_capital": benchmark_capital,
        "benchmark_max_loss_amount": benchmark_max_loss,
        "benchmark_trough_value": benchmark_trough_val,
        "drawdown_severity": drawdown_severity,
        "max_loss_explanation": max_loss_explanation,
        "recovery_status": recovery_status,
        "drawdown_series": drawdown_series,
    }


def identify_financial_and_sector_risks(
    fundamental: Optional[Dict[str, Any]],
    market: str,
    sector_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Identifies company-level financial balance-sheet/profitability risks and sector risks."""
    financial_risks: List[Dict[str, str]] = []
    sector = sector_override or "General Equities"
    industry = "Diversified Operations"

    if fundamental:
        sector = fundamental.get("sector") or sector
        industry = fundamental.get("industry") or industry

        rev = fundamental.get("revenue_earnings_analysis") or {}
        prof = fundamental.get("profitability_analysis") or {}
        debt = fundamental.get("debt_stability_analysis") or {}
        val = fundamental.get("valuation_analysis") or {}

        rev_g = rev.get("revenue_growth_yoy")
        inc_g = rev.get("earnings_growth_yoy")
        net_m = prof.get("net_margin_pct")
        op_m = prof.get("operating_margin_pct")
        roe = prof.get("roe_pct")
        de = debt.get("debt_to_equity")
        cr = debt.get("current_ratio")
        pe = val.get("pe_ratio")

        if rev_g is not None and rev_g < 0:
            financial_risks.append({
                "category": "Top-Line Contraction",
                "severity": "High" if rev_g <= -10 else "Medium",
                "metric": f"Revenue YoY: {rev_g:+.2f}%",
                "detail": f"Annual revenue contracted by {abs(rev_g):.2f}%, indicating weakening demand or market-share pressure.",
            })

        if inc_g is not None and inc_g < 0:
            financial_risks.append({
                "category": "Declining Profitability / Earnings",
                "severity": "High" if inc_g <= -15 else "Medium",
                "metric": f"Earnings YoY: {inc_g:+.2f}%",
                "detail": f"Net income declined {abs(inc_g):.2f}% YoY, pointing to margin compression or rising operating/interest costs.",
            })

        if net_m is not None and net_m <= 0:
            financial_risks.append({
                "category": "Negative Net Margin",
                "severity": "High",
                "metric": f"Net Margin: {net_m:.2f}%",
                "detail": "Company is operating at a net loss, increasing reliance on cash reserves or external financing.",
            })
        elif net_m is not None and net_m < 5.0:
            financial_risks.append({
                "category": "Thin Profit Buffer",
                "severity": "Medium",
                "metric": f"Net Margin: {net_m:.2f}%",
                "detail": "Low net profit margin leaves narrow cushion against input cost spikes or pricing pressure.",
            })

        if op_m is not None and op_m < 0:
            financial_risks.append({
                "category": "Operating Loss Exposure",
                "severity": "High",
                "metric": f"Operating Margin: {op_m:.2f}%",
                "detail": "Core operations generated negative operating income before financing and tax effects.",
            })

        if roe is not None and roe < 8.0:
            financial_risks.append({
                "category": "Sub-Par Capital Efficiency",
                "severity": "Medium" if roe >= 0 else "High",
                "metric": f"ROE: {roe:.2f}%",
                "detail": "Return on equity trails typical equity cost-of-capital hurdles, limiting intrinsic compounding.",
            })

        if de is not None and de > 1.2:
            financial_risks.append({
                "category": "Elevated Financial Leverage",
                "severity": "High" if de > 2.0 else "Medium",
                "metric": f"Debt / Equity: {de:.2f}x",
                "detail": "High balance-sheet leverage amplifies interest expense vulnerability during tighter credit conditions.",
            })

        if cr is not None and cr < 1.0:
            financial_risks.append({
                "category": "Tight Short-Term Liquidity",
                "severity": "High" if cr < 0.75 else "Medium",
                "metric": f"Current Ratio: {cr:.2f}x",
                "detail": "Current liabilities exceed current assets (< 1.0x), increasing near-term working-capital strain.",
            })

        if pe is not None and pe > 40.0:
            financial_risks.append({
                "category": "Elevated Valuation Multiple",
                "severity": "Medium" if pe <= 60 else "High",
                "metric": f"P/E Ratio: {pe:.1f}x",
                "detail": "Rich earnings multiple prices in strong future growth; any earnings miss risks sharp de-rating.",
            })
    else:
        financial_risks.append({
            "category": "Fundamental Telemetry Unavailable",
            "severity": "High",
            "metric": "Agent 3 Missing",
            "detail": "Balance sheet and profitability ratios could not be retrieved; fundamental solvency remains unverified.",
        })

    if not financial_risks:
        financial_risks.append({
            "category": "Contained Balance-Sheet Risk",
            "severity": "Low",
            "metric": "Key Ratios Healthy",
            "detail": "No acute leverage, liquidity (<1.0x), or negative-margin red flags detected in latest filings.",
        })

    # Sector & jurisdiction risk lookup
    sector_risks = [dict(r) for r in SECTOR_RISK_CATALOG.get(sector, DEFAULT_SECTOR_RISKS)]
    if market in ("NSE", "BSE"):
        sector_risks.append({
            "title": "Indian Market Currency & Domestic Regulatory Exposure",
            "severity": "Low",
            "detail": "INR/USD movement, RBI monetary stance, and SEBI/sectoral policy revisions impact capital flows and margins.",
        })
    else:
        sector_risks.append({
            "title": "US Macro Liquidity & Federal Reserve Policy Risk",
            "severity": "Low",
            "detail": "US Treasury yields, Fed rate expectations, and global USD strength govern institutional equity multiples.",
        })

    return {
        "sector": sector,
        "industry": industry,
        "financial_risks": financial_risks,
        "sector_risks": sector_risks,
        "high_severity_count": sum(1 for r in financial_risks + sector_risks if r["severity"] == "High"),
    }


def _derive_fundamental_stance(fundamental: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not fundamental:
        return {"stance": "Unavailable", "label": "Unavailable", "declining_profitability": False, "details": "No fundamental telemetry"}

    hs = fundamental.get("health_score") or {}
    score = float(hs.get("score") or 50.0)
    rev = fundamental.get("revenue_earnings_analysis") or {}
    prof = fundamental.get("profitability_analysis") or {}
    debt = fundamental.get("debt_stability_analysis") or {}

    inc_g = rev.get("earnings_growth_yoy")
    rev_g = rev.get("revenue_growth_yoy")
    net_m = prof.get("net_margin_pct")
    de = debt.get("debt_to_equity")

    declining_profitability = bool(
        (inc_g is not None and inc_g < 0)
        or (net_m is not None and net_m < 0)
        or (rev_g is not None and rev_g < -5.0)
    )

    if declining_profitability or score < 50.0 or (de is not None and de > 2.0):
        stance = "Weak / Bearish"
    elif score >= 65.0 and not declining_profitability:
        stance = "Strong / Bullish"
    else:
        stance = "Moderate / Mixed"

    return {
        "stance": stance,
        "score": round(score, 1),
        "verdict": hs.get("verdict") or "Moderate",
        "declining_profitability": declining_profitability,
        "earnings_growth_yoy": inc_g,
        "revenue_growth_yoy": rev_g,
        "net_margin_pct": net_m,
    }


def _derive_technical_stance(technical: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not technical:
        return {"stance": "Unavailable", "signal": "Unavailable", "score": None}

    sig = technical.get("overall_signal") or "Mixed Signals"
    score = _safe_float(technical.get("technical_score"))
    if sig == "Upward Trend":
        stance = "Bullish"
    elif sig == "Downward Trend":
        stance = "Bearish"
    else:
        stance = "Mixed / Neutral"

    return {
        "stance": stance,
        "signal": sig,
        "score": score,
        "trend_regime": (technical.get("trend_summary") or {}).get("trend_regime"),
    }


def _derive_news_stance(news: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not news or (news.get("article_count") or 0) == 0:
        return {"stance": "Unavailable", "sentiment": "Unavailable", "score": None}

    sent = news.get("overall_sentiment") or "Neutral"
    score = _safe_float(news.get("sentiment_score"))
    if sent == "Positive":
        stance = "Bullish"
    elif sent == "Negative":
        stance = "Bearish"
    else:
        stance = "Neutral"

    return {
        "stance": stance,
        "sentiment": sent,
        "score": score,
        "article_count": news.get("article_count", 0),
        "has_internal_conflict": bool((news.get("conflicts_and_uncertainties") or {}).get("has_conflicting_reports")),
    }


def detect_cross_agent_conflicts(
    fundamental: Optional[Dict[str, Any]],
    technical: Optional[Dict[str, Any]],
    news: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Compares signals across Agent 3 (Fundamental), Agent 4 (Technical), and Agent 5 (News & Sentiment)
    to explicitly highlight contradictions rather than averaging them away.
    """
    f_stance = _derive_fundamental_stance(fundamental)
    t_stance = _derive_technical_stance(technical)
    n_stance = _derive_news_stance(news)

    conflicts: List[Dict[str, Any]] = []

    # 1. Technical Bullish vs Fundamental Weakness / Declining Profitability (classic bull-trap / divergence check)
    if t_stance["stance"] == "Bullish" and (f_stance["stance"] == "Weak / Bearish" or f_stance.get("declining_profitability")):
        inc_g = f_stance.get("earnings_growth_yoy")
        detail_bits = []
        if inc_g is not None and inc_g < 0:
            detail_bits.append(f"earnings contracted {abs(inc_g):.2f}% YoY")
        if f_stance.get("net_margin_pct") is not None and f_stance["net_margin_pct"] < 0:
            detail_bits.append(f"net margin is negative ({f_stance['net_margin_pct']:.2f}%)")
        if not detail_bits:
            detail_bits.append(f"fundamental health score is weak ({f_stance.get('score')}/100)")

        conflicts.append({
            "pair": "Technical vs. Fundamental",
            "severity": "High",
            "headline": "Bullish Price Momentum Conflicts with Deteriorating Fundamentals",
            "explanation": (
                f"Agent 4 shows '{t_stance['signal']}' (Score {t_stance['score']}/100), whereas Agent 3 indicates "
                f"{', '.join(detail_bits)}. Price rallies without fundamental profit support carry elevated mean-reversion risk."
            ),
        })

    # 2. Strong Fundamentals vs Technical Downtrend
    if f_stance["stance"] == "Strong / Bullish" and t_stance["stance"] == "Bearish":
        conflicts.append({
            "pair": "Fundamental vs. Technical",
            "severity": "Medium",
            "headline": "Sound Financial Health Conflicts with Technical Downtrend",
            "explanation": (
                f"Agent 3 rates fundamentals '{f_stance['verdict']}' ({f_stance['score']}/100), while Agent 4 detects "
                f"a '{t_stance['signal']}' ({t_stance['score']}/100). Institutional distribution or macro de-rating may persist before stabilization."
            ),
        })

    # 3. Technical vs News Sentiment contradiction
    if t_stance["stance"] == "Bullish" and n_stance["stance"] == "Bearish":
        conflicts.append({
            "pair": "Technical vs. News Sentiment",
            "severity": "High",
            "headline": "Upward Chart Trend Clashes with Negative News Sentiment",
            "explanation": (
                f"Technical indicators remain bullish ({t_stance['score']}/100), but recent financial news classifies "
                f"as Negative (Sentiment {n_stance['score']:+.1f}). Headline shocks can trigger sudden trend reversals."
            ),
        })
    elif t_stance["stance"] == "Bearish" and n_stance["stance"] == "Bullish":
        conflicts.append({
            "pair": "Technical vs. News Sentiment",
            "severity": "Medium",
            "headline": "Positive Media Tone Diverges from Weak Price Action",
            "explanation": (
                f"News sentiment is Positive ({n_stance['score']:+.1f}), yet the stock remains in a Technical Downtrend "
                f"({t_stance['score']}/100). Market participants may be discounting headlines or selling into strength."
            ),
        })

    # 4. Fundamental vs News Sentiment contradiction
    if f_stance["stance"] == "Strong / Bullish" and n_stance["stance"] == "Bearish":
        conflicts.append({
            "pair": "Fundamental vs. News Sentiment",
            "severity": "Medium",
            "headline": "Strong Balance Sheet Faces Acute Negative News Flow",
            "explanation": (
                f"Historical filings look healthy ({f_stance['score']}/100), but breaking coverage is Negative "
                f"({n_stance['score']:+.1f}). Backward-looking financials may not yet reflect regulatory or event risks."
            ),
        })
    elif f_stance["stance"] == "Weak / Bearish" and n_stance["stance"] == "Bullish":
        conflicts.append({
            "pair": "Fundamental vs. News Sentiment",
            "severity": "Medium",
            "headline": "Optimistic Media Headlines Mask Weak Underlying Fundamentals",
            "explanation": (
                f"News coverage leans Positive ({n_stance['score']:+.1f}) despite weak fundamental metrics "
                f"({f_stance.get('score')}/100). Narrative optimism may outpace earnings durability."
            ),
        })

    # 5. Intra-day / Long-term Technical Regime vs Short-Term Signal conflict
    if technical:
        regime = (technical.get("trend_summary") or {}).get("trend_regime") or ""
        sig = technical.get("overall_signal") or ""
        if sig == "Upward Trend" and "Downtrend" in regime:
            conflicts.append({
                "pair": "Technical Timeframe Divergence",
                "severity": "Medium",
                "headline": "Short-Term Indicator Bounce Inside a Longer-Term Downtrend",
                "explanation": (
                    f"Short-term oscillators score Upward Trend ({t_stance['score']}/100), while the broader period "
                    f"price regime remains '{regime}'. Counter-trend rallies frequently face overhead moving-average resistance."
                ),
            })

    # 6. Internal News Sentiment Conflict flagged by Agent 5
    if n_stance.get("has_internal_conflict"):
        conflicts.append({
            "pair": "Intra-News Source Divergence",
            "severity": "Low",
            "headline": "Conflicting Positive and Negative Reports Within Recent Media",
            "explanation": (
                "Agent 5 detected simultaneous bullish and bearish reporting across permitted outlets within the same coverage window."
            ),
        })

    # Determine alignment status & agreement score
    high_cnt = sum(1 for c in conflicts if c["severity"] == "High")
    med_cnt = sum(1 for c in conflicts if c["severity"] == "Medium")
    penalty = high_cnt * 28 + med_cnt * 15 + max(0, len(conflicts) - high_cnt - med_cnt) * 7
    agreement_score = round(max(15.0, min(100.0, 100.0 - penalty)), 1)

    if high_cnt >= 1 or len(conflicts) >= 3:
        alignment_status = "Material Cross-Agent Conflict"
    elif conflicts:
        alignment_status = "Partial Signal Divergence"
    else:
        alignment_status = "Consistent Cross-Agent Alignment"

    return {
        "alignment_status": alignment_status,
        "agreement_score": agreement_score,
        "conflict_count": len(conflicts),
        "high_severity_conflicts": high_cnt,
        "agent_stances": {
            "fundamental": f_stance,
            "technical": t_stance,
            "news_sentiment": n_stance,
        },
        "conflicts": conflicts,
    }


def audit_missing_and_outdated_information(
    fundamental: Optional[Dict[str, Any]],
    technical: Optional[Dict[str, Any]],
    news: Optional[Dict[str, Any]],
    agent_errors: Dict[str, str],
) -> Dict[str, Any]:
    """
    Audits missing fields, stale filing dates, short OHLCV sample sizes, unavailable ML models,
    and sparse/unverified news feeds across Agents 3, 4, and 5.
    """
    issues: List[Dict[str, str]] = []
    current_year = datetime.now(timezone.utc).year

    # 1. Agent Execution Failures
    for agent_label, err_msg in (agent_errors or {}).items():
        issues.append({
            "source": agent_label,
            "type": "Agent Data Unavailable",
            "severity": "High",
            "detail": f"{agent_label} could not complete live retrieval: {err_msg}",
        })

    # 2. Fundamental Missing Data & Filing Staleness
    if fundamental:
        mda = fundamental.get("missing_data_audit") or {}
        missing_items = mda.get("missing_items") or []
        for item in missing_items[:6]:
            issues.append({
                "source": "Agent 3 (Fundamental)",
                "type": "Missing Financial Disclosure",
                "severity": "Medium",
                "detail": f"{item.get('metric', 'Metric')}: {item.get('reason', 'Not disclosed in standard filings.')}",
            })

        rep_period = str(fundamental.get("reporting_period") or "")
        # Check if FY year is outdated (> 1 calendar year behind)
        for token in rep_period.split():
            if token.isdigit() and len(token) == 4:
                fy_year = int(token)
                if current_year - fy_year >= 2:
                    issues.append({
                        "source": "Agent 3 (Fundamental)",
                        "type": "Outdated Annual Filing",
                        "severity": "High",
                        "detail": f"Latest annual statement period is {rep_period}, which lags the current year ({current_year}) by {current_year - fy_year} years.",
                    })
        if not fundamental.get("historical_trends"):
            issues.append({
                "source": "Agent 3 (Fundamental)",
                "type": "Missing Multi-Year History",
                "severity": "High",
                "detail": "Multi-year income/balance sheet time series returned empty; YoY growth rates could not be verified.",
            })

    # 3. Technical Coverage & Warm-up Limitations
    if technical:
        sessions = (technical.get("trend_summary") or {}).get("trading_sessions") or 0
        if sessions < 200:
            issues.append({
                "source": "Agent 4 (Technical)",
                "type": "Truncated Trend Window",
                "severity": "Low",
                "detail": f"Selected window contains {sessions} sessions; 200-day SMA regime checks may rely on buffer data or remain incomplete.",
            })
        forecast = technical.get("forecast") or {}
        if forecast.get("enabled") and not forecast.get("available"):
            issues.append({
                "source": "Agent 4 (Technical ML)",
                "type": "ML Forecast Unavailable",
                "severity": "Medium",
                "detail": forecast.get("reason") or "LSTM sequence forecast could not run due to insufficient history or artifacts.",
            })
        val_acc = forecast.get("validation_accuracy_pct")
        if val_acc is not None and val_acc < 55.0:
            issues.append({
                "source": "Agent 4 (Technical ML)",
                "type": "Low Directional Model Hit-Rate",
                "severity": "Medium",
                "detail": f"Recent holdout directional accuracy on this stock is {val_acc:.1f}%, near coin-flip confidence.",
            })

    # 4. News Coverage Gaps & Speculative Content
    if news:
        art_cnt = news.get("article_count") or 0
        if art_cnt == 0:
            issues.append({
                "source": "Agent 5 (News & Sentiment)",
                "type": "No Recent News Found",
                "severity": "Medium",
                "detail": "Permitted financial feeds returned 0 articles for this ticker; event risk may go undetected.",
            })
        elif art_cnt < 5:
            issues.append({
                "source": "Agent 5 (News & Sentiment)",
                "type": "Low News Sample Size",
                "severity": "Low",
                "detail": f"Only {art_cnt} recent article(s) found; sentiment score carries small-sample variance.",
            })

        official_cnt = len(news.get("official_announcements") or [])
        if art_cnt > 0 and official_cnt == 0:
            issues.append({
                "source": "Agent 5 (News & Sentiment)",
                "type": "No Official Wire / Exchange Filings",
                "severity": "Low",
                "detail": "Coverage consists of secondary commentary without direct press-release wire announcements.",
            })

        uncertain_cnt = (news.get("conflicts_and_uncertainties") or {}).get("uncertain_count") or 0
        if uncertain_cnt > 0:
            issues.append({
                "source": "Agent 5 (News & Sentiment)",
                "type": "Speculative / Unverified Claims",
                "severity": "Medium",
                "detail": f"{uncertain_cnt} retrieved headline(s) contain rumor, guidance uncertainty, or unconfirmed speculation.",
            })

    return {
        "total_issues": len(issues),
        "high_severity_count": sum(1 for i in issues if i["severity"] == "High"),
        "medium_severity_count": sum(1 for i in issues if i["severity"] == "Medium"),
        "issues": issues,
        "audit_summary": (
            f"Identified {len(issues)} data-quality or staleness flag(s) across Agents 3–5."
            if issues
            else "All three research agents returned complete, current telemetry with zero critical gaps."
        ),
    }


def _detect_observed_trend(
    technical: Optional[Dict[str, Any]],
    fundamental: Optional[Dict[str, Any]],
    news: Optional[Dict[str, Any]],
) -> str:
    """Identifies whether the stock's current observed trend is Positive, Negative, or Mixed."""
    sig = (technical or {}).get("overall_signal")
    period_ret = ((technical or {}).get("trend_summary") or {}).get("period_return_pct")

    if sig == "Upward Trend":
        return "Positive"
    if sig == "Downward Trend":
        return "Negative"
    if period_ret is not None:
        if period_ret >= 4.0:
            return "Positive"
        if period_ret <= -4.0:
            return "Negative"

    fund_score = float(((fundamental or {}).get("health_score") or {}).get("score") or 50.0)
    sent_score = float((news or {}).get("sentiment_score") or 0.0)
    if fund_score >= 65.0 and sent_score >= 15.0:
        return "Positive"
    if fund_score <= 45.0 and sent_score <= -15.0:
        return "Negative"
    return "Mixed"


def build_alternative_scenarios(
    latest_price: Optional[float],
    currency: str,
    vol_ann_pct: Optional[float],
    fundamental: Optional[Dict[str, Any]],
    technical: Optional[Dict[str, Any]],
    news: Optional[Dict[str, Any]],
    vol_dd: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Constructs transparent Bull, Base, and Bear 90-day analytical scenarios scaled by
    realized annualized volatility (sigma * sqrt(63/252)), explicitly emphasizing the
    COUNTER-TREND ALTERNATE SCENARIO (e.g., if trend is Positive, highlighting the Negative
    reversal scenario, worst-case drawdown exposure, and situation-specific limitations).
    """
    sigma_ann = (vol_ann_pct if vol_ann_pct is not None and vol_ann_pct > 5 else 24.0) / 100.0
    sigma_qtr_pct = sigma_ann * math.sqrt(63.0 / 252.0) * 100.0  # ~1 trading quarter = 63 sessions

    fund_score = float(((fundamental or {}).get("health_score") or {}).get("score") or 50.0)
    tech_score = float((technical or {}).get("technical_score") or 50.0)
    sent_score = float((news or {}).get("sentiment_score") or 0.0)

    observed_trend = _detect_observed_trend(technical, fundamental, news)
    max_dd = (vol_dd or {}).get("max_drawdown_pct")
    period_ret = ((technical or {}).get("trend_summary") or {}).get("period_return_pct")
    pe_ratio = ((fundamental or {}).get("valuation_analysis") or {}).get("pe_ratio")
    de_ratio = ((fundamental or {}).get("debt_stability_analysis") or {}).get("debt_to_equity")
    inc_g = ((fundamental or {}).get("revenue_earnings_analysis") or {}).get("earnings_growth_yoy")

    # Tilt base drift modestly from multi-agent alignment (-4% to +4% quarterly)
    composite_tilt = ((fund_score - 50.0) / 50.0) * 1.8 + ((tech_score - 50.0) / 50.0) * 1.2 + (sent_score / 100.0) * 1.0
    base_mid = round(max(-4.0, min(4.0, composite_tilt)), 1)
    bull_low = round(max(3.0, base_mid + 0.65 * sigma_qtr_pct), 1)
    bull_high = round(bull_low + 0.75 * sigma_qtr_pct, 1)
    bear_high = round(min(-3.0, base_mid - 0.65 * sigma_qtr_pct), 1)
    bear_low = round(bear_high - 0.85 * sigma_qtr_pct, 1)

    # Historical drawdown tail anchor for negative stress test
    dd_stress = round(min(bear_low, float(max_dd)), 1) if max_dd is not None else bear_low

    def _price_band(pct_lo: float, pct_hi: float) -> str:
        if latest_price is None or latest_price <= 0:
            return "N/A (No baseline price)"
        p_lo = latest_price * (1.0 + pct_lo / 100.0)
        p_hi = latest_price * (1.0 + pct_hi / 100.0)
        sym = "₹" if currency == "INR" else "$"
        return f"{sym}{min(p_lo, p_hi):,.2f} – {sym}{max(p_lo, p_hi):,.2f}"

    # Situation-specific drivers & limitations per scenario
    bear_situation_limits = [
        f"Trend-reversal timing cannot be called from lagging moving averages (SMA-20/50 only confirm AFTER an initial -{abs(bear_high):.1f}% drop has already occurred).",
        f"Volatility-band Bear floor ({bear_low:.1f}%) assumes normal Gaussian returns; historical max drawdown already reached {max_dd if max_dd is not None else 'N/A'}%, proving gap-down losses can overshoot quarterly 1-sigma bounds.",
    ]
    if observed_trend == "Positive":
        bear_situation_limits.insert(
            0,
            f"Positive-Trend Overconfidence Bias: Current trend looks constructive (Score {tech_score}/100"
            f"{f', period return {period_ret:+.1f}%' if period_ret is not None else ''}), which masks overcrowding risk if momentum buyers exit simultaneously."
        )
    if pe_ratio is not None and pe_ratio > 30:
        bear_situation_limits.append(
            f"Valuation De-Rating Risk: Elevated {pe_ratio:.1f}x P/E leaves thin margin of safety; even modest growth deceleration triggers multiple compression."
        )
    if inc_g is not None and inc_g < 0:
        bear_situation_limits.append(
            f"Fundamental Fragility Under Rally: Net earnings declined {abs(inc_g):.1f}% YoY, making any positive price trend vulnerable to rapid mean-reversion."
        )
    if de_ratio is not None and de_ratio > 1.2:
        bear_situation_limits.append(
            f"Leverage Amplification: Debt-to-Equity of {de_ratio:.2f}x magnifies equity drawdown severity during credit tightening."
        )

    bull_situation_limits = [
        "Counter-trend bounces inside weak regimes frequently fail near overhead SMA-50/SMA-200 supply zones (false-bottom / bull-trap risk).",
        "Historical filings update quarterly/annually and lag real-time demand recovery by 1–3 months.",
    ]
    if observed_trend == "Negative":
        bull_situation_limits.insert(
            0,
            f"Falling-Knife Uncertainty: Current trend is Negative (Score {tech_score}/100"
            f"{f', period return {period_ret:+.1f}%' if period_ret is not None else ''}); catching reversals before higher-low confirmation carries full drawdown exposure ({max_dd if max_dd is not None else 'N/A'}%)."
        )

    base_situation_limits = [
        "Range-bound models break down abruptly around scheduled quarterly earnings releases, RBI/Fed rate decisions, or unexpected M&A announcements.",
        f"Current baseline sits in a '{observed_trend}' trend state; sideways drift may compress option/realized volatility right before an expansion shock.",
    ]

    if observed_trend == "Positive":
        bull_title = "Bull Case (Primary Positive Trend Continuation)"
        bull_role = "Primary Trend Scenario"
        bear_title = "Bear Case (Alternate Negative Reversal Scenario)"
        bear_role = "Counter-Trend Alternate (Negative)"
        base_title = "Base Case (Trend Pause / Consolidation)"
        base_role = "Neutral / Consolidation Scenario"
    elif observed_trend == "Negative":
        bull_title = "Bull Case (Alternate Positive Recovery Scenario)"
        bull_role = "Counter-Trend Alternate (Positive)"
        bear_title = "Bear Case (Primary Downtrend Continuation)"
        bear_role = "Primary Trend Scenario"
        base_title = "Base Case (Stabilization / Base-Building)"
        base_role = "Neutral / Stabilization Scenario"
    else:
        bull_title = "Bull Case (Alternate Upside Breakout)"
        bull_role = "Upside Alternate Scenario"
        bear_title = "Bear Case (Alternate Downside Breakdown)"
        bear_role = "Downside Alternate (Negative)"
        base_title = "Base Case (Primary Range-Bound Path)"
        base_role = "Primary Mixed-Regime Scenario"

    bear_scenario = {
        "scenario": bear_title,
        "scenario_role": bear_role,
        "observed_trend": observed_trend,
        "is_counter_trend_alternate": observed_trend in ("Positive", "Mixed"),
        "horizon": "Next ~90 Trading Days",
        "estimated_return_range": f"{bear_low:.1f}% to {bear_high:.1f}% (Tail Stress: {dd_stress:.1f}%)",
        "implied_price_range": _price_band(bear_low, bear_high),
        "max_loss_reference_pct": max_dd if max_dd is not None else bear_low,
        "drivers": [
            "Positive momentum stalls on weakening volume, triggering stop-loss cascades below SMA-20/SMA-50."
            if observed_trend == "Positive"
            else "Margin compression, revenue slowdown, or valuation multiple de-rating toward sector lows.",
            f"Downside acceleration toward historical maximum drawdown ({max_dd:.2f}% peak-to-trough) if key support fails."
            if max_dd is not None
            else "Technical breakdown toward prior swing lows on negative MACD crossover.",
            "Adverse regulatory ruling, earnings/guidance miss, or macro risk-off selloff.",
        ],
        "invalidation_trigger": "Strong earnings beat with rising operating margins and sustained close above prior swing highs.",
        "situation_limitations": bear_situation_limits,
    }

    bull_scenario = {
        "scenario": bull_title,
        "scenario_role": bull_role,
        "observed_trend": observed_trend,
        "is_counter_trend_alternate": observed_trend == "Negative",
        "horizon": "Next ~90 Trading Days",
        "estimated_return_range": f"+{bull_low:.1f}% to +{bull_high:.1f}%",
        "implied_price_range": _price_band(bull_low, bull_high),
        "max_loss_reference_pct": None,
        "drivers": [
            "Mean-reversion rally triggered by oversold RSI recovery, improving earnings guidance, or short covering."
            if observed_trend == "Negative"
            else "Sustained earnings growth or margin expansion above consensus expectations.",
            "Price reclaims/holds above key moving averages (SMA-20/SMA-50) with positive MACD confirmation.",
            "Constructive news catalysts (earnings beat, contract wins, or easing macro yields).",
        ],
        "invalidation_trigger": "Breakdown below SMA-50 on elevated volume or unexpected guidance cut.",
        "situation_limitations": bull_situation_limits,
    }

    base_scenario = {
        "scenario": base_title,
        "scenario_role": base_role,
        "observed_trend": observed_trend,
        "is_counter_trend_alternate": False,
        "horizon": "Next ~90 Trading Days",
        "estimated_return_range": f"{base_mid - sigma_qtr_pct * 0.35:+.1f}% to {base_mid + sigma_qtr_pct * 0.35:+.1f}%",
        "implied_price_range": _price_band(base_mid - sigma_qtr_pct * 0.35, base_mid + sigma_qtr_pct * 0.35),
        "max_loss_reference_pct": None,
        "drivers": [
            "Quarterly fundamentals track existing historical margin and growth run-rates.",
            "Stock oscillates inside recent volatility envelope (+/- 0.35 quarterly sigma).",
            "Balanced news flow without material M&A or regulatory surprises.",
        ],
        "invalidation_trigger": "Sustained multi-week breakout outside the realized volatility band.",
        "situation_limitations": base_situation_limits,
    }

    # Put the Counter-Trend Alternate right alongside the Primary scenario for clear contrast
    if observed_trend == "Positive":
        return [bear_scenario, base_scenario, bull_scenario]
    return [bull_scenario, base_scenario, bear_scenario]


def build_uncertainty_and_limitations(
    vol_dd: Dict[str, Any],
    conflicts: Dict[str, Any],
    missing_audit: Dict[str, Any],
    observed_trend: str = "Mixed",
    fundamental: Optional[Dict[str, Any]] = None,
    technical: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    """Explains situation-specific uncertainty and methodological limits for the observed trend & risk profile."""
    limitations: List[Dict[str, str]] = []

    max_dd = vol_dd.get("max_drawdown_pct")
    var_95 = vol_dd.get("var_95_daily_pct")
    rec_needed = vol_dd.get("recovery_needed_pct")
    tech_score = (technical or {}).get("technical_score")
    pe = ((fundamental or {}).get("valuation_analysis") or {}).get("pe_ratio")

    if observed_trend == "Positive":
        limitations.append({
            "area": "Positive Trend Reversal & Momentum Blind Spots",
            "detail": (
                f"Because the current trend is Positive (Technical Score: {tech_score or 'N/A'}/100), indicator-based models "
                f"inherently lag inflection tops. Overcrowded positioning can unwind sharply into the Alternate Negative Scenario "
                f"before SMA-20/SMA-50 cross bearish"
                f"{f', especially at {pe:.1f}x P/E' if pe is not None and pe > 28 else ''}."
            ),
        })
    elif observed_trend == "Negative":
        limitations.append({
            "area": "Downtrend Turnaround & False-Bottom Uncertainty",
            "detail": (
                f"With the active trend Negative (Technical Score: {tech_score or 'N/A'}/100), Alternate Positive Recovery bands "
                f"face heavy overhead resistance and value-trap risk until earnings revisions inflect upward."
            ),
        })
    else:
        limitations.append({
            "area": "Mixed Regime & Breakout Direction Uncertainty",
            "detail": (
                "With directional indicators split, directional models suffer whipsaw false signals until price establishes "
                "a confirmed multi-week breakout beyond the volatility band."
            ),
        })

    if max_dd is not None:
        limitations.append({
            "area": "Maximum Drawdown Tail Risk Beyond 95% Daily VaR",
            "detail": (
                f"Empirical 95% daily VaR ({var_95 or 'N/A'}%) excludes the worst 5% crash days. Realized peak-to-trough "
                f"maximum drawdown reached {max_dd:.2f}% (requiring a +{rec_needed or 0:.2f}% rebound just to break even), "
                f"and future systemic shocks can exceed past drawdowns."
            ),
        })

    limitations.extend([
        {
            "area": "Financial Reporting Frequency Lag",
            "detail": (
                "Fundamental statements update quarterly or annually; balance-sheet leverage or margin shifts occurring mid-quarter "
                "are not visible until formal exchange filings are published."
            ),
        },
        {
            "area": "Cross-Agent Signal Timing Mismatch",
            "detail": (
                f"Agent 4 reacts immediately to daily price ticks while Agent 3 reflects historical filings and Agent 5 tracks media bursts "
                f"({conflicts.get('conflict_count', 0)} active divergence(s) noted)."
            ),
        },
        {
            "area": "NLP & Quantitative Model Boundaries",
            "detail": (
                "Automated sentiment classification can misread irony or nuanced analyst commentary, while technical sequences decay rapidly beyond short horizons."
            ),
        },
    ])

    if missing_audit.get("total_issues", 0) > 0:
        limitations.append({
            "area": "Audited Telemetry Gaps",
            "detail": f"{missing_audit['total_issues']} missing or outdated data flag(s) directly cap overall research certainty.",
        })
    return limitations


def _compute_scores(
    vol_dd: Dict[str, Any],
    fin_sector: Dict[str, Any],
    conflicts: Dict[str, Any],
    missing_audit: Dict[str, Any],
    news: Optional[Dict[str, Any]],
) -> Tuple[float, str, float, str]:
    """Computes composite Risk Score (0-100, higher=riskier) and Reliability Score (0-100, higher=more trustworthy)."""
    # 1. Risk Score
    risk = 20.0
    vol_ann = vol_dd.get("annualized_volatility_20d_pct") or vol_dd.get("period_annualized_volatility_pct") or 22.0
    max_dd = abs(vol_dd.get("max_drawdown_pct") or 12.0)

    if vol_ann >= 40: risk += 24
    elif vol_ann >= 28: risk += 16
    elif vol_ann >= 18: risk += 8

    if max_dd >= 35: risk += 18
    elif max_dd >= 20: risk += 11
    elif max_dd >= 10: risk += 5

    high_fin = sum(1 for r in (fin_sector.get("financial_risks") or []) if r["severity"] == "High")
    med_fin = sum(1 for r in (fin_sector.get("financial_risks") or []) if r["severity"] == "Medium")
    risk += min(25.0, high_fin * 9.0 + med_fin * 4.5)

    high_conf = conflicts.get("high_severity_conflicts", 0)
    tot_conf = conflicts.get("conflict_count", 0)
    risk += min(18.0, high_conf * 9.0 + max(0, tot_conf - high_conf) * 4.0)

    if news and news.get("overall_sentiment") == "Negative":
        risk += 7.0

    risk_score = round(max(10.0, min(98.0, risk)), 1)
    if risk_score >= 70:
        risk_level = "High"
    elif risk_score >= 50:
        risk_level = "Elevated"
    elif risk_score >= 32:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    # 2. Reliability Score
    reliability = 96.0
    reliability -= missing_audit.get("high_severity_count", 0) * 14.0
    reliability -= missing_audit.get("medium_severity_count", 0) * 6.0
    low_issues = max(0, missing_audit.get("total_issues", 0) - missing_audit.get("high_severity_count", 0) - missing_audit.get("medium_severity_count", 0))
    reliability -= low_issues * 2.5
    reliability -= conflicts.get("high_severity_conflicts", 0) * 8.0
    reliability -= max(0, conflicts.get("conflict_count", 0) - conflicts.get("high_severity_conflicts", 0)) * 3.5

    reliability_score = round(max(20.0, min(98.0, reliability)), 1)
    if reliability_score >= 82:
        grade = "A"
    elif reliability_score >= 68:
        grade = "B"
    elif reliability_score >= 52:
        grade = "C"
    else:
        grade = "D"

    return risk_score, risk_level, reliability_score, grade


def _generate_executive_summary(
    name: str,
    ticker: str,
    market: str,
    period: str,
    risk_score: float,
    risk_level: str,
    reliability_score: float,
    reliability_grade: str,
    vol_dd: Dict[str, Any],
    fin_sector: Dict[str, Any],
    conflicts: Dict[str, Any],
    missing_audit: Dict[str, Any],
) -> str:
    vol_txt = (
        f"20-day annualized volatility stands at {vol_dd.get('annualized_volatility_20d_pct')}% "
        f"({vol_dd.get('volatility_regime')}) with a period maximum drawdown of {vol_dd.get('max_drawdown_pct')}% "
        f"(empirical 95% daily VaR: {vol_dd.get('var_95_daily_pct')}%)."
        if vol_dd.get("available")
        else "Insufficient OHLCV sessions prevented full drawdown and volatility computation."
    )

    conf_cnt = conflicts.get("conflict_count", 0)
    conf_txt = (
        f"Cross-Agent Conflict Audit flagged {conf_cnt} disagreement(s) ({conflicts['alignment_status']}): "
        f"{conflicts['conflicts'][0]['headline']}."
        if conf_cnt > 0
        else f"Agents 3, 4, and 5 demonstrate {conflicts['alignment_status']} with no major directional contradiction."
    )

    gap_cnt = missing_audit.get("total_issues", 0)
    gap_txt = (
        f"Data Reliability Audit identified {gap_cnt} missing or staleness note(s) impacting overall conviction."
        if gap_cnt > 0
        else "All evaluated financial filings, price history, and news feeds passed completeness checks."
    )

    top_fin = (fin_sector.get("financial_risks") or [{}])[0].get("category", "Standard Operating Exposure")
    return (
        f"**Executive Risk & Reliability Dossier — {name} ({ticker}, {market} • {period})**\n\n"
        f"**1. Composite Assessment**: Overall Risk Level is **{risk_level}** (Risk Score: {risk_score}/100) while "
        f"combined research findings carry a **Grade {reliability_grade}** Reliability Score ({reliability_score}/100).\n\n"
        f"**2. Market Volatility & Drawdown**: {vol_txt}\n\n"
        f"**3. Financial & Sector Profile ({fin_sector.get('sector')})**: Primary fundamental monitorable is **{top_fin}**, "
        f"alongside structural sector risks specific to {fin_sector.get('sector')}.\n\n"
        f"**4. Cross-Agent Consistency**: {conf_txt}\n\n"
        f"**5. Missing / Outdated Data & Limits**: {gap_txt} Investors should weigh Bull/Base/Bear scenario bands rather than single-point projections."
    )


def run_risk_agent_analysis(
    ticker: str,
    market: str,
    company_name: Optional[str] = None,
    period: str = "1 Year",
    precomputed_fundamental: Optional[Dict[str, Any]] = None,
    precomputed_technical: Optional[Dict[str, Any]] = None,
    precomputed_news: Optional[Dict[str, Any]] = None,
    skip_agents: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Master entrypoint for Agent 6: Risk & Reliability Agent.
    Orchestrates Agents 3, 4, and 5 safely (isolating partial failures as audited data gaps),
    evaluates volatility/drawdown, cross-agent conflicts, missing/outdated disclosures, and scenarios.
    """
    clean_ticker = ticker.strip().upper()
    market_upper = market.strip().upper()
    valid_period = period if period in PERIOD_TO_DAYS else "1 Year"
    skipped = skip_agents or {}

    agent_errors: Dict[str, str] = {}

    fundamental = precomputed_fundamental
    if fundamental is None:
        if "fundamental" in skipped:
            agent_errors["Agent 3 (Fundamental)"] = skipped["fundamental"]
        else:
            try:
                fundamental = run_fundamental_agent_analysis(clean_ticker, market_upper, company_name=company_name)
            except Exception as exc:
                agent_errors["Agent 3 (Fundamental)"] = str(exc)

    technical = precomputed_technical
    if technical is None:
        if "technical" in skipped:
            agent_errors["Agent 4 (Technical)"] = skipped["technical"]
        else:
            try:
                technical = run_technical_agent_analysis(
                    clean_ticker,
                    market_upper,
                    company_name=company_name,
                    period=valid_period,
                    include_forecast=True,
                    forecast_days=14,
                )
            except Exception as exc:
                agent_errors["Agent 4 (Technical)"] = str(exc)

    news = precomputed_news
    if news is None:
        if "news_sentiment" in skipped:
            agent_errors["Agent 5 (News & Sentiment)"] = skipped["news_sentiment"]
        else:
            try:
                news = run_news_sentiment_analysis(clean_ticker, market_upper, company_name=company_name, max_articles=20)
            except Exception as exc:
                agent_errors["Agent 5 (News & Sentiment)"] = str(exc)

    if fundamental is None and technical is None and news is None:
        raise ValueError(f"All upstream research agents failed to retrieve telemetry for {clean_ticker} ({market_upper}).")

    resolved_name = (
        company_name
        or (fundamental or {}).get("company_name")
        or (technical or {}).get("company_name")
        or (news or {}).get("company_name")
        or clean_ticker
    )
    currency = (
        (technical or {}).get("currency")
        or (fundamental or {}).get("currency")
        or ("INR" if market_upper in ("NSE", "BSE") else "USD")
    )

    chart_series = (technical or {}).get("chart_series") or []
    vol_dd = analyze_volatility_and_drawdown(chart_series, (technical or {}).get("volatility_metrics"), currency=currency)
    fin_sector = identify_financial_and_sector_risks(fundamental, market_upper, sector_override=(technical or {}).get("sector"))
    conflicts = detect_cross_agent_conflicts(fundamental, technical, news)
    missing_audit = audit_missing_and_outdated_information(fundamental, technical, news, agent_errors)

    latest_price = vol_dd.get("latest_price") or ((technical or {}).get("trend_summary") or {}).get("latest_close")
    observed_trend = _detect_observed_trend(technical, fundamental, news)
    scenarios = build_alternative_scenarios(
        latest_price=latest_price,
        currency=currency,
        vol_ann_pct=vol_dd.get("annualized_volatility_20d_pct") or vol_dd.get("period_annualized_volatility_pct"),
        fundamental=fundamental,
        technical=technical,
        news=news,
        vol_dd=vol_dd,
    )
    uncertainty_limitations = build_uncertainty_and_limitations(
        vol_dd,
        conflicts,
        missing_audit,
        observed_trend=observed_trend,
        fundamental=fundamental,
        technical=technical,
    )

    risk_score, risk_level, reliability_score, reliability_grade = _compute_scores(
        vol_dd=vol_dd,
        fin_sector=fin_sector,
        conflicts=conflicts,
        missing_audit=missing_audit,
        news=news,
    )

    executive_summary = _generate_executive_summary(
        name=resolved_name,
        ticker=clean_ticker,
        market=market_upper,
        period=valid_period,
        risk_score=risk_score,
        risk_level=risk_level,
        reliability_score=reliability_score,
        reliability_grade=reliability_grade,
        vol_dd=vol_dd,
        fin_sector=fin_sector,
        conflicts=conflicts,
        missing_audit=missing_audit,
    )

    agent_snapshots = {
        "fundamental": {
            "available": fundamental is not None,
            "score": ((fundamental or {}).get("health_score") or {}).get("score"),
            "grade": ((fundamental or {}).get("health_score") or {}).get("grade"),
            "verdict": ((fundamental or {}).get("health_score") or {}).get("verdict"),
            "reporting_period": (fundamental or {}).get("reporting_period"),
            "revenue_growth_yoy": ((fundamental or {}).get("revenue_earnings_analysis") or {}).get("revenue_growth_yoy"),
            "earnings_growth_yoy": ((fundamental or {}).get("revenue_earnings_analysis") or {}).get("earnings_growth_yoy"),
            "net_margin_pct": ((fundamental or {}).get("profitability_analysis") or {}).get("net_margin_pct"),
            "debt_to_equity": ((fundamental or {}).get("debt_stability_analysis") or {}).get("debt_to_equity"),
        },
        "technical": {
            "available": technical is not None,
            "signal": (technical or {}).get("overall_signal"),
            "score": (technical or {}).get("technical_score"),
            "period_return_pct": ((technical or {}).get("trend_summary") or {}).get("period_return_pct"),
            "trend_regime": ((technical or {}).get("trend_summary") or {}).get("trend_regime"),
            "sessions": ((technical or {}).get("trend_summary") or {}).get("trading_sessions"),
        },
        "news_sentiment": {
            "available": news is not None and (news.get("article_count") or 0) > 0,
            "sentiment": (news or {}).get("overall_sentiment"),
            "score": (news or {}).get("sentiment_score"),
            "article_count": (news or {}).get("article_count", 0),
            "official_count": len((news or {}).get("official_announcements") or []),
        },
    }

    now_utc = datetime.now(timezone.utc)
    return {
        "trace_id": str(uuid.uuid4()),
        "ticker": clean_ticker,
        "company_name": resolved_name,
        "market": market_upper,
        "currency": currency,
        "period": valid_period,
        "data_sources": "Cross-Agent Telemetry (Agents 3, 4 & 5)",
        "retrieved_at_utc": now_utc.isoformat(),
        "retrieved_at_local": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall_risk_level": risk_level,
        "risk_score": risk_score,
        "reliability_score": reliability_score,
        "reliability_grade": reliability_grade,
        "volatility_drawdown": vol_dd,
        "financial_sector_risks": fin_sector,
        "cross_agent_conflicts": conflicts,
        "missing_outdated_audit": missing_audit,
        "alternative_scenarios": scenarios,
        "uncertainty_limitations": uncertainty_limitations,
        "agent_snapshots": agent_snapshots,
        "executive_summary": executive_summary,
        "disclaimer": RISK_DISCLAIMER_TEXT,
    }
