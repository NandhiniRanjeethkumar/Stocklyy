"""
Module 7: Supervisor Agent and Multi-Agent Orchestration (LangGraph)

Manages the full multi-agent equity research lifecycle using a LangGraph StateGraph:
1. Understand the user's research request (free-text prompt and/or structured fields)
2. Plan the required research steps across specialized agents
3. Assign tasks to specialized agents via conditional supervisor routing
4. Track task progress, attempt counts, latencies, and agent outputs
5. Validate structured results against per-agent contracts
6. Handle failed data retrieval and incomplete outputs without fabricating data
7. Retry failed steps within configured retry limits (`max_retries`)
8. Identify conflicting findings across agents
9. Trigger final report generation once required analyses settle
"""

from datetime import datetime, timezone
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, TypedDict
import uuid

from langgraph.graph import END, START, StateGraph

from app.services.fundamental_agent import run_fundamental_agent_analysis
from app.services.market_data import DEFAULT_TICKERS, get_historical_dataset
from app.services.news_sentiment_agent import run_news_sentiment_analysis
from app.services.risk_agent import detect_cross_agent_conflicts, run_risk_agent_analysis
from app.services.technical_agent import PERIOD_TO_DAYS, run_technical_agent_analysis

AGENT_ORDER: List[str] = [
    "market_data",
    "fundamental",
    "technical",
    "news_sentiment",
    "risk_reliability",
]

AGENT_METADATA: Dict[str, Dict[str, str]] = {
    "market_data": {
        "name": "Agent 2: Market Data Collector",
        "objective": "Retrieve verified OHLCV price history and exchange metadata.",
    },
    "fundamental": {
        "name": "Agent 3: Fundamental Analysis Agent",
        "objective": "Evaluate revenue/earnings growth, margins, ROE, debt, valuation, and missing filings.",
    },
    "technical": {
        "name": "Agent 4: Technical Analysis Agent",
        "objective": "Compute SMA, EMA, RSI, MACD, volatility, trend signals, and sequence forecast.",
    },
    "news_sentiment": {
        "name": "Agent 5: News & Sentiment Analysis Agent",
        "objective": "Retrieve financial news & corporate announcements and classify sentiment without fabricating.",
    },
    "risk_reliability": {
        "name": "Agent 6: Risk & Reliability Agent",
        "objective": "Audit max drawdown, financial/sector risks, cross-agent conflicts, and alternate scenarios.",
    },
}

PERIOD_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\b(2\s*years?|2y|two\s*years?)\b", re.I), "2 Years"),
    (re.compile(r"\b(1\s*year|1y|one\s*year|12\s*months?|annual)\b", re.I), "1 Year"),
    (re.compile(r"\b(6\s*months?|6m|six\s*months?|half\s*year)\b", re.I), "6 Months"),
    (re.compile(r"\b(3\s*months?|3m|three\s*months?|quarter)\b", re.I), "3 Months"),
]

AGENT_KEYWORDS: Dict[str, List[str]] = {
    "market_data": ["market data", "ohlcv", "price history", "historical prices"],
    "fundamental": ["fundamental", "financials", "balance sheet", "valuation", "pe", "roe", "revenue", "earnings", "profit"],
    "technical": ["technical", "sma", "ema", "rsi", "macd", "chart", "indicator", "trend", "forecast"],
    "news_sentiment": ["news", "sentiment", "headline", "announcement", "acquisition", "media"],
    "risk_reliability": ["risk", "drawdown", "volatility", "reliability", "conflict", "scenario", "limitation"],
}


