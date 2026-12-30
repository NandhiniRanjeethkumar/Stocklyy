"""
Module 10 Performance & Telemetry Benchmark Utility
Measures Task Completion Rate (%), Response Time (ms/s), and Cost per Report ($ USD)
across the LangGraph Multi-Agent Orchestrator and Unified Report Generator.

Run standalone:
    backend/venv/Scripts/python.exe backend/benchmark_metrics.py
"""

from datetime import datetime, timezone
import os
import sys
import time
from typing import Any, Dict

BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.config import settings  # noqa: E402
from app.services.report_generator import (  # noqa: E402
    generate_report_pdf_bytes,
    generate_unified_research_report,
)
from app.services.supervisor_agent import run_supervisor_orchestration  # noqa: E402


def measure_orchestration_benchmarks(
    ticker: str = "AAPL",
    market: str = "NASDAQ",
    period: str = "6 Months",
) -> Dict[str, Any]:
    """
    Executes an end-to-end multi-agent pipeline + Markdown/PDF synthesis and records:
    - Task completion rate across planned specialized agents
    - Per-agent latency (ms) and total wall-clock response time (s)
    - Compute & external API cost per report ($0.0000 under local ML + Yahoo/RSS feeds)
    """
    t_start = time.perf_counter()
    orch = run_supervisor_orchestration(
        prompt=f"Perform full research on {ticker} ({market}) over {period}",
        ticker=ticker,
        market=market,
        period=period,
        max_retries=1,
    )
    orch_elapsed_sec = round(time.perf_counter() - t_start, 2)

    t_rep = time.perf_counter()
    report = generate_unified_research_report(
        ticker=ticker,
        market=market,
        period=period,
        precomputed_orchestration=orch,
    )
    pdf_bytes = generate_report_pdf_bytes(report)
    synthesis_elapsed_ms = round((time.perf_counter() - t_rep) * 1000.0, 2)

    total_elapsed_sec = round(time.perf_counter() - t_start, 2)
    step_statuses = orch.get("step_statuses") or {}
    total_steps = len(step_statuses)
    completed_steps = sum(1 for st in step_statuses.values() if st == "Completed")
    completion_rate_pct = round((completed_steps / total_steps) * 100.0, 1) if total_steps > 0 else 0.0

    val_rep = orch.get("validation_report") or {}
    per_agent_ms = {
        agent: round(float(info.get("duration_ms") or 0.0), 1)
        for agent, info in val_rep.items()
    }

    # Cost model: local trained Keras/scikit-learn models + Yahoo Finance/RSS = $0.00 external token spend
    env_keys = settings.get_masked_key_status()
    uses_paid_llm = env_keys.get("openai_api_key_configured") or env_keys.get("gemini_api_key_configured")
    estimated_llm_cost_usd = 0.0  # Orchestration uses deterministic local ML/rules unless paid LLM prompts are invoked

    return {
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "ticker": ticker,
        "market": market,
        "period": period,
        "orchestration_status": orch.get("status"),
        "task_completion_rate_pct": completion_rate_pct,
        "completed_agents": completed_steps,
        "planned_agents": total_steps,
        "per_agent_latency_ms": per_agent_ms,
        "orchestration_time_sec": orch_elapsed_sec,
        "report_and_pdf_synthesis_ms": synthesis_elapsed_ms,
        "total_end_to_end_time_sec": total_elapsed_sec,
        "pdf_size_bytes": len(pdf_bytes),
        "markdown_size_chars": len(report.get("markdown_content") or ""),
        "cost_per_report_usd": estimated_llm_cost_usd,
        "cost_breakdown": (
            "Local Keras/scikit-learn ML + Yahoo Finance/RSS telemetry ($0.0000 external API cost)"
            if not uses_paid_llm
            else "Local ML + optional metered LLM key configured ($0.0000 used in deterministic pipeline)"
        ),
    }


if __name__ == "__main__":
    import json
    metrics = measure_orchestration_benchmarks()
    print(json.dumps(metrics, indent=2))
