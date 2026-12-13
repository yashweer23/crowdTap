"""Catalogue, atomic job claims and read-only discovery feed."""
from collections import Counter
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.analytics.discovery import POLICY, boards, period
from app.db.models import DiscoveryRun as Run
from app.db.session import SessionFactory
from app.schemas.topics import QueryText

CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue.json"
LEASE = timedelta(seconds=210)
MAX_ATTEMPTS = 3


class Catalogue(BaseModel):
    version: str = Field(min_length=1, max_length=64)
    categories: dict[QueryText, list[QueryText]]

    @model_validator(mode="after")
    def check_size(self):
        if not 1 <= len(self.entries) <= 24 or any("|" in title for _, title in self.entries):
            raise ValueError("Configure 1–24 individual article titles.")
        return self

    @property
    def entries(self):
        return [(cat, title) for cat, titles in self.categories.items() for title in titles]

    @classmethod
    def load(cls):
        return cls.model_validate_json(CATALOGUE.read_text(encoding="utf-8"))


def default_cutoff():
    return datetime.now(UTC).date() - timedelta(days=POLICY.cutoff_delay)


def result_for(catalogue, cutoff, topics):
    evaluated = [t for t in topics if t["status"] == "evaluated"]
    counts = Counter(t["category"] for t in topics if t["status"] != "duplicate")
    partial = len(evaluated) < sum(counts.values()) or any(t["observed_days"] < POLICY.days for t in evaluated)
    return {"catalogue_version": catalogue.version, "method_version": POLICY.version, "policy": asdict(POLICY),
            "period": period(cutoff), "categories": dict(counts), "size": sum(counts.values()),
            "evaluated": len(evaluated), "partial": partial, "topics": topics, **boards(evaluated)}


def job_key(catalogue, cutoff):
    return dict(catalogue_version=catalogue.version, method_version=POLICY.version, cutoff=cutoff)


async def claim(catalogue: Catalogue, cutoff: date, retry: bool):
    key = job_key(catalogue, cutoff)
    token = uuid4()
    expired = and_(Run.state == "running", Run.started_at < func.now()-LEASE)
    fields = dict(state="running", token=token, started_at=func.now(), finished_at=None)
    async with SessionFactory.begin() as session:
        # An interrupted last attempt must not look like a running job forever.
        failures = [{"category": c, "title": t, "status": "failed", "reason": "Refresh interrupted."}
                    for c, t in catalogue.entries]
        await session.execute(update(Run).filter_by(**key).where(expired, Run.attempts >= MAX_ATTEMPTS)
                              .values(state="failed", token=None, finished_at=func.now(),
                                      result=result_for(catalogue, cutoff, failures)))
        stmt = insert(Run).values(**key, attempts=1, **fields).on_conflict_do_update(
            index_elements=[Run.catalogue_version, Run.method_version, Run.cutoff],
            set_={**fields, "attempts": Run.attempts+1},
            where=and_(Run.attempts < MAX_ATTEMPTS, or_(expired, Run.state == "failed" if retry else False)))
        return await session.scalar(stmt.returning(Run.token))


async def finish(catalogue, cutoff, token, result):
    state = "published" if result["evaluated"] else "failed"
    async with SessionFactory.begin() as session:
        stmt = update(Run).filter_by(**job_key(catalogue, cutoff)).where(Run.token == token, Run.state == "running")
        saved = await session.scalar(stmt.values(state=state, finished_at=func.now(), token=None,
                                                 result=result).returning(Run.state))
        return saved or "superseded"


async def feed():
    """Read complete publications only. An older board is always returned as a unit."""
    catalogue = Catalogue.load()
    cutoff = default_cutoff()
    current = and_(Run.catalogue_version == catalogue.version, Run.method_version == POLICY.version)
    stmt = select(Run).where(Run.state != "running", Run.cutoff <= cutoff).order_by(
        Run.cutoff.desc(), current.desc(), Run.finished_at.desc()).limit(1)
    async with SessionFactory() as session:
        latest = await session.scalar(stmt)
        failed = latest if latest and latest.state == "failed" else None
        published = await session.scalar(stmt.where(Run.state == "published")) if failed else latest
    chosen = published or failed
    if chosen:
        data = {**chosen.result, "refreshed_at": chosen.finished_at.isoformat()}
    else:
        categories = {c: len(titles) for c, titles in catalogue.categories.items()}
        data = {"size": len(catalogue.entries), "categories": categories, "catalogue_version": catalogue.version}
    stale = bool(published and (failed or published.cutoff < cutoff or published.catalogue_version != catalogue.version
                               or published.method_version != POLICY.version))
    return {"state": chosen.state if chosen else "pending", "stale": stale, "expected_cutoff": cutoff.isoformat(),
            "last_failure": {"cutoff": failed.cutoff.isoformat(), "finished_at": failed.finished_at.isoformat(),
                             "topics": failed.result["topics"]} if failed else None, **data}