class SupervisorState(TypedDict, total=False):
    run_trace_id: str
    request_prompt: str
    ticker: Optional[str]
    market: Optional[str]
    company_name: Optional[str]
    period: str
    max_retries: int
    requested_agents: Optional[List[str]]
    parsed_intent: Dict[str, Any]
    research_plan: List[Dict[str, Any]]
    step_queue: List[str]
    current_step: Optional[str]
    retry_target: Optional[str]
    next_route: str
    step_statuses: Dict[str, str]
    retry_counts: Dict[str, int]
    last_error: Optional[str]
    last_duration_ms: float
    last_result: Optional[Dict[str, Any]]
    agent_outputs: Dict[str, Any]
    validation_report: Dict[str, Any]
    unavailable_agents: Dict[str, str]
    execution_trace: List[Dict[str, Any]]
    conflicting_findings: Dict[str, Any]
    final_report: Dict[str, Any]
    overall_status: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_company_from_inputs(
    prompt: str,
    ticker: Optional[str],
    market: Optional[str],
    company_name: Optional[str],
) -> Tuple[str, str, str]:
    """
    Resolves and strictly validates (ticker, market, company_name) against DEFAULT_TICKERS.
    Supports both explicit ticker/market selection and natural-language request extraction.
    """
    prompt_text = (prompt or "").strip()
    resolved_market = market.strip().upper() if market else None

    # Infer market if mentioned explicitly in prompt and not provided
    if not resolved_market and prompt_text:
        for ex in ("NASDAQ", "NYSE", "NSE", "BSE"):
            if re.search(rf"\b{ex}\b", prompt_text, re.I):
                resolved_market = ex
                break

    # 1. Explicit ticker provided -> strict match on selected (or inferred) market
    if ticker and ticker.strip():
        clean_t = ticker.strip().upper()
        candidates = [
            s for s in DEFAULT_TICKERS
            if s["ticker"].upper() == clean_t and (not resolved_market or s["market"].upper() == resolved_market)
        ]
        if not candidates:
            ex_msg = f" on {resolved_market}" if resolved_market else ""
            raise ValueError(f"Company symbol '{clean_t}' is not listed{ex_msg} in the verified exchange master list.")
        chosen = candidates[0]
        return chosen["ticker"], chosen["market"], company_name or chosen["name"]

    # 2. Extract ticker or company name from natural-language prompt
    if prompt_text:
        pool = [s for s in DEFAULT_TICKERS if not resolved_market or s["market"].upper() == resolved_market]
        # Exact ticker word match first
        for s in pool:
            if re.search(rf"\b{re.escape(s['ticker'])}\b", prompt_text, re.I):
                return s["ticker"], s["market"], s["name"]
        # Company name prefix / full-word match (prefer longest company name match)
        prompt_lower = prompt_text.lower()
        name_matches = []
        for s in pool:
            short_base = re.sub(r"\b(limited|ltd|inc\.?|corp\.?|corporation|plc)\b", "", s["name"], flags=re.I).strip()
            if len(short_base) >= 3 and re.search(rf"\b{re.escape(short_base)}\b", prompt_lower, re.I):
                name_matches.append((len(short_base), s))
        if name_matches:
            name_matches.sort(key=lambda x: x[0], reverse=True)
            chosen = name_matches[0][1]
            return chosen["ticker"], chosen["market"], chosen["name"]

    raise ValueError(
        "Could not identify a valid listed company from the research request. "
        "Please select a listed stock or include a valid ticker/company name and exchange."
    )


def _extract_focus_agents(prompt: str, requested_agents: Optional[List[str]]) -> Tuple[List[str], str]:
    """Determines which specialized agents are requested; defaults to full multi-agent pipeline."""
    if requested_agents:
        normalized = [a for a in AGENT_ORDER if a in requested_agents]
        if normalized:
            intent_type = (
                "Comprehensive Multi-Agent Equity Research"
                if set(normalized) == set(AGENT_ORDER)
                else "Custom Multi-Agent Research Pipeline"
            )
            return normalized, intent_type

    text = (prompt or "").lower()
    if not text or any(k in text for k in ("full", "complete", "comprehensive", "everything", "all agents", "overall")):
        return list(AGENT_ORDER), "Comprehensive Multi-Agent Equity Research"

    detected = [agent for agent, kws in AGENT_KEYWORDS.items() if any(re.search(rf"\b{re.escape(kw)}(?:s|es)?\b", text) for kw in kws)]
    if not detected or len(detected) >= 3:
        return list(AGENT_ORDER), "Comprehensive Multi-Agent Equity Research"

    # Ensure prerequisite telemetry is present if risk is requested without market_data
    ordered = [a for a in AGENT_ORDER if a in detected or a == "market_data"]
    return ordered, "Targeted Multi-Agent Research"


