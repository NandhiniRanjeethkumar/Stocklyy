import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import sessionmaker

from app.auth import get_current_user
from app.database import Base, engine

# ---------------------------------------------------------
# Saved research reports (history)
#
# Every report created on the Report tab is stored for the user who
# generated it. The full structured report is kept as JSON, so it can be
# opened again or exported to PDF / Markdown later without re-running
# the agents.
# ---------------------------------------------------------

router = APIRouter(
    prefix="/reports",
    tags=["Report History"]
)

# Older reports beyond this number are removed automatically
MAX_SAVED_PER_USER = 50

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class SavedReport(Base):
    __tablename__ = "saved_reports"

    id = Column(Integer, primary_key=True, index=True)

    # Who owns the report (the user's id, or email if there is no id)
    owner = Column(String(255), index=True, nullable=False)

    title = Column(String(255), nullable=False)
    ticker = Column(String(32), index=True)
    company = Column(String(255))
    market = Column(String(16))
    status = Column(String(16))
    request = Column(Text)

    completed_count = Column(Integer, default=0)
    unavailable_count = Column(Integer, default=0)

    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    report_json = Column(
        Text().with_variant(mysql.LONGTEXT(), "mysql"),
        nullable=False,
    )


_table_ready = False


def _ensure_table():
    """Creates the table on first use, so it works whatever the import
    order in main.py is."""
    global _table_ready

    if not _table_ready:
        Base.metadata.create_all(bind=engine, tables=[SavedReport.__table__])
        _table_ready = True


def _owner_key(user):
    """Works whether get_current_user returns a User object, a dict or an
    email string."""
    value = None

    if isinstance(user, dict):
        value = user.get("id") or user.get("user_id") or user.get("email")
    elif isinstance(user, str):
        value = user
    else:
        for attribute in ("id", "user_id", "email"):
            value = getattr(user, attribute, None)

            if value:
                break

    if not value:
        raise HTTPException(status_code=401, detail="Could not identify the user.")

    return str(value)


def _iso(moment):
    if moment is None:
        return None

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    return moment.isoformat()


def _summary(row):
    return {
        "id": row.id,
        "title": row.title,
        "ticker": row.ticker,
        "company": row.company,
        "market": row.market,
        "status": row.status,
        "request": row.request,
        "completed_count": row.completed_count,
        "unavailable_count": row.unavailable_count,
        "created_at": _iso(row.created_at),
    }


# ---------------------------------------------------------
# Saving (called by the report generator)
# ---------------------------------------------------------

def save_report(user, report, request_text=""):
    """Stores a generated report for the user and returns its id."""
    _ensure_table()

    owner = _owner_key(user)
    meta = report.get("meta") or {}

    row = SavedReport(
        owner=owner,
        title=str(meta.get("title") or "Research report")[:255],
        ticker=str(meta.get("ticker") or "")[:32] or None,
        company=(str(meta["company"])[:255] if meta.get("company") else None),
        market=str(meta.get("market") or "")[:16] or None,
        status=str(meta.get("status") or "")[:16] or None,
        request=request_text or meta.get("request") or "",
        completed_count=len(meta.get("analyses_completed") or []),
        unavailable_count=len(meta.get("analyses_unavailable") or []),
        report_json=json.dumps(report, ensure_ascii=False),
    )

    with SessionLocal() as db:
        db.add(row)
        db.commit()
        db.refresh(row)

        new_id = row.id

        # Keep only the newest reports for this user
        stale = (
            db.query(SavedReport.id)
            .filter(SavedReport.owner == owner)
            .order_by(SavedReport.created_at.desc(), SavedReport.id.desc())
            .offset(MAX_SAVED_PER_USER)
            .all()
        )

        if stale:
            db.query(SavedReport).filter(
                SavedReport.id.in_([item[0] for item in stale])
            ).delete(synchronize_session=False)
            db.commit()

    return new_id


# ---------------------------------------------------------
# Endpoints
# ---------------------------------------------------------

def _find(db, report_id, owner):
    row = (
        db.query(SavedReport)
        .filter(SavedReport.id == report_id, SavedReport.owner == owner)
        .first()
    )

    if row is None:
        raise HTTPException(status_code=404, detail="Report not found.")

    return row


@router.get("")
def list_reports(
    limit: int = Query(50, ge=1, le=100),
    current_user=Depends(get_current_user)
):
    _ensure_table()
    owner = _owner_key(current_user)

    with SessionLocal() as db:
        rows = (
            db.query(SavedReport)
            .filter(SavedReport.owner == owner)
            .order_by(SavedReport.created_at.desc(), SavedReport.id.desc())
            .limit(limit)
            .all()
        )

        return {"reports": [_summary(row) for row in rows]}


@router.get("/{report_id}")
def get_report(
    report_id: int,
    current_user=Depends(get_current_user)
):
    _ensure_table()
    owner = _owner_key(current_user)

    with SessionLocal() as db:
        row = _find(db, report_id, owner)

        try:
            report = json.loads(row.report_json)
        except ValueError:
            raise HTTPException(
                status_code=500,
                detail="This saved report is damaged and cannot be opened."
            )

        return {**_summary(row), "report": report}


@router.delete("/{report_id}")
def delete_report(
    report_id: int,
    current_user=Depends(get_current_user)
):
    _ensure_table()
    owner = _owner_key(current_user)

    with SessionLocal() as db:
        row = _find(db, report_id, owner)
        db.delete(row)
        db.commit()

    return {"deleted": True, "id": report_id}


@router.get("/{report_id}/export/{file_format}")
def export_saved_report(
    report_id: int,
    file_format: str,
    current_user=Depends(get_current_user)
):
    if file_format not in ("pdf", "markdown"):
        raise HTTPException(
            status_code=400,
            detail="Use 'pdf' or 'markdown'."
        )

    _ensure_table()
    owner = _owner_key(current_user)

    # Imported here to avoid a circular import with the report generator
    from app.agents.report_generation_agent import render_markdown, render_pdf

    with SessionLocal() as db:
        row = _find(db, report_id, owner)

        try:
            report = json.loads(row.report_json)
        except ValueError:
            raise HTTPException(
                status_code=500,
                detail="This saved report is damaged and cannot be exported."
            )

    stem = re.sub(
        r"[^A-Za-z0-9_-]", "",
        str((report.get("meta") or {}).get("file_stem") or "research_report")
    ) or "research_report"

    try:
        if file_format == "pdf":
            content = render_pdf(report)
            media_type = "application/pdf"
            filename = f"{stem}.pdf"
        else:
            content = render_markdown(report).encode("utf-8")
            media_type = "text/markdown; charset=utf-8"
            filename = f"{stem}.md"

    except HTTPException:
        raise

    except Exception as e:
        print("Saved report export error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Unable to export this report."
        )

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )