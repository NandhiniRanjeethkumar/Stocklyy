from datetime import datetime, timezone
import json
import math
import re
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.report import extract_agent_report_markdown
from ..agents.supervisor import (
    AnalysisError,
    resolve_research_target_from_prompt,
    run_supervised_analysis,
)
from ..analysis.pdf_report import markdown_to_pdf_bytes
from ..analysis.risk import _compute_drawdown_episodes
from ..analysis.technical import build_chart_rows, compute_ml_outlook
from ..config import settings
from ..data import DataUnavailable, prices
from ..database import get_db
from ..deps import get_current_user
from ..models import COMPLETED, FAILED, PENDING, PROCESSING, ResearchTask, User
from ..schemas import (
    ExportPdfIn,
    OrchestrateIn,
    ResearchDetail,
    ResearchIn,
    ResearchMetricsOut,
    ResearchSummary,
)
from ..stocks import PERIOD_DAYS
from ..workflow import run_workflow

router = APIRouter(prefix="/api/research", tags=["research"])


def _dispatch_research_task(task: ResearchTask, background: BackgroundTasks, db: Session) -> None:
    """Execute inline on serverless runtimes (which freeze after HTTP response) or in background."""
    if settings.IS_SERVERLESS:
        run_workflow(task.id)
        db.refresh(task)
    else:
        background.add_task(run_workflow, task.id)