def validate_agent_output(
    agent_key: str,
    result: Optional[Dict[str, Any]],
    error_msg: Optional[str],
) -> Dict[str, Any]:
    """
    Validates structured output completeness per specialized agent.
    Strictly distinguishes failed/empty retrieval from valid output; never fabricates values.
    """
    if error_msg:
        return {
            "passed": False,
            "retryable": True,
            "reason": error_msg,
            "checks": ["Execution raised an exception"],
        }

    if not isinstance(result, dict) or not result:
        return {
            "passed": False,
            "retryable": True,
            "reason": "Agent returned an empty or non-dictionary payload.",
            "checks": ["Non-empty structured dictionary required"],
        }

    checks: List[str] = []
    if agent_key == "market_data":
        if result.get("error"):
            return {"passed": False, "retryable": True, "reason": str(result["error"]), "checks": ["Market data error field present"]}
        days = result.get("total_trading_days") or len(result.get("recent_ohlcv") or [])
        if days <= 0:
            return {"passed": False, "retryable": True, "reason": "Market dataset returned 0 trading sessions.", "checks": ["trading_days > 0"]}
        checks.append(f"Verified {days} trading sessions")

    elif agent_key == "fundamental":
        hs = result.get("health_score")
        rev = result.get("revenue_earnings_analysis")
        if not isinstance(hs, dict) or hs.get("score") is None:
            return {"passed": False, "retryable": True, "reason": "Fundamental output missing health_score.", "checks": ["health_score.score"]}
        if not isinstance(rev, dict):
            return {"passed": False, "retryable": True, "reason": "Fundamental output missing revenue_earnings_analysis.", "checks": ["revenue_earnings_analysis"]}
        checks.append(f"Health score {hs.get('score')}/100 validated")

    elif agent_key == "technical":
        sig = result.get("overall_signal")
        series = result.get("chart_series") or []
        if sig not in ("Upward Trend", "Downward Trend", "Mixed Signals"):
            return {"passed": False, "retryable": True, "reason": f"Invalid technical signal '{sig}'.", "checks": ["Valid overall_signal"]}
        if len(series) < 5:
            return {"passed": False, "retryable": True, "reason": "Technical indicator chart_series insufficient (<5 points).", "checks": ["chart_series >= 5"]}
        checks.append(f"Signal '{sig}' with {len(series)} indicator bars validated")

    elif agent_key == "news_sentiment":
        art_count = result.get("article_count")
        sent = result.get("overall_sentiment")
        if sent not in ("Positive", "Negative", "Neutral"):
            return {"passed": False, "retryable": True, "reason": f"Invalid sentiment label '{sent}'.", "checks": ["Valid overall_sentiment"]}
        if not art_count or int(art_count) <= 0:
            return {
                "passed": False,
                "retryable": True,
                "reason": "News Agent retrieved 0 relevant financial articles from permitted sources.",
                "checks": ["article_count > 0"],
            }
        checks.append(f"{art_count} verified article(s) classified as {sent}")

    elif agent_key == "risk_reliability":
        if result.get("risk_score") is None or result.get("reliability_score") is None:
            return {"passed": False, "retryable": True, "reason": "Risk output missing composite risk/reliability scores.", "checks": ["risk_score & reliability_score"]}
        if not isinstance(result.get("alternative_scenarios"), list) or len(result["alternative_scenarios"]) == 0:
            return {"passed": False, "retryable": True, "reason": "Risk output missing alternative_scenarios.", "checks": ["alternative_scenarios"]}
        checks.append(f"Risk {result['risk_score']}/100 & Reliability Grade {result.get('reliability_grade')} validated")

    return {
        "passed": True,
        "retryable": False,
        "reason": "All structural and data-completeness checks passed.",
        "checks": checks,
    }


def _execute_market_data_runner(state: SupervisorState) -> Dict[str, Any]:
    return get_historical_dataset(state["ticker"], state["market"], state["period"])


def _execute_fundamental_runner(state: SupervisorState) -> Dict[str, Any]:
    return run_fundamental_agent_analysis(state["ticker"], state["market"], company_name=state.get("company_name"))


def _execute_technical_runner(state: SupervisorState) -> Dict[str, Any]:
    return run_technical_agent_analysis(
        state["ticker"],
        state["market"],
        company_name=state.get("company_name"),
        period=state["period"],
        include_forecast=True,
        forecast_days=14,
    )


def _execute_news_runner(state: SupervisorState) -> Dict[str, Any]:
    return run_news_sentiment_analysis(
        state["ticker"],
        state["market"],
        company_name=state.get("company_name"),
        max_articles=20,
    )


def _execute_risk_runner(state: SupervisorState) -> Dict[str, Any]:
    outputs = state.get("agent_outputs") or {}
    unavail = state.get("unavailable_agents") or {}
    skip_map = {k: unavail[k] for k in ("fundamental", "technical", "news_sentiment") if k in unavail}
    return run_risk_agent_analysis(
        ticker=state["ticker"],
        market=state["market"],
        company_name=state.get("company_name"),
        period=state["period"],
        precomputed_fundamental=outputs.get("fundamental"),
        precomputed_technical=outputs.get("technical"),
        precomputed_news=outputs.get("news_sentiment"),
        skip_agents=skip_map,
    )


