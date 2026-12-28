"""
orchestrator_service.py
=======================
Task 13.5 — Central Multi-Agent Orchestrator Service

Coordinates all three Stockly specialist agents without duplicating provider,
calculation, or ML model logic:
  1. Fundamental Agent (`analyze_company_fundamentals`)
  2. Technical Agent (`analyze_stock_technicals` + optional `generate_stock_forecast`)
  3. News & Sentiment Agent (`run_news_sentiment_agent`)

Design Guarantees:
  - Executes agents concurrently using bounded threads with a real non-blocking
    shared timeout deadline (`concurrent.futures.wait` + `shutdown(wait=False)`).
  - Isolates per-agent failures/timeouts so healthy agents still succeed.
  - Distinguishes `SUCCESS`, `UNAVAILABLE`, `FAILED`, `TIMED_OUT`, and `SKIPPED`.
  - Synthesizes an evidence-only `combined_summary` grounded strictly in
    measured agent outputs (no invented recommendations or fabricated metrics).
  - Reuses existing PostgreSQL `ResearchTask` & `ResearchReport` persistence via
    `research_service` when `persist=True` with an authenticated DB session.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
import logging
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

try:
    from app.models.research_task import ResearchTask
    from app.services.forecast_service import generate_stock_forecast
    from app.services.fundamental_agent_service import (
        analyze_company_fundamentals,
        sanitize_for_strict_json,
    )
    from app.services.news_sentiment_service import run_news_sentiment_agent
    from app.services.research_service import (
        complete_research_task,
        fail_research_task,
        mark_research_processing,
        update_task_data_retrieval,
    )
    from app.services.report_generator_service import generate_markdown_research_report
    from app.services.risk_agent_service import (
        _derive_risk_factors_and_level,
        analyze_stock_risk,
        evaluate_devils_advocate_from_outputs,
    )
    from app.services.technical_agent_service import (
        analyze_stock_technicals,
        resolve_symbol_and_market,
    )
except ImportError:
    from backend.app.models.research_task import ResearchTask
    from backend.app.services.forecast_service import generate_stock_forecast
    from backend.app.services.fundamental_agent_service import (
        analyze_company_fundamentals,
        sanitize_for_strict_json,
    )
    from backend.app.services.news_sentiment_service import run_news_sentiment_agent
    from backend.app.services.research_service import (
        complete_research_task,
        fail_research_task,
        mark_research_processing,
        update_task_data_retrieval,
    )
    from backend.app.services.report_generator_service import generate_markdown_research_report
    from backend.app.services.risk_agent_service import (
        _derive_risk_factors_and_level,
        analyze_stock_risk,
        evaluate_devils_advocate_from_outputs,
    )
    from backend.app.services.technical_agent_service import (
        analyze_stock_technicals,
        resolve_symbol_and_market,
    )


logger = logging.getLogger(__name__)

ORCHESTRATOR_DISCLAIMER = (
    "Multi-Agent Orchestrator outputs combine Fundamental, Technical (plus optional Forecast), "
    "and News & Sentiment Agent measurements strictly from retrieved public/exchange data and "
    "validated offline models. This unified report is informational only and does NOT "
    "constitute financial or investment advice."
)

MAX_AGENT_RETRIES: int = 2

_UNAVAILABLE_ERROR_CODES = frozenset({
    "NOT_FOUND",
    "EMPTY_DATASET",
    "STALE_DATA",
    "INSUFFICIENT_HISTORY",
    "INSUFFICIENT_BARS",
    "UNAVAILABLE",
    "NO_NEWS_AVAILABLE",
    "FORECAST_UNAVAILABLE",
    "RISK_UNAVAILABLE",
})

_NON_RETRYABLE_ERROR_CODES = _UNAVAILABLE_ERROR_CODES | frozenset({
    "INVALID_SYMBOL",
    "SCHEMA_VALIDATION_ERROR",
    "INVALID_RESPONSE",
})

_TRANSIENT_ERROR_CODES = frozenset({
    "PROVIDER_ERROR",
    "NETWORK_ERROR",
    "RATE_LIMITED",
    "SERVICE_UNAVAILABLE",
    "TEMPORARY_FAILURE",
    "CONNECTION_ERROR",
    "DNS_ERROR",
    "UPSTREAM_5XX",
})

_TRANSIENT_ERROR_KEYWORDS = (
    "temporarily unavailable",
    "temporary failure",
    "connection reset",
    "connection aborted",
    "connection refused",
    "rate limit",
    "too many requests",
    "429",
    "502",
    "503",
    "504",
    "dns",
    "transient",
    "try again",
    "socket timeout",
)


class SupervisorState(TypedDict, total=False):
    ticker: str
    market: Optional[str]
    company_name: Optional[str]
    analysis_period: str
    clean_period: str
    forecast_period: str
    risk_period: str
    forecast_horizon: str
    clean_horizon: str
    horizon_sessions: int
    news_window_days: int
    news_max_items_per_source: int
    include_technical_series: bool
    include_forecast: bool
    include_news_items: bool
    include_risk: bool
    agent_timeout_sec: float
    max_retries: int
    persist: bool
    db: Optional[Session]
    user_id: Optional[UUID]
    orchestrated_at_utc: str
    request_valid: bool
    normalized_symbol: Optional[str]
    resolved_market: Optional[str]
    selected_agents: List[str]
    pending_agents: List[str]
    retry_counts: Dict[str, int]
    raw_outputs: Dict[str, Optional[Dict[str, Any]]]
    agent_statuses: Dict[str, Dict[str, Any]]
    validation_errors: List[Dict[str, str]]
    da_res: Optional[Dict[str, Any]]
    combined_summary: Dict[str, Any]
    data_sources: List[Dict[str, Any]]
    timestamps: Dict[str, Any]
    persistence: Dict[str, Any]
    stage_history: List[str]
    error_code: Optional[str]
    error: Optional[str]
    response_payload: Dict[str, Any]


def _is_retryable_failure(agent_status: Dict[str, Any]) -> bool:
    """Return True strictly for transient FAILED errors eligible for bounded retry."""
    if agent_status.get("status") != "FAILED":
        return False
    err_code = str(agent_status.get("error_code") or "").upper()
    if err_code in _NON_RETRYABLE_ERROR_CODES:
        return False
    if err_code in _TRANSIENT_ERROR_CODES:
        return True
    err_msg = str(agent_status.get("error") or "").lower()
    return any(kw in err_msg for kw in _TRANSIENT_ERROR_KEYWORDS)


def _validate_agent_output_schema(agent_key: str, result: Any) -> Tuple[bool, Optional[str]]:
    """Validate structured output contracts for specialist agents without inventing data."""
    if not isinstance(result, dict):
        return False, f"{agent_key} output must be a dict."
    if not result.get("success"):
        return False, f"{agent_key} output missing success=True."

    if agent_key == "fundamental":
        if not isinstance(result.get("analysis"), dict):
            return False, "fundamental output missing dict field 'analysis'."
    elif agent_key == "technical":
        if not isinstance(result.get("trend_analysis"), dict) and not isinstance(result.get("metadata"), dict):
            return False, "technical output missing dict fields 'trend_analysis' and 'metadata'."
    elif agent_key == "forecast":
        if result.get("forecast_status") == "UNAVAILABLE":
            return True, None
        if not isinstance(result.get("forecast_points"), list):
            return False, "forecast output missing list field 'forecast_points'."
    elif agent_key == "news_sentiment":
        sent_status = result.get("sentiment_status")
        if sent_status not in ("AVAILABLE", "UNAVAILABLE"):
            return False, f"news_sentiment invalid sentiment_status '{sent_status}'."
        if sent_status == "AVAILABLE" and not isinstance(result.get("summary"), dict):
            return False, "news_sentiment AVAILABLE output missing dict field 'summary'."
    elif agent_key == "risk_analysis":
        if result.get("risk_status") == "UNAVAILABLE":
            return True, None
        if not isinstance(result.get("historical_risk_metrics"), dict):
            return False, "risk_analysis output missing dict field 'historical_risk_metrics'."
    return True, None


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _classify_agent_outcome(
    agent_key: str,
    result: Optional[Dict[str, Any]],
    duration_ms: int,
    timed_out: bool = False,
    exception: Optional[BaseException] = None,
) -> Dict[str, Any]:
    if timed_out:
        return {
            "agent": agent_key,
            "status": "TIMED_OUT",
            "success": False,
            "duration_ms": duration_ms,
            "data_source": None,
            "retrieved_at": None,
            "freshness_status": "unknown",
            "error_code": "TIMEOUT",
            "error": f"{agent_key} execution exceeded timeout limit.",
        }

    if exception is not None:
        return {
            "agent": agent_key,
            "status": "FAILED",
            "success": False,
            "duration_ms": duration_ms,
            "data_source": None,
            "retrieved_at": None,
            "freshness_status": "unavailable",
            "error_code": "AGENT_EXCEPTION",
            "error": str(exception),
        }

    if not isinstance(result, dict):
        return {
            "agent": agent_key,
            "status": "FAILED",
            "success": False,
            "duration_ms": duration_ms,
            "data_source": None,
            "retrieved_at": None,
            "freshness_status": "unavailable",
            "error_code": "INVALID_RESPONSE",
            "error": f"{agent_key} returned non-dictionary response.",
        }

    # News & Sentiment can return success=True with sentiment_status="UNAVAILABLE"
    if agent_key == "news_sentiment":
        sent_status = result.get("sentiment_status")
        meta = result.get("metadata") or {}
        if result.get("success") and sent_status == "AVAILABLE":
            avail_providers = [
                p.get("provider_name") or p.get("provider_id")
                for p in (result.get("provider_statuses") or [])
                if p.get("status") == "AVAILABLE"
            ]
            return {
                "agent": agent_key,
                "status": "SUCCESS",
                "success": True,
                "duration_ms": duration_ms,
                "data_source": ", ".join(avail_providers) or "News & Official Announcement Providers",
                "retrieved_at": meta.get("retrieved_at_utc"),
                "freshness_status": meta.get("freshness_status") or "unknown",
                "error_code": None,
                "error": None,
            }
        if result.get("success") and sent_status == "UNAVAILABLE":
            return {
                "agent": agent_key,
                "status": "UNAVAILABLE",
                "success": False,
                "duration_ms": duration_ms,
                "data_source": None,
                "retrieved_at": meta.get("retrieved_at_utc"),
                "freshness_status": meta.get("freshness_status") or "unavailable",
                "error_code": "NO_NEWS_AVAILABLE",
                "error": "No live financial news or official announcements were available within the requested window.",
            }

    if result.get("success"):
        meta = result.get("metadata") or {}
        retrieved = (
            result.get("retrieved_at")
            or meta.get("latest_data_timestamp")
            or meta.get("analysis_timestamp")
            or result.get("generated_at")
        )
        freshness = meta.get("freshness_status") or meta.get("data_quality_status") or "available"
        src = result.get("data_source") or meta.get("data_source")
        if agent_key == "forecast":
            f_status = result.get("forecast_status")
            if f_status == "UNAVAILABLE":
                return {
                    "agent": agent_key,
                    "status": "UNAVAILABLE",
                    "success": False,
                    "duration_ms": duration_ms,
                    "data_source": src,
                    "retrieved_at": retrieved,
                    "freshness_status": "unavailable",
                    "error_code": result.get("error_code") or "FORECAST_UNAVAILABLE",
                    "error": result.get("error") or "Forecast unavailable for this ticker/history.",
                }
        if agent_key == "risk_analysis" and result.get("risk_status") == "UNAVAILABLE":
            return {
                "agent": agent_key,
                "status": "UNAVAILABLE",
                "success": False,
                "duration_ms": duration_ms,
                "data_source": src,
                "retrieved_at": retrieved,
                "freshness_status": "unavailable",
                "error_code": result.get("error_code") or "RISK_UNAVAILABLE",
                "error": result.get("error") or "Risk analysis unavailable for this ticker/history.",
            }
        return {
            "agent": agent_key,
            "status": "SUCCESS",
            "success": True,
            "duration_ms": duration_ms,
            "data_source": src,
            "retrieved_at": retrieved,
            "freshness_status": freshness,
            "error_code": None,
            "error": None,
        }

    err_code = str(result.get("error_code") or "").upper()
    err_msg = str(result.get("error") or "Agent returned unsuccessful result.")
    err_lower = err_msg.lower()
    if (
        err_code in _UNAVAILABLE_ERROR_CODES
        or "not found" in err_lower
        or "unavailable" in err_lower
        or "stale" in err_lower
        or "no data" in err_lower
    ):
        mapped_status = "UNAVAILABLE"
    else:
        mapped_status = "FAILED"

    return {
        "agent": agent_key,
        "status": mapped_status,
        "success": False,
        "duration_ms": duration_ms,
        "data_source": result.get("data_source"),
        "retrieved_at": result.get("retrieved_at"),
        "freshness_status": (result.get("metadata") or {}).get("freshness_status") or "unavailable",
        "error_code": err_code or "AGENT_ERROR",
        "error": err_msg,
    }


def _resolve_best_company_name(
    explicit_company_name: Optional[str],
    normalized_symbol: str,
    fundamental_res: Optional[Dict[str, Any]],
    technical_res: Optional[Dict[str, Any]],
    news_res: Optional[Dict[str, Any]],
    risk_res: Optional[Dict[str, Any]] = None,
) -> str:
    if explicit_company_name and explicit_company_name.strip():
        return explicit_company_name.strip()
    for candidate in (
        (fundamental_res or {}).get("company_name"),
        ((technical_res or {}).get("metadata") or {}).get("company_name"),
        ((news_res or {}).get("metadata") or {}).get("company_name"),
        ((risk_res or {}).get("metadata") or {}).get("company_name"),
    ):
        if candidate and str(candidate).strip() and str(candidate).strip().upper() != normalized_symbol:
            return str(candidate).strip()
    return normalized_symbol


def _build_combined_summary(
    *,
    normalized_symbol: str,
    resolved_market: str,
    company_name: str,
    agent_statuses: Dict[str, Dict[str, Any]],
    fundamental_res: Optional[Dict[str, Any]],
    technical_res: Optional[Dict[str, Any]],
    forecast_res: Optional[Dict[str, Any]],
    news_res: Optional[Dict[str, Any]],
    risk_res: Optional[Dict[str, Any]] = None,
    da_res: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a strictly factual, evidence-only cross-agent summary using ONLY measured
    outputs from successful agents. Zero fabricated predictions or investment advice.
    """
    limitations: List[str] = []
    errors: List[Dict[str, str]] = []
    narrative_parts: List[str] = []

    core_agents = ("fundamental", "technical", "news_sentiment")
    succeeded_core = [k for k in core_agents if agent_statuses[k]["status"] == "SUCCESS"]

    for key, st in agent_statuses.items():
        if st["status"] in ("FAILED", "TIMED_OUT"):
            errors.append({
                "agent": key,
                "status": st["status"],
                "error_code": str(st.get("error_code") or "ERROR"),
                "message": str(st.get("error") or "Execution failed."),
            })
            limitations.append(f"{key}: {st['status']} — {st.get('error')}")
        elif st["status"] == "UNAVAILABLE":
            limitations.append(f"{key}: UNAVAILABLE — {st.get('error')}")

    # 1. Fundamental highlight (measured only)
    fundamental_summary: Dict[str, Any] = {"available": False}
    if agent_statuses["fundamental"]["status"] == "SUCCESS" and isinstance(fundamental_res, dict):
        analysis = fundamental_res.get("analysis") or {}
        rev_list = analysis.get("revenue_earnings") or []
        prof_list = analysis.get("profitability") or []
        debt_list = analysis.get("debt_stability") or []
        ratio_list = analysis.get("financial_ratios") or []
        prof_cls = analysis.get("profitability_classification") or {}
        cls_detail = prof_cls.get("detail") or []
        cls_summary = prof_cls.get("summary") or []
        quality = analysis.get("data_quality") or {}

        latest_rev = rev_list[-1] if isinstance(rev_list, list) and rev_list else {}
        latest_prof = prof_list[-1] if isinstance(prof_list, list) and prof_list else {}
        latest_debt = debt_list[-1] if isinstance(debt_list, list) and debt_list else {}
        latest_rat = ratio_list[-1] if isinstance(ratio_list, list) and ratio_list else {}

        tier = cls_detail[-1].get("Classification") if isinstance(cls_detail, list) and cls_detail else None
        if not tier and isinstance(cls_summary, list):
            for row in cls_summary:
                if row.get("Item") == "Overall Profitability Class":
                    tier = row.get("Value")
                    break

        roe = latest_rat.get("ROE_%")
        net_margin = latest_prof.get("Net_Profit_Margin_%")
        rev_growth = latest_rev.get("Revenue_Growth_%")
        dte = latest_debt.get("Debt_to_Equity_Ratio")
        dq_status = quality.get("status")
        if not dq_status and isinstance(cls_summary, list):
            for row in cls_summary:
                if row.get("Item") == "Data Quality Status":
                    dq_status = row.get("Value")
                    break

        fundamental_summary = {
            "available": True,
            "sector": fundamental_res.get("sector"),
            "industry": fundamental_res.get("industry"),
            "currency": fundamental_res.get("currency"),
            "market_price": fundamental_res.get("market_price"),
            "profitability_classification": tier,
            "revenue_growth_yoy_pct": rev_growth,
            "net_margin_pct": net_margin,
            "roe_pct": roe,
            "debt_to_equity": dte,
            "data_quality_status": dq_status,
        }
        parts = [f"Fundamentals ({fundamental_res.get('sector') or 'Equity'})"]
        if tier:
            parts.append(f"classification={tier}")
        if net_margin is not None:
            parts.append(f"net margin={net_margin}%")
        if roe is not None:
            parts.append(f"ROE={roe}%")
        if rev_growth is not None:
            parts.append(f"YoY revenue growth={rev_growth}%")
        narrative_parts.append(", ".join(parts) + ".")

    # 2. Technical (+ optional forecast) highlight (measured only)
    technical_summary: Dict[str, Any] = {"available": False}
    if agent_statuses["technical"]["status"] == "SUCCESS" and isinstance(technical_res, dict):
        t_meta = technical_res.get("metadata") or {}
        latest = technical_res.get("latest_market_values") or {}
        trend = technical_res.get("trend_analysis") or {}
        vol = technical_res.get("volatility_summary") or {}
        inds = technical_res.get("indicators") or {}
        rsi_val = (inds.get("rsi_14") or {}).get("value") if isinstance(inds.get("rsi_14"), dict) else inds.get("rsi_14")

        technical_summary = {
            "available": True,
            "latest_bar_date": t_meta.get("latest_bar_date"),
            "latest_close": latest.get("close"),
            "trend": trend.get("classification") or trend.get("overall_trend") or trend.get("direction"),
            "volatility_regime": vol.get("volatility_regime") or vol.get("regime"),
            "rsi_14": rsi_val,
            "freshness_status": t_meta.get("freshness_status"),
        }
        for w in t_meta.get("validation_warnings") or []:
            limitations.append(f"technical warning: {w}")

        t_parts = [f"Technicals as of {t_meta.get('latest_bar_date')}"]
        if latest.get("close") is not None:
            t_parts.append(f"close={latest.get('close')}")
        if technical_summary["trend"]:
            t_parts.append(f"trend={technical_summary['trend']}")
        if technical_summary["volatility_regime"]:
            t_parts.append(f"volatility={technical_summary['volatility_regime']}")
        if rsi_val is not None:
            t_parts.append(f"RSI(14)={rsi_val}")
        narrative_parts.append(", ".join(t_parts) + ".")

    forecast_summary: Dict[str, Any] = {"available": False}
    if "forecast" in agent_statuses and agent_statuses["forecast"]["status"] == "SUCCESS" and isinstance(forecast_res, dict):
        f_meta = forecast_res.get("method") or forecast_res.get("model_metadata") or {}
        f_top_meta = forecast_res.get("metadata") or {}
        f_proj = forecast_res.get("summary_projection") or {}
        pts = forecast_res.get("forecast_points") or []
        end_pt = pts[-1] if pts else {}
        end_price = f_proj.get("horizon_end_estimate") or end_pt.get("point_estimate") or end_pt.get("predicted_price")
        exp_pct = f_proj.get("expected_pct_change") if f_proj.get("expected_pct_change") is not None else end_pt.get("expected_return_pct")
        horizon_code = f_top_meta.get("horizon_code") or f_meta.get("horizon") or forecast_res.get("horizon")

        forecast_summary = {
            "available": True,
            "horizon": horizon_code,
            "model_kind": f_meta.get("model_kind"),
            "model_name": f_meta.get("method_name") or f_meta.get("model_name"),
            "model_version": f_meta.get("model_version"),
            "forecast_end_date": end_pt.get("date"),
            "forecast_end_price": end_price,
            "expected_return_pct": exp_pct,
            "fallback_reason": f_meta.get("fallback_reason"),
        }
        for lim in forecast_res.get("limitations") or []:
            limitations.append(f"forecast: {lim}")
        if end_price is not None:
            narrative_parts.append(
                f"Forecast ({horizon_code}, {f_meta.get('model_kind')}): "
                f"projected horizon close={end_price} ({exp_pct}%)."
            )

    # 3. News & Sentiment highlight (measured only)
    news_summary: Dict[str, Any] = {"available": False}
    if agent_statuses["news_sentiment"]["status"] == "SUCCESS" and isinstance(news_res, dict):
        n_meta = news_res.get("metadata") or {}
        n_sum = news_res.get("summary") or {}
        overall = n_sum.get("overall") or {}
        news_blk = n_sum.get("news") or {}
        off_blk = n_sum.get("official_announcements") or {}

        news_summary = {
            "available": True,
            "classified_items_count": n_meta.get("classified_items_count"),
            "duplicates_removed": n_meta.get("duplicates_removed"),
            "freshness_status": n_meta.get("freshness_status"),
            "overall_dominant_label": overall.get("dominant_label"),
            "overall_mean_confidence": overall.get("mean_confidence"),
            "overall_mean_sentiment_score": overall.get("mean_sentiment_score"),
            "news_dominant_label": news_blk.get("dominant_label"),
            "news_count": news_blk.get("count"),
            "official_announcements_dominant_label": off_blk.get("dominant_label"),
            "official_announcements_count": off_blk.get("count"),
            "has_commercial_license_restrictions": n_meta.get("has_commercial_license_restrictions"),
        }
        narrative_parts.append(
            f"News & Sentiment ({n_meta.get('classified_items_count')} items over {n_meta.get('window_days')}d): "
            f"overall={overall.get('dominant_label')} (score={overall.get('mean_sentiment_score')}, "
            f"mean confidence={overall.get('mean_confidence')}); news count={news_blk.get('count')}, "
            f"official announcements count={off_blk.get('count')}."
        )
        if n_meta.get("has_commercial_license_restrictions"):
            limitations.append(
                "news_sentiment licensing: retrieved external feeds include personal/research or "
                "exchange-restricted sources requiring commercial vendor licenses for SaaS redistribution."
            )

    # 4. Risk Analysis & Devil's Advocate highlight (measured only)
    risk_summary: Dict[str, Any] = {"available": False}
    if "risk_analysis" in agent_statuses and agent_statuses["risk_analysis"]["status"] == "SUCCESS" and isinstance(risk_res, dict):
        r_hist = risk_res.get("historical_risk_metrics") or {}
        r_v21 = risk_res.get("ml_volatility_21d") or {}
        r_t5 = risk_res.get("tail_risk_5d_5pct") or {}
        risk_summary = {
            "available": True,
            "overall_risk_level": risk_res.get("overall_risk_level"),
            "vol_21d_ann_pct": r_v21.get("forecast_vol_ann_pct"),
            "vol_21d_estimation_type": r_v21.get("estimation_type"),
            "tail_5d_5pct_var_pct": r_t5.get("var_5pct_pct"),
            "tail_5d_5pct_cvar_pct": r_t5.get("cvar_5pct_pct"),
            "tail_5d_estimation_type": r_t5.get("estimation_type"),
            "drawdown_52w_pct": r_hist.get("drawdown_52w_pct"),
            "downside_beta_60d": r_hist.get("downside_beta_60d"),
            "risk_factor_count": len(risk_res.get("risk_factors") or []),
        }
        for lim in risk_res.get("limitations") or []:
            limitations.append(f"risk_analysis: {lim}")
        r_parts = [f"Risk Analysis (level={risk_res.get('overall_risk_level')})"]
        if r_v21.get("forecast_vol_ann_pct") is not None:
            r_parts.append(f"21d vol={r_v21.get('forecast_vol_ann_pct')}% ({r_v21.get('estimation_type')})")
        if r_t5.get("cvar_5pct_pct") is not None:
            r_parts.append(f"5d 5% VaR={r_t5.get('var_5pct_pct')}%, CVaR={r_t5.get('cvar_5pct_pct')}%")
        if r_hist.get("drawdown_52w_pct") is not None:
            r_parts.append(f"52w drawdown={r_hist.get('drawdown_52w_pct')}%")
        narrative_parts.append(", ".join(r_parts) + ".")

    da_summary: Dict[str, Any] = {"available": False}
    if isinstance(da_res, dict) and da_res.get("overall_challenge_level") not in (
        None,
        "UNAVAILABLE",
        "INSUFFICIENT_DATA",
    ):
        da_summary = {
            "available": True,
            "overall_challenge_level": da_res.get("overall_challenge_level"),
            "challenge_count": da_res.get("challenge_count", 0),
            "high_severity_count": da_res.get("high_severity_count", 0),
            "data_completeness_status": da_res.get("data_completeness_status"),
            "triggered_rules": [c.get("rule_id") for c in (da_res.get("challenges") or [])],
        }
        narrative_parts.append(
            f"Devil's Advocate={da_res.get('overall_challenge_level')} ({da_res.get('challenge_count', 0)} challenge(s))."
        )

    risk_succeeded = agent_statuses.get("risk_analysis", {}).get("status") == "SUCCESS"
    if len(succeeded_core) == 3:
        overall_status = "COMPLETED"
    elif len(succeeded_core) > 0 or risk_succeeded:
        overall_status = "PARTIAL_SUCCESS"
    else:
        overall_status = "FAILED"

    if not narrative_parts:
        executive_overview = (
            f"No specialist agent produced usable data for {company_name} ({normalized_symbol} on {resolved_market}). "
            "Review agent_statuses and limitations for exact provider/data causes."
        )
    else:
        executive_overview = (
            f"Unified research synthesis for {company_name} ({normalized_symbol}, {resolved_market}) "
            f"[{len(succeeded_core)}/3 core agents succeeded]: " + " ".join(narrative_parts)
        )

    return {
        "orchestration_status": overall_status,
        "core_agents_succeeded": len(succeeded_core),
        "core_agents_total": len(core_agents),
        "executive_overview": executive_overview,
        "fundamental": fundamental_summary,
        "technical": technical_summary,
        "forecast": forecast_summary,
        "news_sentiment": news_summary,
        "risk_analysis": risk_summary,
        "devils_advocate": da_summary,
        "limitations": limitations,
        "errors": errors,
    }


