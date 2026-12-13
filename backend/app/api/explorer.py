from uuid import UUID

from fastapi import APIRouter
from sqlalchemy.exc import SQLAlchemyError

from app.analytics.explorer import AnalyticsError, describe_dataset
from app.core.errors import AppError
from app.reporting.reuse import remember
from app.services.datasets import get_dataset

router = APIRouter(prefix="/datasets", tags=["Explorer"])


@router.get("/{dataset_id}/explorer")
async def explorer(dataset_id: UUID) -> dict:
    try:
        snapshot = await get_dataset(dataset_id)
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The dataset database is unavailable. Please try again.") from None
    payload = snapshot.payload
    if snapshot.policy_version != payload.get("policy_version") or snapshot.content_hash != payload.get("content_hash"):
        raise AppError(422, "invalid_dataset_format", "The saved dataset metadata is inconsistent.")
    try:
        result = describe_dataset(payload)
        if not isinstance(payload.get("source"), dict):
            raise AnalyticsError("invalid_dataset_format", "The snapshot has no valid source metadata.")
    except AnalyticsError as exc:
        raise AppError(422, exc.code, str(exc)) from None
    remember("explorer", [(snapshot.id, snapshot.content_hash)], {}, result)
    return {
        "snapshot_id": snapshot.id, "content_hash": snapshot.content_hash,
        "policy_version": snapshot.policy_version, "source": payload["source"],
        "requested_range": payload["requested_range"], "quality": payload["quality"], **result,
    }
