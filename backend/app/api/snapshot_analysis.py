from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.analytics.explorer import AnalyticsError
from app.core.errors import AppError
from app.reporting.reuse import remember
from app.services.datasets import get_dataset


async def snapshot_analysis(dataset_id, analyze, **options):
    try:
        snapshot = await get_dataset(dataset_id)
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The dataset database is unavailable. Please try again.") from None
    payload = snapshot.payload
    if snapshot.policy_version != payload.get("policy_version") or snapshot.content_hash != payload.get("content_hash"):
        raise AppError(422, "invalid_dataset_format", "The saved dataset metadata is inconsistent.")
    try:
        analysis = await run_in_threadpool(analyze, payload, **options)
    except AnalyticsError as exc:
        raise AppError(422, exc.code, str(exc)) from None
    section = analyze.__name__.removeprefix("analyze_")
    identities = [(snapshot.id, snapshot.content_hash)]
    remember(section, identities, options, analysis)
    if section == "decay" and options.get("event_start") is None and analysis["selected"]:
        remember(section, identities, {"event_start": analysis["selected"]["start"]}, analysis)
    return {"snapshot_id": snapshot.id, "content_hash": snapshot.content_hash, "source": payload["source"],
            "requested_range": payload["requested_range"], **analysis}