def _collect_sources_and_timestamps(
    orchestrated_at_utc: str,
    agent_statuses: Dict[str, Dict[str, Any]],
    news_res: Optional[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    agent_timestamps: Dict[str, Any] = {}
    parsed_dts: List[datetime] = []

    for agent_key, st in agent_statuses.items():
        ts = st.get("retrieved_at")
        agent_timestamps[agent_key] = ts
        dt = _parse_iso_dt(ts)
        if dt is not None:
            parsed_dts.append(dt)
        if st.get("data_source"):
            sources.append({
                "agent": agent_key,
                "source": st["data_source"],
                "retrieved_at": ts,
                "freshness_status": st.get("freshness_status"),
            })

    if isinstance(news_res, dict):
        for prov in news_res.get("provider_statuses") or []:
            if prov.get("status") == "AVAILABLE":
                sources.append({
                    "agent": "news_sentiment",
                    "provider_id": prov.get("provider_id"),
                    "source": prov.get("provider_name"),
                    "permission_tier": prov.get("permission_tier"),
                    "item_count": prov.get("item_count"),
                })

    earliest_dt = min(parsed_dts).strftime("%Y-%m-%dT%H:%M:%SZ") if parsed_dts else None
    timestamps = {
        "orchestrated_at_utc": orchestrated_at_utc,
        "earliest_agent_data_at_utc": earliest_dt,
        "agent_timestamps": agent_timestamps,
    }
    return sources, timestamps


def _persist_to_research_history(
    *,
    db: Session,
    user_id: UUID,
    company_name: str,
    normalized_symbol: str,
    resolved_market: str,
    analysis_period: str,
    orchestration_result: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str], str]:
    """
    Persist execution inside existing `research_tasks` and `research_reports` tables
    using `research_service` helpers without introducing any schema migration.
    """
    summary_block = orchestration_result["combined_summary"]
    overall_status = summary_block["orchestration_status"]

    task = ResearchTask(
        user_id=user_id,
        company_name=company_name[:255],
        ticker=normalized_symbol[:20],
        market=resolved_market[:100],
        analysis_period=analysis_period[:100],
        status="PENDING",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    mark_research_processing(db, task.task_id)

    earliest_iso = (orchestration_result.get("timestamps") or {}).get("earliest_agent_data_at_utc")
    earliest_dt = _parse_iso_dt(earliest_iso)
    if earliest_dt is not None:
        update_task_data_retrieval(db, task.task_id, earliest_dt)

    if overall_status == "FAILED":
        fail_research_task(db, task.task_id)
        return str(task.task_id), None, "FAILED_RECORDED"

    generated_report = generate_markdown_research_report(
        company_name=company_name,
        normalized_symbol=normalized_symbol,
        resolved_market=resolved_market,
        analysis_period=analysis_period,
        orchestration_result=orchestration_result,
    )

    report = complete_research_task(
        db=db,
        task_id=task.task_id,
        report_content=generated_report["report_content"],
        summary=generated_report["summary"],
        limitations=generated_report["limitations_text"],
    )
    return str(task.task_id), str(report.report_id), "COMPLETED_SAVED"


def _build_agent_callable(agent_key: str, state: SupervisorState) -> Callable[[], Dict[str, Any]]:
    normalized_symbol = state["normalized_symbol"]
    resolved_market = state["resolved_market"]
    if agent_key == "fundamental":
        return lambda: analyze_company_fundamentals(ticker=normalized_symbol, market=resolved_market)
    if agent_key == "technical":
        return lambda: analyze_stock_technicals(
            symbol=normalized_symbol,
            market=resolved_market,
            period=state["clean_period"],
            include_series=state["include_technical_series"],
        )
    if agent_key == "news_sentiment":
        return lambda: run_news_sentiment_agent(
            symbol=normalized_symbol,
            market=resolved_market,
            window_days=state["news_window_days"],
            max_items_per_source=state["news_max_items_per_source"],
            include_ir_discovery=True,
            include_items=state["include_news_items"],
        )
    if agent_key == "forecast":
        return lambda: generate_stock_forecast(
            symbol=normalized_symbol,
            market=resolved_market,
            horizon=state["clean_horizon"],
            period=state["forecast_period"],
        )
    return lambda: analyze_stock_risk(
        symbol=normalized_symbol,
        market=resolved_market,
        horizon=state["clean_horizon"],
        period=state["risk_period"],
    )


def _node_validate_and_plan(state: SupervisorState) -> Dict[str, Any]:
    """Node 1: Understand/validate request and plan which specialist agents to run."""
    orchestrated_at_utc = state.get("orchestrated_at_utc") or _now_utc_iso()
    stage_history = list(state.get("stage_history") or []) + ["validate_and_plan"]
    ticker = state.get("ticker") or ""
    market = state.get("market")

    try:
        normalized_symbol, resolved_market = resolve_symbol_and_market(ticker, market)
    except ValueError as exc:
        payload = sanitize_for_strict_json({
            "success": False,
            "orchestrator": "Central Multi-Agent Orchestrator",
            "orchestration_status": "INVALID_SYMBOL",
            "disclaimer": ORCHESTRATOR_DISCLAIMER,
            "company": {
                "ticker": ticker.strip().upper(),
                "normalized_symbol": None,
                "market": market,
                "company_name": state.get("company_name"),
            },
            "error_code": "INVALID_SYMBOL",
            "error": str(exc),
        })
        return {
            "orchestrated_at_utc": orchestrated_at_utc,
            "request_valid": False,
            "normalized_symbol": None,
            "resolved_market": None,
            "selected_agents": [],
            "pending_agents": [],
            "stage_history": stage_history,
            "error_code": "INVALID_SYMBOL",
            "error": str(exc),
            "response_payload": payload,
        }

    analysis_period = state.get("analysis_period") or "1y"
    clean_period = analysis_period.strip() if analysis_period in ("1mo", "3mo", "6mo", "1y", "2y", "5y") else "1y"
    forecast_period = clean_period if clean_period in ("1y", "2y", "5y") else "1y"
    risk_period = clean_period if clean_period in ("1y", "2y", "5y") else "2y"
    fh = state.get("forecast_horizon") or "1w"
    clean_horizon = fh if fh in ("1w", "1m") else "1w"
    horizon_sessions = 5 if clean_horizon == "1w" else 21

    selected: List[str] = ["fundamental", "technical", "news_sentiment"]
    if state.get("include_forecast", True):
        selected.append("forecast")
    if state.get("include_risk", True):
        selected.append("risk_analysis")

    agent_statuses: Dict[str, Dict[str, Any]] = {}
    if not state.get("include_forecast", True):
        agent_statuses["forecast"] = {
            "agent": "forecast",
            "status": "SKIPPED",
            "success": False,
            "duration_ms": 0,
            "retry_count": 0,
            "data_source": None,
            "retrieved_at": None,
            "freshness_status": "skipped",
            "error_code": None,
            "error": "Forecast execution skipped by caller parameter (include_forecast=False).",
        }
    if not state.get("include_risk", True):
        agent_statuses["risk_analysis"] = {
            "agent": "risk_analysis",
            "status": "SKIPPED",
            "success": False,
            "duration_ms": 0,
            "retry_count": 0,
            "data_source": None,
            "retrieved_at": None,
            "freshness_status": "skipped",
            "error_code": None,
            "error": "Risk analysis execution skipped by caller parameter (include_risk=False).",
        }

    return {
        "orchestrated_at_utc": orchestrated_at_utc,
        "request_valid": True,
        "normalized_symbol": normalized_symbol,
        "resolved_market": resolved_market,
        "clean_period": clean_period,
        "forecast_period": forecast_period,
        "risk_period": risk_period,
        "clean_horizon": clean_horizon,
        "horizon_sessions": horizon_sessions,
        "selected_agents": selected,
        "pending_agents": list(selected),
        "retry_counts": {k: 0 for k in selected},
        "max_retries": min(int(state.get("max_retries", MAX_AGENT_RETRIES)), MAX_AGENT_RETRIES),
        "raw_outputs": {k: None for k in selected},
        "agent_statuses": agent_statuses,
        "validation_errors": [],
        "stage_history": stage_history,
    }


def _node_dispatch_agents(state: SupervisorState) -> Dict[str, Any]:
    """Node 2: Concurrently dispatch only `pending_agents` with non-blocking timeout deadline."""
    pending = list(state.get("pending_agents") or [])
    stage_history = list(state.get("stage_history") or []) + ["dispatch_agents"]
    raw_outputs = dict(state.get("raw_outputs") or {})
    agent_statuses = dict(state.get("agent_statuses") or {})
    retry_counts = dict(state.get("retry_counts") or {})
    timeout_sec = float(state.get("agent_timeout_sec") or 75.0)

    if not pending:
        return {"stage_history": stage_history, "pending_agents": []}

    def _timed_runner(fn: Callable[[], Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], int, Optional[BaseException]]:
        t0 = time.monotonic()
        try:
            res = fn()
            return res, int((time.monotonic() - t0) * 1000), None
        except Exception as exc:
            return None, int((time.monotonic() - t0) * 1000), exc

    pool = ThreadPoolExecutor(max_workers=len(pending))
    try:
        t_start = time.monotonic()
        fut_to_key = {
            pool.submit(_timed_runner, _build_agent_callable(key, state)): key
            for key in pending
        }
        done_futs, not_done_futs = wait(fut_to_key.keys(), timeout=timeout_sec)

        for fut in done_futs:
            key = fut_to_key[fut]
            res_dict, dur_ms, exc = fut.result(timeout=0)
            raw_outputs[key] = res_dict
            classified = _classify_agent_outcome(
                key, res_dict, duration_ms=dur_ms, timed_out=False, exception=exc
            )
            classified["retry_count"] = retry_counts.get(key, 0)
            agent_statuses[key] = classified

        elapsed_total_ms = int((time.monotonic() - t_start) * 1000)
        for fut in not_done_futs:
            key = fut_to_key[fut]
            fut.cancel()
            classified = _classify_agent_outcome(
                key, None, duration_ms=elapsed_total_ms, timed_out=True
            )
            classified["retry_count"] = retry_counts.get(key, 0)
            agent_statuses[key] = classified
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    return {
        "raw_outputs": raw_outputs,
        "agent_statuses": agent_statuses,
        "stage_history": stage_history,
        "pending_agents": [],
    }


def _node_validate_outputs(state: SupervisorState) -> Dict[str, Any]:
    """Node 3: Validate structured agent outputs and queue bounded retries for transient failures."""
    stage_history = list(state.get("stage_history") or []) + ["validate_outputs"]
    raw_outputs = dict(state.get("raw_outputs") or {})
    agent_statuses = dict(state.get("agent_statuses") or {})
    retry_counts = dict(state.get("retry_counts") or {})
    max_retries = min(int(state.get("max_retries", MAX_AGENT_RETRIES)), MAX_AGENT_RETRIES)
    validation_errors = list(state.get("validation_errors") or [])
    next_pending: List[str] = []

    for key in state.get("selected_agents") or []:
        st = dict(agent_statuses.get(key) or {})
        if st.get("status") == "SUCCESS":
            valid, err_msg = _validate_agent_output_schema(key, raw_outputs.get(key))
            if not valid:
                st["status"] = "FAILED"
                st["success"] = False
                st["error_code"] = "SCHEMA_VALIDATION_ERROR"
                st["error"] = f"Schema validation failed: {err_msg}"
                raw_outputs[key] = None
                agent_statuses[key] = st
                validation_errors.append({"agent": key, "error": str(err_msg)})
        elif _is_retryable_failure(st) and retry_counts.get(key, 0) < max_retries:
            next_pending.append(key)

    return {
        "raw_outputs": raw_outputs,
        "agent_statuses": agent_statuses,
        "validation_errors": validation_errors,
        "pending_agents": next_pending,
        "stage_history": stage_history,
    }


def _node_prepare_retry(state: SupervisorState) -> Dict[str, Any]:
    """Node 4: Increment retry counters strictly within MAX_AGENT_RETRIES before re-dispatch."""
    stage_history = list(state.get("stage_history") or []) + ["prepare_retry"]
    retry_counts = dict(state.get("retry_counts") or {})
    pending = list(state.get("pending_agents") or [])
    max_retries = min(int(state.get("max_retries", MAX_AGENT_RETRIES)), MAX_AGENT_RETRIES)
    allowed_pending: List[str] = []

    for key in pending:
        current = retry_counts.get(key, 0)
        if current < max_retries:
            retry_counts[key] = current + 1
            allowed_pending.append(key)

    return {
        "retry_counts": retry_counts,
        "pending_agents": allowed_pending,
        "stage_history": stage_history,
    }


def _node_evaluate_conflicts(state: SupervisorState) -> Dict[str, Any]:
    """Node 5: Run Devil's Advocate cross-agent contradiction checks strictly on validated outputs."""
    stage_history = list(state.get("stage_history") or []) + ["evaluate_conflicts"]
    raw_outputs = dict(state.get("raw_outputs") or {})
    agent_statuses = state.get("agent_statuses") or {}
    normalized_symbol = state["normalized_symbol"]
    horizon_sessions = state["horizon_sessions"]

    fundamental_res = raw_outputs.get("fundamental")
    technical_res = raw_outputs.get("technical")
    news_res = raw_outputs.get("news_sentiment")
    forecast_res = raw_outputs.get("forecast")
    risk_res = raw_outputs.get("risk_analysis")

    upstream_bundle = {
        "fundamental": fundamental_res if agent_statuses.get("fundamental", {}).get("status") == "SUCCESS" else None,
        "technical": technical_res if agent_statuses.get("technical", {}).get("status") == "SUCCESS" else None,
        "forecast": forecast_res if agent_statuses.get("forecast", {}).get("status") == "SUCCESS" else None,
        "news_sentiment": news_res if agent_statuses.get("news_sentiment", {}).get("status") == "SUCCESS" else None,
    }
    has_any_success = any(
        agent_statuses.get(k, {}).get("status") == "SUCCESS"
        for k in ("fundamental", "technical", "forecast", "news_sentiment", "risk_analysis")
    )

    da_res: Optional[Dict[str, Any]] = None
    if has_any_success:
        try:
            da_res = evaluate_devils_advocate_from_outputs(
                symbol=normalized_symbol,
                horizon_sessions=horizon_sessions,
                risk_result=risk_res if agent_statuses.get("risk_analysis", {}).get("status") == "SUCCESS" else None,
                upstream_outputs=upstream_bundle,
            )
            if agent_statuses.get("risk_analysis", {}).get("status") == "SUCCESS" and isinstance(risk_res, dict):
                risk_res = dict(risk_res)
                risk_res["devils_advocate"] = da_res
                risk_factors, overall_risk_level = _derive_risk_factors_and_level(
                    hist=risk_res.get("historical_risk_metrics") or {},
                    ml_vol_21=risk_res.get("ml_volatility_21d") or {},
                    tail_5=risk_res.get("tail_risk_5d_5pct") or {},
                    det_vol_5=(risk_res.get("deterministic_fallbacks") or {}).get("volatility_5d") or {},
                    da_res=da_res,
                )
                risk_res["risk_factors"] = risk_factors
                risk_res["overall_risk_level"] = overall_risk_level
                raw_outputs["risk_analysis"] = risk_res
        except Exception as exc:
            logger.warning(f"Devil's Advocate cross-agent evaluation failed for {normalized_symbol}: {exc}")
    else:
        da_res = {
            "symbol": normalized_symbol,
            "data_completeness_status": "NO_UPSTREAM_AGENTS",
            "incomplete_data_notices": [
                "All specialist agents failed or returned unavailable data; Devil's Advocate contradiction analysis cannot run."
            ],
            "challenge_count": 0,
            "high_severity_count": 0,
            "medium_severity_count": 0,
            "overall_challenge_level": "INSUFFICIENT_DATA",
            "challenges": [],
        }

    return {
        "raw_outputs": raw_outputs,
        "da_res": da_res,
        "stage_history": stage_history,
    }


def _node_synthesize_report(state: SupervisorState) -> Dict[str, Any]:
    """Node 6: Synthesize strictly factual unified report only after execution, validation & conflict checks."""
    stage_history = list(state.get("stage_history") or []) + ["synthesize_report"]
    raw_outputs = state.get("raw_outputs") or {}
    agent_statuses = state.get("agent_statuses") or {}
    normalized_symbol = state["normalized_symbol"]
    resolved_market = state["resolved_market"]
    orchestrated_at_utc = state["orchestrated_at_utc"]

    fundamental_res = raw_outputs.get("fundamental")
    technical_res = raw_outputs.get("technical")
    news_res = raw_outputs.get("news_sentiment")
    forecast_res = raw_outputs.get("forecast")
    risk_res = raw_outputs.get("risk_analysis")
    da_res = state.get("da_res")

    resolved_company = _resolve_best_company_name(
        state.get("company_name"), normalized_symbol, fundamental_res, technical_res, news_res, risk_res
    )
    combined_summary = _build_combined_summary(
        normalized_symbol=normalized_symbol,
        resolved_market=resolved_market,
        company_name=resolved_company,
        agent_statuses=agent_statuses,
        fundamental_res=fundamental_res,
        technical_res=technical_res,
        forecast_res=forecast_res,
        news_res=news_res,
        risk_res=risk_res,
        da_res=da_res,
    )
    combined_summary["workflow_engine"] = "langgraph"
    combined_summary["stage_history"] = stage_history
    combined_summary["validation_errors"] = list(state.get("validation_errors") or [])

    data_sources, timestamps = _collect_sources_and_timestamps(
        orchestrated_at_utc, agent_statuses, news_res
    )

    payload: Dict[str, Any] = {
        "success": combined_summary["orchestration_status"] != "FAILED",
        "orchestrator": "Central Multi-Agent Orchestrator",
        "orchestration_status": combined_summary["orchestration_status"],
        "disclaimer": ORCHESTRATOR_DISCLAIMER,
        "company": {
            "ticker": (state.get("ticker") or "").strip().upper(),
            "normalized_symbol": normalized_symbol,
            "market": resolved_market,
            "company_name": resolved_company,
            "sector": (fundamental_res or {}).get("sector"),
            "industry": (fundamental_res or {}).get("industry"),
            "currency": (fundamental_res or {}).get("currency"),
            "website": ((news_res or {}).get("metadata") or {}).get("website"),
        },
        "agent_statuses": agent_statuses,
        "combined_summary": combined_summary,
        "fundamental_analysis": fundamental_res,
        "technical_analysis": technical_res,
        "technical_forecast": forecast_res,
        "news_and_sentiment": news_res,
        "risk_analysis": risk_res,
        "devils_advocate": da_res,
        "data_sources": data_sources,
        "timestamps": timestamps,
        "limitations": combined_summary["limitations"],
        "errors": combined_summary["errors"],
        "persistence": {
            "persisted": False,
            "research_task_id": None,
            "research_report_id": None,
            "persistence_status": "NOT_REQUESTED",
        },
        "error_code": None if combined_summary["orchestration_status"] != "FAILED" else "ALL_AGENTS_FAILED",
        "error": None if combined_summary["orchestration_status"] != "FAILED" else "All specialist agents failed or returned unavailable data.",
    }

    return {
        "company_name": resolved_company,
        "combined_summary": combined_summary,
        "data_sources": data_sources,
        "timestamps": timestamps,
        "stage_history": stage_history,
        "response_payload": sanitize_for_strict_json(payload),
    }


def _node_persist_results(state: SupervisorState) -> Dict[str, Any]:
    """Node 7: Persist task, status summary, and consolidated report into existing PostgreSQL tables."""
    stage_history = list(state.get("stage_history") or []) + ["persist_results"]
    payload = dict(state.get("response_payload") or {})
    db = state.get("db")
    user_id = state.get("user_id")

    if db is not None and user_id is not None:
        try:
            task_id, report_id, persist_state = _persist_to_research_history(
                db=db,
                user_id=user_id,
                company_name=state["company_name"],
                normalized_symbol=state["normalized_symbol"],
                resolved_market=state["resolved_market"],
                analysis_period=state["clean_period"],
                orchestration_result=payload,
            )
            payload["persistence"] = {
                "persisted": report_id is not None,
                "research_task_id": task_id,
                "research_report_id": report_id,
                "persistence_status": persist_state,
            }
        except Exception as exc:
            logger.error(f"Failed persisting orchestrated research for {state['normalized_symbol']}: {exc}", exc_info=True)
            payload["persistence"] = {
                "persisted": False,
                "research_task_id": None,
                "research_report_id": None,
                "persistence_status": f"PERSISTENCE_ERROR: {exc}",
            }
            payload["limitations"].append(f"persistence: Failed saving task/report history ({exc}).")

    if isinstance(payload.get("combined_summary"), dict):
        payload["combined_summary"]["stage_history"] = stage_history

    return {
        "persistence": payload["persistence"],
        "stage_history": stage_history,
        "response_payload": sanitize_for_strict_json(payload),
    }


def _route_after_validate_request(state: SupervisorState) -> str:
    return "dispatch_agents" if state.get("request_valid") else END


def _route_after_validate_outputs(state: SupervisorState) -> str:
    return "prepare_retry" if state.get("pending_agents") else "evaluate_conflicts"


def _route_after_synthesize(state: SupervisorState) -> str:
    if state.get("persist") and state.get("db") is not None and state.get("user_id") is not None:
        return "persist_results"
    return END


def build_research_supervisor_graph():
    """Compile and return the explicit LangGraph Supervisor StateGraph."""
    builder = StateGraph(SupervisorState)
    builder.add_node("validate_and_plan", _node_validate_and_plan)
    builder.add_node("dispatch_agents", _node_dispatch_agents)
    builder.add_node("validate_outputs", _node_validate_outputs)
    builder.add_node("prepare_retry", _node_prepare_retry)
    builder.add_node("evaluate_conflicts", _node_evaluate_conflicts)
    builder.add_node("synthesize_report", _node_synthesize_report)
    builder.add_node("persist_results", _node_persist_results)

    builder.add_edge(START, "validate_and_plan")
    builder.add_conditional_edges(
        "validate_and_plan",
        _route_after_validate_request,
        {"dispatch_agents": "dispatch_agents", END: END},
    )
    builder.add_edge("dispatch_agents", "validate_outputs")
    builder.add_conditional_edges(
        "validate_outputs",
        _route_after_validate_outputs,
        {"prepare_retry": "prepare_retry", "evaluate_conflicts": "evaluate_conflicts"},
    )
    builder.add_edge("prepare_retry", "dispatch_agents")
    builder.add_edge("evaluate_conflicts", "synthesize_report")
    builder.add_conditional_edges(
        "synthesize_report",
        _route_after_synthesize,
        {"persist_results": "persist_results", END: END},
    )
    builder.add_edge("persist_results", END)
    return builder.compile()


SUPERVISOR_GRAPH = build_research_supervisor_graph()


def run_central_research_orchestrator(
    *,
    ticker: str,
    market: Optional[str] = None,
    company_name: Optional[str] = None,
    analysis_period: str = "1y",
    news_window_days: int = 30,
    news_max_items_per_source: int = 10,
    include_technical_series: bool = False,
    include_forecast: bool = True,
    forecast_horizon: str = "1w",
    include_news_items: bool = True,
    include_risk: bool = True,
    agent_timeout_sec: float = 75.0,
    max_retries: int = MAX_AGENT_RETRIES,
    persist: bool = False,
    db: Optional[Session] = None,
    user_id: Optional[UUID] = None,
) -> Dict[str, Any]:
    """
    Execute the central LangGraph Multi-Agent Supervisor across:
      1. Fundamental Agent (`analyze_company_fundamentals`)
      2. Technical Agent (`analyze_stock_technicals` + optional `generate_stock_forecast`)
      3. News & Sentiment Agent (`run_news_sentiment_agent`)
      4. Risk Analysis Agent (`analyze_stock_risk` + cross-agent Devil's Advocate Engine)
    """
    initial_state: SupervisorState = {
        "ticker": ticker,
        "market": market,
        "company_name": company_name,
        "analysis_period": analysis_period,
        "forecast_horizon": forecast_horizon,
        "news_window_days": news_window_days,
        "news_max_items_per_source": news_max_items_per_source,
        "include_technical_series": include_technical_series,
        "include_forecast": include_forecast,
        "include_news_items": include_news_items,
        "include_risk": include_risk,
        "agent_timeout_sec": agent_timeout_sec,
        "max_retries": min(int(max_retries), MAX_AGENT_RETRIES),
        "persist": persist,
        "db": db,
        "user_id": user_id,
        "orchestrated_at_utc": _now_utc_iso(),
        "stage_history": [],
    }
    final_state = SUPERVISOR_GRAPH.invoke(initial_state)
    return final_state["response_payload"]
