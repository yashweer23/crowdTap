"""Short database transactions only; no upstream calls inside this store."""
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID, uuid4
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.errors import AppError
from app.db.models import PageviewDay, PageviewSeries, Topic
from app.db.session import SessionFactory
from app.schemas.pageviews import SeriesSource


@dataclass(frozen=True)
class CachedDay:
    date: date
    views: int | None
    retrieved_at: datetime | None
    last_attempt_at: datetime
    state: str
    retry_at: datetime | None
    error_code: str | None


class PageviewCache:
    async def open(self, topic_id: UUID) -> tuple[UUID, SeriesSource]:
        async with SessionFactory() as session:
            topic = await session.get(Topic, topic_id)
            if topic is None:
                raise HTTPException(status_code=404)
            if topic.project != "en.wikipedia":
                raise AppError(422, "unsupported_project", "Only English Wikipedia is supported.")
            source = SeriesSource(topic_id=topic.id, page_id=topic.page_id,
                source_title=topic.canonical_title, description=topic.description,
                article_url="https://en.wikipedia.org/wiki/" + quote(topic.canonical_title.replace(" ", "_"), safe=""))
            values = dict(topic_id=topic.id, project=source.project, source_title=source.source_title,
                          access=source.access, agent=source.agent, granularity=source.granularity)
            await session.execute(insert(PageviewSeries).values(id=uuid4(), **values)
                                  .on_conflict_do_nothing(constraint="uq_pageview_series_source"))
            series_id = (await session.execute(select(PageviewSeries.id).filter_by(**values))).scalar_one()
            await session.commit()
            return series_id, source

    async def read(self, series_id: UUID, start: date, end: date) -> dict[date, CachedDay]:
        async with SessionFactory() as session:
            rows = (await session.execute(select(PageviewDay).where(
                PageviewDay.series_id == series_id, PageviewDay.date.between(start, end)))).scalars()
            return {row.date: CachedDay(**{key: getattr(row, key) for key in CachedDay.__dataclass_fields__}) for row in rows}

    async def record(self, series_id: UUID, days: list[date], observations: dict[date, int],
                     attempted_at: datetime, completed_at: datetime, retry_at: datetime,
                     error_code: str | None = None) -> None:
        values = [dict(series_id=series_id, date=day, views=observations.get(day),
            retrieved_at=completed_at if day in observations else None,
            last_attempt_at=attempted_at,
            state="failed" if error_code else "observed" if day in observations else "missing",
            retry_at=None if error_code or day in observations else retry_at,
            error_code=error_code) for day in days]
        statement = insert(PageviewDay).values(values)
        incoming = statement.excluded
        statement = statement.on_conflict_do_update(
            index_elements=[PageviewDay.series_id, PageviewDay.date],
            set_={
                # Absence/failure never destroys an older real observation.
                "views": func.coalesce(incoming.views, PageviewDay.views),
                "retrieved_at": func.coalesce(incoming.retrieved_at, PageviewDay.retrieved_at),
                "last_attempt_at": incoming.last_attempt_at, "state": incoming.state,
                "retry_at": incoming.retry_at, "error_code": incoming.error_code,
            },
            where=incoming.last_attempt_at >= PageviewDay.last_attempt_at,
        )
        async with SessionFactory() as session:
            await session.execute(statement)
            await session.commit()
