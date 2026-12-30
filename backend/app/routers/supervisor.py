"""
Supervisor Agent Router (Module 7)
Endpoints for running LangGraph multi-agent orchestration pipelines, tracking execution/retry
traces, inspecting cross-agent conflicts & validation audits, and managing saved runs.
"""

from datetime import datetime, timezone
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import SupervisorOrchestrationRun, User
from app.schemas import SupervisorOrchestrateRequest, SupervisorRunSummary
from app.services.market_data import DEFAULT_TICKERS
from app.services.supervisor_agent import run_supervisor_orchestration

router = APIRouter(prefix="/api/supervisor", tags=["Module 7: Supervisor Agent & Orchestration"])


@router.post("/orchestrate", status_code=status.HTTP_201_CREATED)
def orchestrate_multi_agent_research(
    payload: SupervisorOrchestrateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Runs the LangGraph Supervisor Agent:
    1. Understands the natural-language or structured research request
    2. Plans ordered steps across specialized agents
    3. Assigns tasks, tracks progress/latencies, and validates structured outputs
    4. Retries failed steps up to `max_retries` and marks exhausted agents `Unavailable` without fabricating
    5. Detects cross-agent conflicts and triggers final consolidated report synthesis
    Upserts the run per (user, ticker, market) in PostgreSQL.
    """
    if payload.ticker and payload.market:
        market_upper = payload.market.strip().upper()
        clean_ticker = payload.ticker.strip().upper()
        market_stocks = [s for s in DEFAULT_TICKERS if s["market"].upper() == market_upper]
        if not any(s["ticker"].upper() == clean_ticker for s in market_stocks):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Company symbol '{payload.ticker}' is not listed on the {market_upper} exchange. Please select a valid company.",
            )

    try:
        run_data = run_supervisor_orchestration(
            prompt=payload.prompt,
            ticker=payload.ticker,
            market=payload.market,
            company_name=payload.company_name,
            period=payload.period or "1 Year",
            max_retries=payload.max_retries,
            requested_agents=payload.requested_agents,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Supervisor orchestration failed: {exc}",
        )

    now_utc = datetime.now(timezone.utc)
    existing_rows = (
        db.query(SupervisorOrchestrationRun)
        .filter(
            SupervisorOrchestrationRun.user_id == current_user.user_id,
            SupervisorOrchestrationRun.ticker == run_data["ticker"],
            SupervisorOrchestrationRun.market == run_data["market"],
        )
        .order_by(SupervisorOrchestrationRun.retrieved_at.desc())
        .all()
    )

    if existing_rows:
        db_entry = existing_rows[0]
        for dup in existing_rows[1:]:
            db.delete(dup)
        db_entry.request_prompt = run_data["request_prompt"]
        db_entry.company_name = run_data["company_name"]
        db_entry.period = run_data["period"]
        db_entry.max_retries = run_data["max_retries"]
        db_entry.status = run_data["status"]
        db_entry.parsed_intent = json.dumps(run_data["parsed_intent"])
        db_entry.research_plan = json.dumps(run_data["research_plan"])
        db_entry.step_statuses = json.dumps(run_data["step_statuses"])
        db_entry.retry_counts = json.dumps(run_data["retry_counts"])
        db_entry.execution_trace = json.dumps(run_data["execution_trace"])
        db_entry.validation_report = json.dumps(run_data["validation_report"])
        db_entry.agent_outputs = json.dumps(run_data["agent_outputs"])
        db_entry.conflicting_findings = json.dumps(run_data["conflicting_findings"])
        db_entry.unavailable_agents = json.dumps(run_data["unavailable_agents"])
        db_entry.final_report = json.dumps(run_data["final_report"])
        db_entry.retrieved_at = now_utc
        db_entry.completed_at = now_utc
    else:
        db_entry = SupervisorOrchestrationRun(
            user_id=current_user.user_id,
            request_prompt=run_data["request_prompt"],
            ticker=run_data["ticker"],
            company_name=run_data["company_name"],
            market=run_data["market"],
            period=run_data["period"],
            max_retries=run_data["max_retries"],
            status=run_data["status"],
            parsed_intent=json.dumps(run_data["parsed_intent"]),
            research_plan=json.dumps(run_data["research_plan"]),
            step_statuses=json.dumps(run_data["step_statuses"]),
            retry_counts=json.dumps(run_data["retry_counts"]),
            execution_trace=json.dumps(run_data["execution_trace"]),
            validation_report=json.dumps(run_data["validation_report"]),
            agent_outputs=json.dumps(run_data["agent_outputs"]),
            conflicting_findings=json.dumps(run_data["conflicting_findings"]),
            unavailable_agents=json.dumps(run_data["unavailable_agents"]),
            final_report=json.dumps(run_data["final_report"]),
            retrieved_at=now_utc,
            completed_at=now_utc,
        )
        db.add(db_entry)

    db.commit()
    db.refresh(db_entry)

    return {
        "run_id": db_entry.run_id,
        **run_data,
    }


@router.get("/history", response_model=List[SupervisorRunSummary])
def list_supervisor_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns deduplicated Supervisor orchestration runs for the authenticated user."""
    records = (
        db.query(SupervisorOrchestrationRun)
        .filter(SupervisorOrchestrationRun.user_id == current_user.user_id)
        .order_by(SupervisorOrchestrationRun.retrieved_at.desc())
        .all()
    )

    seen = set()
    unique = []
    for rec in records:
        key = (rec.ticker.upper(), rec.market.upper())
        if key not in seen:
            seen.add(key)
            unique.append(rec)
        if len(unique) >= 25:
            break
    return unique


@router.get("/{run_id}")
def get_supervisor_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Loads a persisted LangGraph Supervisor orchestration dossier by run_id."""
    record = (
        db.query(SupervisorOrchestrationRun)
        .filter(
            SupervisorOrchestrationRun.run_id == run_id,
            SupervisorOrchestrationRun.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supervisor orchestration run not found.",
        )

    return {
        "run_id": record.run_id,
        "ticker": record.ticker,
        "company_name": record.company_name,
        "market": record.market,
        "period": record.period,
        "max_retries": record.max_retries,
        "request_prompt": record.request_prompt,
        "status": record.status,
        "parsed_intent": json.loads(record.parsed_intent) if record.parsed_intent else {},
        "research_plan": json.loads(record.research_plan) if record.research_plan else [],
        "step_statuses": json.loads(record.step_statuses) if record.step_statuses else {},
        "retry_counts": json.loads(record.retry_counts) if record.retry_counts else {},
        "execution_trace": json.loads(record.execution_trace) if record.execution_trace else [],
        "validation_report": json.loads(record.validation_report) if record.validation_report else {},
        "agent_outputs": json.loads(record.agent_outputs) if record.agent_outputs else {},
        "conflicting_findings": json.loads(record.conflicting_findings) if record.conflicting_findings else {},
        "unavailable_agents": json.loads(record.unavailable_agents) if record.unavailable_agents else {},
        "final_report": json.loads(record.final_report) if record.final_report else {},
        "retrieved_at_utc": record.retrieved_at.isoformat(),
        "retrieved_at_local": record.retrieved_at.strftime("%Y-%m-%d %H:%M:%S"),
    }


@router.delete("/{run_id}")
def delete_supervisor_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a persisted Supervisor orchestration run."""
    record = (
        db.query(SupervisorOrchestrationRun)
        .filter(
            SupervisorOrchestrationRun.run_id == run_id,
            SupervisorOrchestrationRun.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supervisor orchestration run not found.",
        )

    db.delete(record)
    db.commit()
    return {"message": f"Deleted supervisor run for {record.ticker}."}