AGENT_RUNNERS: Dict[str, Callable[[SupervisorState], Dict[str, Any]]] = {
    "market_data": _execute_market_data_runner,
    "fundamental": _execute_fundamental_runner,
    "technical": _execute_technical_runner,
    "news_sentiment": _execute_news_runner,
    "risk_reliability": _execute_risk_runner,
}


# ---------------------------------------------------------------------------
# LangGraph Nodes
# ---------------------------------------------------------------------------

def understand_request_node(state: SupervisorState) -> Dict[str, Any]:
    """Node 1: Understands user request, resolves exchange/ticker/period, and identifies research intent."""
    prompt = state.get("request_prompt") or ""
    ticker, market, resolved_name = _resolve_company_from_inputs(
        prompt=prompt,
        ticker=state.get("ticker"),
        market=state.get("market"),
        company_name=state.get("company_name"),
    )

    period = state.get("period") or "1 Year"
    if prompt:
        for pat, mapped_p in PERIOD_PATTERNS:
            if pat.search(prompt):
                period = mapped_p
                break
    if period not in PERIOD_TO_DAYS:
        period = "1 Year"

    selected_agents, intent_label = _extract_focus_agents(prompt, state.get("requested_agents"))

    parsed_intent = {
        "intent_type": intent_label,
        "resolved_ticker": ticker,
        "resolved_market": market,
        "resolved_company_name": resolved_name,
        "horizon": period,
        "focus_agents": selected_agents,
        "original_prompt": prompt or f"Full multi-agent research orchestration for {resolved_name} ({ticker} • {market}) over {period}.",
    }

    trace = list(state.get("execution_trace") or [])
    trace.append({
        "timestamp": _now_iso(),
        "phase": "Understanding Request",
        "agent": "supervisor",
        "status": "Completed",
        "message": f"Parsed intent '{intent_label}' for {resolved_name} ({ticker}, {market}) over {period}.",
    })

    return {
        "ticker": ticker,
        "market": market,
        "company_name": resolved_name,
        "period": period,
        "parsed_intent": parsed_intent,
        "execution_trace": trace,
    }


def plan_steps_node(state: SupervisorState) -> Dict[str, Any]:
    """Node 2: Builds the ordered execution plan, retry limits, and initial progress trackers."""
    focus_agents = state["parsed_intent"]["focus_agents"]
    max_retries = int(state.get("max_retries", 2))

    plan: List[Dict[str, Any]] = []
    step_statuses: Dict[str, str] = {}
    retry_counts: Dict[str, int] = {}

    for idx, agent_key in enumerate(focus_agents, start=1):
        meta = AGENT_METADATA[agent_key]
        depends = []
        if agent_key == "risk_reliability":
            depends = [a for a in ("fundamental", "technical", "news_sentiment") if a in focus_agents]
        plan.append({
            "step_number": idx,
            "agent_key": agent_key,
            "agent_name": meta["name"],
            "objective": meta["objective"],
            "depends_on": depends,
            "max_retries": max_retries,
        })
        step_statuses[agent_key] = "Pending"
        retry_counts[agent_key] = 0

    plan.append({
        "step_number": len(focus_agents) + 1,
        "agent_key": "final_synthesis",
        "agent_name": "Supervisor Synthesis & Conflict Audit",
        "objective": "Identify cross-agent conflicts, audit unavailable gaps, and compile the master dossier.",
        "depends_on": list(focus_agents),
        "max_retries": 0,
    })

    trace = list(state.get("execution_trace") or [])
    trace.append({
        "timestamp": _now_iso(),
        "phase": "Planning Research Steps",
        "agent": "supervisor",
        "status": "Completed",
        "message": f"Planned {len(focus_agents)} specialized agent steps (max_retries={max_retries}) + final synthesis.",
    })

    return {
        "research_plan": plan,
        "step_queue": list(focus_agents),
        "step_statuses": step_statuses,
        "retry_counts": retry_counts,
        "agent_outputs": {},
        "validation_report": {},
        "unavailable_agents": {},
        "retry_target": None,
        "current_step": None,
        "execution_trace": trace,
    }