@router.post("", response_model=ResearchSummary, status_code=status.HTTP_201_CREATED)
def start_research(
    payload: ResearchIn,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # The owner is the user from the verified JWT, never anything in the request body.
    task = ResearchTask(
        user_id=user.id,
        company_name=payload.company_name,
        ticker=payload.ticker,
        market=payload.market,
        analysis_period=payload.analysis_period,
        research_goal=payload.research_goal,
        orchestration_state=json.dumps(
            {"config": {"max_retries": payload.max_retries, "demo_mode": payload.demo_mode}}
        ),
        status=PENDING,
    )
    db.add(task)
    db.commit()
    _dispatch_research_task(task, background, db)
    return task


@router.post("/orchestrate", response_model=ResearchDetail)
def orchestrate_research(
    payload: OrchestrateIn,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Parse a natural-language research request and dispatch the LangGraph Supervisor."""
    try:
        target = resolve_research_target_from_prompt(
            payload.prompt,
            ticker_override=payload.ticker_override,
            market_override=payload.market_override,
            period_override=payload.period_override,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))

    config_blob = json.dumps(
        {"config": {"max_retries": payload.max_retries, "demo_mode": payload.demo_mode}}
    )

    if payload.save_history:
        task = ResearchTask(
            user_id=user.id,
            company_name=target["company_name"],
            ticker=target["ticker"],
            market=target["market"],
            analysis_period=target["analysis_period"],
            research_goal=payload.prompt,
            orchestration_state=config_blob,
            status=PENDING,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        _dispatch_research_task(task, background, db)
        return task

    # Ephemeral run without saving to research_tasks
    class _EphemeralTask:
        company_name = target["company_name"]
        ticker = target["ticker"]
        market = target["market"]
        analysis_period = target["analysis_period"]
        research_goal = payload.prompt
        max_retries = payload.max_retries
        demo_mode = payload.demo_mode

    now = datetime.now(timezone.utc)
    try:
        report, orchestration = run_supervised_analysis(
            _EphemeralTask(),
            max_retries=payload.max_retries,
            demo_mode=payload.demo_mode,
        )
    except AnalysisError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))

    return {
        "id": 0,
        "company_name": target["company_name"],
        "ticker": target["ticker"],
        "market": target["market"],
        "analysis_period": target["analysis_period"],
        "research_goal": payload.prompt,
        "status": COMPLETED,
        "error": None,
        "report": report,
        "orchestration": orchestration,
        "created_at": now,
        "completed_at": datetime.now(timezone.utc),
    }


@router.get("", response_model=list[ResearchSummary])
def list_research(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Only the logged-in user's tasks, newest first."""
    stmt = (
        select(ResearchTask)
        .where(ResearchTask.user_id == user.id)
        .order_by(ResearchTask.created_at.desc(), ResearchTask.id.desc())
        .limit(200)
    )
    return db.scalars(stmt).all()


@router.get("/metrics", response_model=ResearchMetricsOut)
def get_research_metrics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Aggregate task completion rate, response time, and estimated cost per report for the logged-in user."""
    tasks = db.scalars(
        select(ResearchTask)
        .where(ResearchTask.user_id == user.id)
        .order_by(ResearchTask.created_at.desc())
        .limit(500)
    ).all()

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status == COMPLETED)
    failed_tasks = sum(1 for t in tasks if t.status == FAILED)
    active_tasks = total_tasks - completed_tasks - failed_tasks
    terminal = completed_tasks + failed_tasks
    completion_rate = round((completed_tasks / terminal) * 100.0, 2) if terminal > 0 else 0.0

    durations_ms: list[float] = []
    costs_usd: list[float] = []
    citation_passes: list[bool] = []
    for t in tasks:
        orch = None
        if t.orchestration_state:
            try:
                orch = json.loads(t.orchestration_state)
            except Exception:
                orch = None
        metrics = (orch or {}).get("metrics") if isinstance(orch, dict) else None
        if isinstance(metrics, dict) and metrics.get("duration_ms") is not None:
            durations_ms.append(float(metrics["duration_ms"]))
        elif t.completed_at and t.created_at:
            c_at = t.completed_at if t.completed_at.tzinfo else t.completed_at.replace(tzinfo=timezone.utc)
            s_at = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
            diff_ms = max(0.0, (c_at - s_at).total_seconds() * 1000.0)
            durations_ms.append(round(diff_ms, 2))

        if isinstance(metrics, dict) and metrics.get("estimated_cost_usd") is not None:
            costs_usd.append(float(metrics["estimated_cost_usd"]))
        elif t.status == COMPLETED:
            costs_usd.append(0.0)

        if isinstance(metrics, dict) and isinstance(metrics.get("citation_check"), dict):
            citation_passes.append(bool(metrics["citation_check"].get("passed", False)))

    avg_ms = round(sum(durations_ms) / len(durations_ms), 2) if durations_ms else None
    min_ms = round(min(durations_ms), 2) if durations_ms else None
    max_ms = round(max(durations_ms), 2) if durations_ms else None
    p95_ms = None
    if durations_ms:
        sorted_d = sorted(durations_ms)
        idx = min(len(sorted_d) - 1, max(0, int(math.ceil(0.95 * len(sorted_d)) - 1)))
        p95_ms = round(sorted_d[idx], 2)

    total_cost = round(sum(costs_usd), 6)
    avg_cost = round(total_cost / len(costs_usd), 6) if costs_usd else 0.0
    citation_rate = (
        round((sum(1 for p in citation_passes if p) / len(citation_passes)) * 100.0, 2)
        if citation_passes
        else None
    )

    return ResearchMetricsOut(
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        failed_tasks=failed_tasks,
        active_tasks=active_tasks,
        completion_rate_pct=completion_rate,
        avg_response_time_ms=avg_ms,
        min_response_time_ms=min_ms,
        max_response_time_ms=max_ms,
        p95_response_time_ms=p95_ms,
        avg_cost_per_report_usd=avg_cost,
        total_cost_usd=total_cost,
        citation_pass_rate_pct=citation_rate,
    )


@router.get("/{task_id}", response_model=ResearchDetail)
def get_research(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Filtering by user_id too means another user's task looks exactly like a missing one.
    task = db.scalar(
        select(ResearchTask).where(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
    )
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found.")
    return task


def _build_task_charts_data(task: ResearchTask) -> dict:
    """Gather price curve, drawdown curve, ML probabilities & agent scores for PDF charts."""
    charts: dict = {}
    if task.orchestration_state:
        try:
            orch = json.loads(task.orchestration_state) or {}
            outputs = orch.get("agent_outputs") or {}
            scores = {
                k: float(v["score"])
                for k, v in outputs.items()
                if isinstance(v, dict) and v.get("score") is not None
            }
            if scores:
                charts["agent_scores"] = scores
        except Exception:
            pass

    days = PERIOD_DAYS.get(task.analysis_period, 365)
    try:
        data = prices.get_prices(task.market, task.ticker, days)
        rows, df = build_chart_rows(data, days)
        if rows:
            step = max(1, len(rows) // 160)
            sampled = rows[::step]
            if sampled[-1] is not rows[-1]:
                sampled.append(rows[-1])
            charts["price_series"] = [
                {"date": r["date"], "close": r["close"]}
                for r in sampled
                if r.get("close") is not None
            ]
        close = df["close"].dropna()
        if len(close) >= 2:
            dd = close / close.cummax() - 1.0
            step = max(1, len(close) // 160)
            dd_pts = [
                {"date": close.index[i].strftime("%Y-%m-%d"), "drawdown": round(float(dd.iloc[i]), 4)}
                for i in range(0, len(close), step)
            ]
            last_idx = len(close) - 1
            if dd_pts and dd_pts[-1]["date"] != close.index[last_idx].strftime("%Y-%m-%d"):
                dd_pts.append(
                    {"date": close.index[last_idx].strftime("%Y-%m-%d"), "drawdown": round(float(dd.iloc[last_idx]), 4)}
                )
            charts["drawdown_series"] = dd_pts
            episodes = _compute_drawdown_episodes(close)
            if episodes:
                charts["drawdown_episodes"] = episodes
        ml_prob, _ = compute_ml_outlook(data.frame)
        if ml_prob:
            charts["ml_probabilities"] = ml_prob
    except Exception:
        pass
    return charts


@router.post("/export-pdf")
def export_markdown_as_pdf(
    payload: ExportPdfIn,
    user: User = Depends(get_current_user),
):
    """Convert any structured Markdown research report into a downloadable PDF file."""
    pdf_bytes = markdown_to_pdf_bytes(payload.title, payload.markdown, charts_data=payload.charts_data)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", (payload.filename or "research_report")).strip("_") or "research_report"
    if not stem.lower().endswith(".pdf"):
        stem = f"{stem}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{stem}"'},
    )


@router.get("/{task_id}/download")
def download_research(
    task_id: int,
    format: Literal["txt", "md", "pdf"] = "txt",
    agent: Literal["Technical", "Fundamentals", "Sentiment", "Risk"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download a completed research report (full or single-agent) as PDF (.pdf), Markdown (.md), or plain text (.txt)."""
    task = db.scalar(
        select(ResearchTask).where(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
    )
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found.")
    if task.status != COMPLETED or not task.report:
        raise HTTPException(status.HTTP_409_CONFLICT, "Research report is not ready for download yet.")

    safe_ticker = re.sub(r"[^A-Za-z0-9._-]+", "_", task.ticker).strip("_") or "stock"
    agent_suffix = f"_{agent.lower()}_agent" if agent else "_research"
    filename = f"{safe_ticker}{agent_suffix}_report_{task.id}.{format}"

    report_text = task.report
    agent_output = None
    if agent:
        if task.orchestration_state:
            try:
                orch = json.loads(task.orchestration_state) or {}
                agent_output = (orch.get("agent_outputs") or {}).get(agent)
            except Exception:
                agent_output = None
        report_text = extract_agent_report_markdown(
            task.report,
            agent,
            company_name=task.company_name,
            ticker=task.ticker,
            market=task.market,
            analysis_period=task.analysis_period,
            agent_output=agent_output,
        )

    if format == "pdf":
        scope_label = f"{agent} Agent Report" if agent else "Multi-Agent Research Report"
        title = f"{task.company_name} ({task.ticker}) - {scope_label}"
        charts_data = _build_task_charts_data(task)
        if agent:
            filtered_charts: dict = {}
            scores = charts_data.get("agent_scores") or {}
            if agent in scores:
                filtered_charts["agent_scores"] = {agent: scores[agent]}
            if agent == "Technical":
                if "price_series" in charts_data:
                    filtered_charts["price_series"] = charts_data["price_series"]
                if "ml_probabilities" in charts_data:
                    filtered_charts["ml_probabilities"] = charts_data["ml_probabilities"]
            elif agent == "Risk":
                if "drawdown_series" in charts_data:
                    filtered_charts["drawdown_series"] = charts_data["drawdown_series"]
                if "drawdown_episodes" in charts_data:
                    filtered_charts["drawdown_episodes"] = charts_data["drawdown_episodes"]
            charts_data = filtered_charts
        content: bytes | str = markdown_to_pdf_bytes(title, report_text, charts_data=charts_data)
        media_type = "application/pdf"
    elif format == "md":
        if report_text.lstrip().startswith("# "):
            content = report_text
        else:
            content = (
                f"# {task.company_name} ({task.ticker}) — Multi-Agent Research Report\n\n"
                f"- **Market:** {task.market}\n"
                f"- **Analysis Period:** {task.analysis_period}\n\n"
                f"```text\n{report_text}\n```\n"
            )
        media_type = "text/markdown; charset=utf-8"
    else:
        content = report_text
        media_type = "text/plain; charset=utf-8"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _val(x, digits=4):
    """JSON-safe number (NaN/inf -> None)."""
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), digits)


@router.get("/{task_id}/chart")
def research_chart(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Price history for the report's charts: OHLCV plus the indicators the Technical agent uses
    (moving averages, RSI, MACD), computed on the full history and then cut to the analysis window."""
    task = db.scalar(
        select(ResearchTask).where(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
    )
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found.")

    days = PERIOD_DAYS[task.analysis_period]
    try:
        data = prices.get_prices(task.market, task.ticker, days)
    except DataUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))

    rows, df = build_chart_rows(data, days)
    ml_probabilities, ml_trajectory = compute_ml_outlook(data.frame)
    first, last = float(df["close"].iloc[0]), float(df["close"].iloc[-1])
    return {
        "symbol": data.symbol, "source": data.source, "retrieved_at": data.retrieved_at,
        "period": task.analysis_period, "rows": rows,
        "ml_probabilities": ml_probabilities,
        "ml_trajectory": ml_trajectory,
        "summary": {
            "start_date": rows[0]["date"], "end_date": rows[-1]["date"],
            "first_close": _val(first), "last_close": _val(last),
            "period_return": _val(last / first - 1, 6),
            "high": _val(float(df["high"].max())), "low": _val(float(df["low"].min())),
        },
    }
