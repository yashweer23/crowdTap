import json
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError
from app.db.session import SessionFactory
from app.reporting.exports import FORMATS, render
from app.reporting.store import R, STATUS, status_view, submit
from app.schemas.reports import ReportRequest

router = APIRouter(prefix="/reports", tags=["Reports"])
DEMO = Path(__file__).resolve().parents[1] / "reporting" / "demo.json"


async def database():
    try:
        async with SessionFactory.begin() as session:
            yield session
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The report database is unavailable. Please try again.") from None


@router.post("", status_code=202)
async def save_report(body: ReportRequest, session=Depends(database, scope="function")):
    return await submit(session, body)


@router.get("")
async def list_reports(completed: bool = False, limit: int = Query(30, ge=1, le=50), session=Depends(database, scope="function")):
    stmt = select(*STATUS).order_by(R.created_at.desc(), R.id.desc()).limit(limit)
    if completed:
        stmt = stmt.where(R.state == "completed")
    return {"reports": [status_view(row) for row in (await session.execute(stmt)).all()]}


async def read_saved(key, session):
    if key == "demo":
        report = json.loads(DEMO.read_text())
        return {**{k: report[k] for k in ("id", "title", "type", "created_at", "articles", "requested_range", "included")},
                "state": "completed", "stage": "Completed", "error": None, "report": report}
    try:
        report_id = UUID(key)
    except ValueError:
        raise AppError(404, "report_not_found", "This report could not be found.") from None
    row = (await session.execute(select(*STATUS, R.payload).where(R.id == report_id))).one_or_none()
    if not row:
        raise AppError(404, "report_not_found", "This report could not be found.")
    return {**status_view(row), "report": row.payload}


@router.get("/{report_id}")
async def detail(report_id: str, session=Depends(database, scope="function")):
    return await read_saved(report_id, session)


@router.get("/{report_id}/exports/{fmt}")
async def download(report_id: str, fmt: Literal["markdown", "json", "observations", "forecast"], session=Depends(database, scope="function")):
    row = await read_saved(report_id, session)
    if row["state"] != "completed":
        raise AppError(409, "report_pending", "Downloads are available after report completion.")
    ext, mime = FORMATS[fmt]
    filename = f"crowdTap-{report_id}.{ext}"
    return Response(render(row["report"], fmt), media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/{report_id}/retry", status_code=202)
async def retry(report_id: UUID, session=Depends(database, scope="function")):
    stmt = update(R).where(R.id == report_id, R.state == "failed").values(
        state="queued", attempts=0, stage="Waiting for worker", error=None).returning(*STATUS)
    row = (await session.execute(stmt)).one_or_none()
    if row:
        return status_view(row)
    existing = await read_saved(str(report_id), session)
    if existing["state"] not in ("queued", "running"):
        raise AppError(409, "retry_unavailable", "Only failed reports can be retried.")
    return existing