def supervisor_router_node(state: SupervisorState) -> Dict[str, Any]:
    """Node 3: Supervisor orchestrator assigning the next agent step or retry target."""
    statuses = dict(state.get("step_statuses") or {})
    trace = list(state.get("execution_trace") or [])
    retry_target = state.get("retry_target")

    if retry_target:
        statuses[retry_target] = "Retrying"
        attempt_num = (state.get("retry_counts") or {}).get(retry_target, 0) + 1
        trace.append({
            "timestamp": _now_iso(),
            "phase": "Retry Dispatch",
            "agent": retry_target,
            "status": "Retrying",
            "message": f"Supervisor re-assigning {AGENT_METADATA[retry_target]['name']} (attempt #{attempt_num}).",
        })
        return {
            "current_step": retry_target,
            "retry_target": None,
            "next_route": retry_target,
            "step_statuses": statuses,
            "execution_trace": trace,
        }

    for agent_key in state.get("step_queue") or []:
        if statuses.get(agent_key) == "Pending":
            statuses[agent_key] = "In Progress"
            trace.append({
                "timestamp": _now_iso(),
                "phase": "Task Assignment",
                "agent": agent_key,
                "status": "In Progress",
                "message": f"Supervisor assigned task to {AGENT_METADATA[agent_key]['name']}.",
            })
            return {
                "current_step": agent_key,
                "next_route": agent_key,
                "step_statuses": statuses,
                "execution_trace": trace,
            }

    return {
        "current_step": "final_synthesis",
        "next_route": "conflict_and_synthesis",
        "execution_trace": trace,
    }


def route_after_supervisor(state: SupervisorState) -> str:
    return state.get("next_route") or "conflict_and_synthesis"


def _run_specialized_agent_node(state: SupervisorState, agent_key: str) -> Dict[str, Any]:
    """Shared execution harness for specialized agent nodes with latency and exception capture."""
    runner = AGENT_RUNNERS[agent_key]
    t0 = time.perf_counter()
    try:
        res = runner(state)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "current_step": agent_key,
            "last_result": res,
            "last_error": None,
            "last_duration_ms": elapsed_ms,
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "current_step": agent_key,
            "last_result": None,
            "last_error": str(exc),
            "last_duration_ms": elapsed_ms,
        }


def market_data_node(state: SupervisorState) -> Dict[str, Any]:
    return _run_specialized_agent_node(state, "market_data")


def fundamental_node(state: SupervisorState) -> Dict[str, Any]:
    return _run_specialized_agent_node(state, "fundamental")


def technical_node(state: SupervisorState) -> Dict[str, Any]:
    return _run_specialized_agent_node(state, "technical")


def news_sentiment_node(state: SupervisorState) -> Dict[str, Any]:
    return _run_specialized_agent_node(state, "news_sentiment")


def risk_reliability_node(state: SupervisorState) -> Dict[str, Any]:
    return _run_specialized_agent_node(state, "risk_reliability")


def validate_and_track_node(state: SupervisorState) -> Dict[str, Any]:
    """
    Validates the active agent's output. If invalid or failed:
    - Retries up to `max_retries`
    - Otherwise marks the step `Unavailable` without fabricating any data.
    """
    agent_key = state["current_step"]
    result = state.get("last_result")
    error_msg = state.get("last_error")
    duration_ms = state.get("last_duration_ms", 0.0)
    max_retries = int(state.get("max_retries", 2))

    statuses = dict(state.get("step_statuses") or {})
    retries = dict(state.get("retry_counts") or {})
    outputs = dict(state.get("agent_outputs") or {})
    val_report = dict(state.get("validation_report") or {})
    unavailable = dict(state.get("unavailable_agents") or {})
    trace = list(state.get("execution_trace") or [])

    validation = validate_agent_output(agent_key, result, error_msg)
    attempt_num = retries.get(agent_key, 0) + 1

    if validation["passed"]:
        statuses[agent_key] = "Completed"
        outputs[agent_key] = result
        val_report[agent_key] = {
            "status": "Passed",
            "attempts": attempt_num,
            "duration_ms": duration_ms,
            "checks": validation["checks"],
            "notes": validation["reason"],
        }
        trace.append({
            "timestamp": _now_iso(),
            "phase": "Validation & Tracking",
            "agent": agent_key,
            "status": "Completed",
            "duration_ms": duration_ms,
            "message": f"{AGENT_METADATA[agent_key]['name']} passed validation on attempt #{attempt_num} ({duration_ms:.0f} ms).",
        })
        return {
            "step_statuses": statuses,
            "agent_outputs": outputs,
            "validation_report": val_report,
            "execution_trace": trace,
            "retry_target": None,
            "last_result": None,
            "last_error": None,
        }

    # Validation failed or error raised -> check retry budget
    current_retries = retries.get(agent_key, 0)
    if validation.get("retryable") and current_retries < max_retries:
        retries[agent_key] = current_retries + 1
        statuses[agent_key] = "Retrying"
        trace.append({
            "timestamp": _now_iso(),
            "phase": "Validation Failed — Scheduling Retry",
            "agent": agent_key,
            "status": "Retrying",
            "duration_ms": duration_ms,
            "message": (
                f"{AGENT_METADATA[agent_key]['name']} attempt #{attempt_num} failed ({validation['reason']}). "
                f"Scheduling retry {retries[agent_key]}/{max_retries}."
            ),
        })
        return {
            "step_statuses": statuses,
            "retry_counts": retries,
            "retry_target": agent_key,
            "execution_trace": trace,
            "last_result": None,
            "last_error": None,
        }

    # Retries exhausted -> mark Unavailable (strictly NO fabricated data)
    statuses[agent_key] = "Unavailable"
    unavail_note = (
        f"Marked Unavailable after {attempt_num} attempt(s) without fabricating data. "
        f"Reason: {validation['reason']}"
    )
    unavailable[agent_key] = unavail_note
    val_report[agent_key] = {
        "status": "Unavailable",
        "attempts": attempt_num,
        "duration_ms": duration_ms,
        "checks": validation["checks"],
        "notes": unavail_note,
    }
    trace.append({
        "timestamp": _now_iso(),
        "phase": "Graceful Degradation (Marked Unavailable)",
        "agent": agent_key,
        "status": "Unavailable",
        "duration_ms": duration_ms,
        "message": f"{AGENT_METADATA[agent_key]['name']} exhausted retries ({max_retries}). {unavail_note}",
    })
    return {
        "step_statuses": statuses,
        "retry_counts": retries,
        "validation_report": val_report,
        "unavailable_agents": unavailable,
        "execution_trace": trace,
        "retry_target": None,
        "last_result": None,
        "last_error": None,
    }


