"""Resolve spike identity on the server. Only explicit submissions contact GDELT."""
from datetime import UTC, date, datetime, timedelta
import re
from uuid import UUID, uuid4

from fastapi import APIRouter
import httpx
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.analytics.anomalies import analyze_anomalies
from app.analytics.news import VERSION, rank_articles
from app.api.snapshot_analysis import snapshot_analysis
from app.core.errors import AppError
from app.db.models import DatasetSnapshot, NewsInvestigation
from app.db.session import SessionFactory
from app.providers.gdelt import LIMIT, PROVIDER, search_articles

router = APIRouter(prefix="/datasets", tags=["Event Intelligence"])
MESSAGES = {
    "matches": "These headlines coincide with the spike. Timing and wording alone cannot establish a cause.",
    "empty": "No matching headlines were retained from this limited search. Other coverage may exist.",
    "unsupported": "This window starts before GDELT DOC coverage begins in January 2017.",
    "unverified": "Article-list coverage for this period could not be verified. An empty list cannot rule out news.",
}


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_start: str
    query: str


@router.get("")
async def recent_datasets():
    d = DatasetSnapshot
    try:
        async with SessionFactory() as session:
            rows = await session.execute(select(d.id, d.payload["source"]["source_title"].astext,
                d.payload["requested_range"]).order_by(d.created_at.desc(), d.id).limit(20))
            return {"datasets": [{"id": key, "title": title, "dates": dates} for key, title, dates in rows]}
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "Could not list saved datasets. Try again.") from None


@router.get("/{dataset_id}/news-events")
async def news_events(dataset_id: UUID):
    data = await snapshot_analysis(dataset_id, analyze_anomalies)
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    events = []
    for event in reversed(data["events"]):
        if event["direction"] != "spike":
            continue
        peak = date.fromisoformat(event["representative_date"])
        events.append({"start": event["start"], "end": event["end"], "peak_date": peak.isoformat(),
                       "views": event["actual"], "window": {"start": (peak-timedelta(days=3)).isoformat(),
                       "end": min(yesterday, peak+timedelta(days=3)).isoformat()}})
    title = data["source"]["source_title"]
    default = " ".join(re.findall(r"\w+", title.split("(")[0]))[:80].strip()
    return {k: data[k] for k in ("snapshot_id", "content_hash", "source", "requested_range",
                                 "status", "method_version")} | {"events": events, "suggestion": default}


@router.post("/{dataset_id}/investigations", status_code=201)
async def investigate(dataset_id: UUID, body: Search):
    query = " ".join(body.query.split())
    if not re.fullmatch(r"[\w .’'&+\-]{2,80}", query) or not any(c.isalnum() for c in query):
        raise AppError(422, "news_phrase", "Use one short phrase of 2–80 characters without search operators or quotes.")
    data = await news_events(dataset_id)
    event = next((e for e in data["events"] if e["start"] == body.event_start), None)
    if not event:
        raise AppError(422, "invalid_spike", "Choose a detected positive spike in this saved dataset.")
    window = event["window"]
    async with httpx.AsyncClient(timeout=5, headers={"Accept": "application/json",
                                "User-Agent": "crowdTap/0.16 (Event Intelligence headline research)"}) as client:
        status, items, examined = await search_articles(client, query, date.fromisoformat(window["start"]),
                                                        date.fromisoformat(window["end"]))
    articles = rank_articles(items, data["source"]["source_title"], query, date.fromisoformat(event["peak_date"]))
    if status == "in_window":
        status = "matches" if articles else "empty"
    key = uuid4()
    result = {"id": str(key), "snapshot_id": str(dataset_id), "content_hash": data["content_hash"],
              "source": data["source"], "event": event, "event_method": data["method_version"],
              "method_version": VERSION, "provider": PROVIDER, "query": query, "limit": LIMIT,
              "retrieved_at": datetime.now(UTC).isoformat() if status != "unsupported" else None,
              "outcome": status, "message": MESSAGES[status], "examined": examined,
              "retained": len(articles), "articles": articles}
    try:
        async with SessionFactory.begin() as session:
            session.add(NewsInvestigation(id=key, snapshot_id=dataset_id, payload=result))
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "Could not save this investigation. Try again.") from None
    return result

