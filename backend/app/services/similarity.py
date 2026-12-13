"""Local catalogue identity lookup and bounded reference selection. No provider imports."""
from datetime import date

from sqlalchemy import Date, String, cast, func, select, union_all

from app.analytics.explorer import SUPPORTED_POLICY
from app.analytics.similarity import DAY, FILTERS, LOOKBACK, MAX_ARTICLES, SNAPSHOTS_PER_ARTICLE
from app.db.models import DatasetSnapshot as D, Topic, TopicResolution
from app.db.session import SessionFactory
from app.services.datasets import serialize
from app.services.discovery import Catalogue


async def reference_pool(query):
    catalogue = Catalogue.load()
    titles = [title for _, title in catalogue.entries]
    source = D.payload["source"]
    page = source["page_id"].astext
    # Only exact captured titles or verified selections (including redirects) establish membership.
    # Never use free-text original queries to assign identity.
    identities = union_all(
        select(source["source_title"].astext.label("title"), page.label("page"), D.created_at.label("stamp"))
        .where(source["project"].astext == "en.wikipedia", source["source_title"].astext.in_(titles)),
        select(TopicResolution.selected_title, cast(Topic.page_id, String), TopicResolution.created_at)
        .join(Topic, Topic.id == TopicResolution.topic_id)
        .where(Topic.project == "en.wikipedia", TopicResolution.selected_title.in_(titles)),
    ).subquery()
    local_ids = select(identities.c.page).distinct(identities.c.title).order_by(
        identities.c.title, identities.c.stamp.desc(), identities.c.page)
    start = date.fromisoformat(query["start"])
    first, last = start-LOOKBACK*DAY, start-DAY
    lo = cast(D.payload["requested_range"]["start"].astext, Date)
    hi = cast(D.payload["requested_range"]["end"].astext, Date)
    overlap = func.least(hi, last)-func.greatest(lo, first)
    async with SessionFactory() as session:
        monitored = set((await session.scalars(local_ids)).all())
        pages = sorted(monitored - {str(query["page_id"])})[:MAX_ARTICLES]
        # Calendar overlap only. No dependence on observed values, quality or follow-up.
        order = func.row_number().over(partition_by=page, order_by=(overlap.desc(), D.created_at.desc(), D.id.desc()))
        pool = select(D.id, order.label("position"), func.count().over().label("total")).where(
            D.policy_version == SUPPORTED_POLICY, page.in_(pages), lo <= last, hi >= first,
            *(source[key].astext == value for key, value in FILTERS.items())).subquery()
        stmt = select(D, pool.c.total).join(pool, pool.c.id == D.id).where(pool.c.position <= SNAPSHOTS_PER_ARTICLE)
        rows = (await session.execute(stmt)).all()
    refs = [serialize(row).model_dump(mode="json") for row, _ in rows]
    return refs, {"catalogue_version": catalogue.version, "catalogue_size": len(titles),
                  "resolved": len(monitored), "self_excluded": str(query["page_id"]) in monitored,
                  "omitted_snapshots": (rows[0][1] if rows else 0) - len(rows)}