def conflict_and_synthesis_node(state: SupervisorState) -> Dict[str, Any]:
    """
    Node 5: Identifies conflicting findings across completed agents, verifies pipeline
    completion criteria, and triggers final consolidated report generation.
    """
    outputs = state.get("agent_outputs") or {}
    statuses = state.get("step_statuses") or {}
    unavailable = state.get("unavailable_agents") or {}
    trace = list(state.get("execution_trace") or [])

    fundamental = outputs.get("fundamental")
    technical = outputs.get("technical")
    news = outputs.get("news_sentiment")
    risk = outputs.get("risk_reliability")
    market_data = outputs.get("market_data")

    # Prefer Risk Agent's cross-agent conflict audit if it completed, else compute directly
    if risk and isinstance(risk.get("cross_agent_conflicts"), dict):
        conflicts_bundle = risk["cross_agent_conflicts"]
    else:
        conflicts_bundle = detect_cross_agent_conflicts(fundamental, technical, news)

    completed_agents = [k for k, v in statuses.items() if v == "Completed"]
    unavailable_list = [k for k, v in statuses.items() if v == "Unavailable"]

    if not completed_agents:
        overall_status = "Failed"
    elif unavailable_list:
        overall_status = "Partial (Degraded)"
    else:
        overall_status = "Completed"

    ticker = state["ticker"]
    market = state["market"]
    company_name = state.get("company_name") or ticker
    period = state["period"]

    # Build consolidated executive report
    fund_hs = (fundamental or {}).get("health_score") or {}
    tech_sig = (technical or {}).get("overall_signal")
    tech_score = (technical or {}).get("technical_score")
    news_sent = (news or {}).get("overall_sentiment")
    news_score = (news or {}).get("sentiment_score")
    vol_dd = (risk or {}).get("volatility_drawdown") or {}
    alt_scenarios = (risk or {}).get("alternative_scenarios") or []

    sections = [
        f"## Supervisor Multi-Agent Research Dossier — {company_name} ({ticker} • {market})",
        f"- **Orchestration Status**: `{overall_status}` | **Window**: {period} | **Agents Completed**: {len(completed_agents)}/{len(statuses)}",
    ]

    if fundamental:
        sections.append(
            f"### 1. Fundamental Analysis (Agent 3)\n"
            f"- Health Score: **{fund_hs.get('score', 'N/A')}/100** (Grade {fund_hs.get('grade', 'N/A')} — {fund_hs.get('verdict', 'N/A')})\n"
            f"- Revenue YoY: {(fundamental.get('revenue_earnings_analysis') or {}).get('revenue_growth_yoy', 'N/A')}% | "
            f"Net Margin: {(fundamental.get('profitability_analysis') or {}).get('net_margin_pct', 'N/A')}%"
        )
    else:
        sections.append(f"### 1. Fundamental Analysis (Agent 3)\n- **Status: Unavailable** — {unavailable.get('fundamental', 'Not executed in scope.')}")

    if technical:
        sections.append(
            f"### 2. Technical Analysis (Agent 4)\n"
            f"- Overall Signal: **{tech_sig}** (Score {tech_score}/100)\n"
            f"- Period Return: {(technical.get('trend_summary') or {}).get('period_return_pct', 'N/A')}% | "
            f"Regime: {(technical.get('trend_summary') or {}).get('trend_regime', 'N/A')}"
        )
    else:
        sections.append(f"### 2. Technical Analysis (Agent 4)\n- **Status: Unavailable** — {unavailable.get('technical', 'Not executed in scope.')}")

    if news:
        sections.append(
            f"### 3. News & Sentiment Analysis (Agent 5)\n"
            f"- Overall Sentiment: **{news_sent}** (Score {news_score}) across **{news.get('article_count', 0)}** verified article(s)."
        )
    else:
        sections.append(
            f"### 3. News & Sentiment Analysis (Agent 5)\n"
            f"- **Status: Unavailable** — {unavailable.get('news_sentiment', 'Not executed in scope.')} Zero news articles fabricated."
        )

    if risk:
        counter_sc = next((s for s in alt_scenarios if s.get("is_counter_trend_alternate")), None)
        counter_txt = (
            f"{counter_sc['scenario']}: {counter_sc['estimated_return_range']}"
            if counter_sc
            else "See Alternative Scenarios"
        )
        sections.append(
            f"### 4. Risk, Max Drawdown & Reliability (Agent 6)\n"
            f"- Risk Level: **{risk.get('overall_risk_level')}** ({risk.get('risk_score')}/100) | "
            f"Reliability: **Grade {risk.get('reliability_grade')}** ({risk.get('reliability_score')}/100)\n"
            f"- Max Drawdown (Worst Historical Loss): **{vol_dd.get('max_drawdown_pct', 'N/A')}%** | "
            f"Counter-Trend Alternate: {counter_txt}"
        )
    else:
        sections.append(f"### 4. Risk & Reliability (Agent 6)\n- **Status: Unavailable** — {unavailable.get('risk_reliability', 'Not executed in scope.')}")

    conflict_lines = [f"- **{c['pair']} ({c['severity']})**: {c['headline']} — {c['explanation']}" for c in (conflicts_bundle.get("conflicts") or [])]
    sections.append(
        "### 5. Cross-Agent Conflicting Findings\n"
        + ("\n".join(conflict_lines) if conflict_lines else "- No directional conflicts detected across available agents.")
    )

    SUPERVISOR_DISCLAIMER_TEXT = (
        "Disclaimer: This is not guaranteed data; it is AI-generated analysis based on past market data and historical predictions. "
        "Treat all synthesized metrics, scenarios, and agent outputs for informational research only."
    )

    sections.append(f"> **{SUPERVISOR_DISCLAIMER_TEXT}**")

    final_report = {
        "report_title": f"Supervisor Consolidated Research Report — {company_name} ({ticker})",
        "generated_at_utc": _now_iso(),
        "overall_status": overall_status,
        "agents_completed": len(completed_agents),
        "agents_total": len(statuses),
        "unavailable_count": len(unavailable_list),
        "conflict_count": conflicts_bundle.get("conflict_count", 0),
        "alignment_status": conflicts_bundle.get("alignment_status", "Unknown"),
        "scorecard": {
            "market_data_sessions": (market_data or {}).get("total_trading_days"),
            "fundamental_score": fund_hs.get("score"),
            "fundamental_verdict": fund_hs.get("verdict"),
            "technical_signal": tech_sig,
            "technical_score": tech_score,
            "news_sentiment": news_sent,
            "news_score": news_score,
            "news_articles": (news or {}).get("article_count"),
            "risk_level": (risk or {}).get("overall_risk_level"),
            "risk_score": (risk or {}).get("risk_score"),
            "reliability_grade": (risk or {}).get("reliability_grade"),
            "reliability_score": (risk or {}).get("reliability_score"),
            "max_drawdown_pct": vol_dd.get("max_drawdown_pct"),
        },
        "unavailable_disclosures": [
            {"agent": AGENT_METADATA.get(k, {}).get("name", k), "agent_key": k, "reason": v}
            for k, v in unavailable.items()
        ],
        "disclaimer": SUPERVISOR_DISCLAIMER_TEXT,
        "executive_dossier": "\n\n".join(sections),
    }

    trace.append({
        "timestamp": _now_iso(),
        "phase": "Final Report Generation",
        "agent": "supervisor",
        "status": overall_status,
        "message": (
            f"Final consolidated report generated ({overall_status}; "
            f"{len(completed_agents)}/{len(statuses)} agents completed, {conflicts_bundle.get('conflict_count', 0)} conflict(s))."
        ),
    })

    return {
        "conflicting_findings": conflicts_bundle,
        "final_report": final_report,
        "overall_status": overall_status,
        "execution_trace": trace,
    }


