from datetime import timedelta
from uuid import uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.errors import AppError
from app.db.models import DatasetSnapshot, NewsInvestigation, SavedReport, SimilarityResult
from app.db.session import SessionFactory
from app.reporting.generate import summary_for
from app.reporting.reuse import collect

MAX_ATTEMPTS = 3
LEASE = timedelta(seconds=90)
R = SavedReport
STATUS = (R.id, R.created_at, R.state, R.stage, R.error, R.summary)


def status_view(row):
    return {"id": str(row.id), "created_at": row.created_at.isoformat(), "state": row.state,
            "stage": row.stage, "error": row.error, **row.summary}


async def submit(session, request):
    encoded = request.model_dump(mode="json")
    if not request.similarity_id:
        encoded.pop("similarity_id")
    if not request.investigation_id:
        encoded.pop("investigation_id")
    existing = await session.scalar(select(R.request).where(R.id == request.action_id))
    if existing is None:
        d = DatasetSnapshot
        rows = (await session.execute(select(d.id, d.content_hash, d.payload["source"].label("source"),
            d.payload["requested_range"].label("dates")).where(d.id.in_(request.snapshot_ids)))).all()
        by_id = {row.id: row for row in rows}
        if len(rows) != len(request.snapshot_ids):
            raise AppError(404, "dataset_not_found", "One or more selected snapshots could not be found.")
        ordered = [by_id[key] for key in request.snapshot_ids]
        articles = {(r.source["project"], r.source["page_id"]) for r in ordered}
        if len(articles) != len(ordered) or any(r.dates != ordered[0].dates for r in ordered):
            raise AppError(422, "invalid_comparison", "Select distinct articles with the same snapshot dates.")
        meta = [{"payload": {"source": row.source, "requested_range": row.dates}} for row in ordered]
        reuse = collect(request, [(r.id, r.content_hash) for r in ordered])
        if request.similarity_id:
            match = await session.get(SimilarityResult, request.similarity_id)
            if (not match or match.snapshot_id != ordered[0].id
                    or match.payload["query"]["content_hash"] != ordered[0].content_hash):
                raise AppError(422, "invalid_similarity", "Choose a comparison made from this saved dataset.")
            reuse["similarity"] = match.payload
        if request.investigation_id:
            saved = await session.get(NewsInvestigation, request.investigation_id)
            if (not saved or saved.snapshot_id != ordered[0].id
                    or saved.payload["content_hash"] != ordered[0].content_hash):
                raise AppError(422, "invalid_investigation", "Choose an investigation from this saved dataset.")
            # Copy the exact result into the durable job in the same transaction.
            reuse["news"] = saved.payload
        stmt = insert(R).values(id=request.action_id, request=encoded, summary=summary_for(request, meta),
                                state="queued", stage="Waiting for worker",
                                reuse=reuse)
        await session.execute(stmt.on_conflict_do_nothing(index_elements=[R.id]))
        existing = await session.scalar(select(R.request).where(R.id == request.action_id))
    if existing and existing.get("forecast"):
        # Older idempotency keys predate the opt-in flag.
        existing["forecast"].setdefault("advanced", False)
    if existing != encoded:
        raise AppError(409, "save_action_conflict", "This save action already identifies a different report.")
    return status_view((await session.execute(select(*STATUS).where(R.id == request.action_id))).one())


async def claim():
    expired = and_(R.state == "running", R.lease_until <= func.now())
    async with SessionFactory.begin() as session:
        await session.execute(update(R).where(expired, R.attempts >= MAX_ATTEMPTS).values(
            state="failed", token=None, lease_until=None, error="Worker interrupted on its final attempt. Retry this report."))
        task = await session.scalar(select(R).where(or_(R.state == "queued", expired), R.attempts < MAX_ATTEMPTS)
                                    .order_by(R.created_at, R.id).limit(1).with_for_update(skip_locked=True))
        if task is None:
            return None
        task.token = uuid4()
        task.state = "running"
        task.stage = "Loading saved snapshots"
        task.lease_until = func.now() + LEASE
        task.attempts += 1
        task.error = None
        return task


class LostLease(Exception):
    pass


async def owned_update(task, **fields):
    async with SessionFactory.begin() as session:
        stmt = update(R).where(R.id == task.id, R.state == "running", R.token == task.token)
        result = await session.execute(stmt.values(**fields))
        if not result.rowcount:
            raise LostLease