def build_supervisor_graph():
    """Compiles the LangGraph StateGraph for Multi-Agent Supervisor Orchestration."""
    graph = StateGraph(SupervisorState)

    graph.add_node("understand_request", understand_request_node)
    graph.add_node("plan_steps", plan_steps_node)
    graph.add_node("supervisor_router", supervisor_router_node)
    graph.add_node("market_data", market_data_node)
    graph.add_node("fundamental", fundamental_node)
    graph.add_node("technical", technical_node)
    graph.add_node("news_sentiment", news_sentiment_node)
    graph.add_node("risk_reliability", risk_reliability_node)
    graph.add_node("validate_and_track", validate_and_track_node)
    graph.add_node("conflict_and_synthesis", conflict_and_synthesis_node)

    graph.add_edge(START, "understand_request")
    graph.add_edge("understand_request", "plan_steps")
    graph.add_edge("plan_steps", "supervisor_router")

    graph.add_conditional_edges(
        "supervisor_router",
        route_after_supervisor,
        {
            "market_data": "market_data",
            "fundamental": "fundamental",
            "technical": "technical",
            "news_sentiment": "news_sentiment",
            "risk_reliability": "risk_reliability",
            "conflict_and_synthesis": "conflict_and_synthesis",
        },
    )

    for agent_key in AGENT_ORDER:
        graph.add_edge(agent_key, "validate_and_track")

    graph.add_edge("validate_and_track", "supervisor_router")
    graph.add_edge("conflict_and_synthesis", END)

    return graph.compile()


SUPERVISOR_WORKFLOW = build_supervisor_graph()


def run_supervisor_orchestration(
    prompt: Optional[str] = None,
    ticker: Optional[str] = None,
    market: Optional[str] = None,
    company_name: Optional[str] = None,
    period: str = "1 Year",
    max_retries: int = 2,
    requested_agents: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Executes the compiled LangGraph Supervisor Agent end-to-end and returns the full
    orchestration plan, progress/retry trace, validation audit, conflicts, and final report.
    """
    initial_state: SupervisorState = {
        "run_trace_id": str(uuid.uuid4()),
        "request_prompt": prompt or "",
        "ticker": ticker,
        "market": market,
        "company_name": company_name,
        "period": period or "1 Year",
        "max_retries": max(0, min(3, int(max_retries))),
        "requested_agents": requested_agents,
        "execution_trace": [],
    }

    final_state = SUPERVISOR_WORKFLOW.invoke(initial_state, config={"recursion_limit": 40})

    # Trim oversized raw chart arrays from agent_outputs for crisp persistence while retaining full analytics
    raw_outputs = dict(final_state.get("agent_outputs") or {})
    compact_outputs: Dict[str, Any] = {}
    for k, val in raw_outputs.items():
        if not isinstance(val, dict):
            continue
        item = dict(val)
        if k == "technical" and isinstance(item.get("chart_series"), list):
            item["chart_series"] = item["chart_series"][-90:]
        if k == "market_data" and isinstance(item.get("recent_ohlcv"), list):
            item["recent_ohlcv"] = item["recent_ohlcv"][-20:]
        compact_outputs[k] = item

    now_utc = datetime.now(timezone.utc)
    return {
        "trace_id": final_state["run_trace_id"],
        "ticker": final_state["ticker"],
        "company_name": final_state["company_name"],
        "market": final_state["market"],
        "period": final_state["period"],
        "max_retries": final_state["max_retries"],
        "request_prompt": final_state["parsed_intent"]["original_prompt"],
        "status": final_state["overall_status"],
        "parsed_intent": final_state["parsed_intent"],
        "research_plan": final_state["research_plan"],
        "step_statuses": final_state["step_statuses"],
        "retry_counts": final_state["retry_counts"],
        "execution_trace": final_state["execution_trace"],
        "validation_report": final_state["validation_report"],
        "unavailable_agents": final_state["unavailable_agents"],
        "conflicting_findings": final_state["conflicting_findings"],
        "agent_outputs": compact_outputs,
        "final_report": final_state["final_report"],
        "retrieved_at_utc": now_utc.isoformat(),
        "retrieved_at_local": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
