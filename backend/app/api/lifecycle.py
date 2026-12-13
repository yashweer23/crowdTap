from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.analytics.decay import analyze_decay
from app.analytics.lifecycle import analyze_lifecycle
from app.api.snapshot_analysis import snapshot_analysis

router = APIRouter(prefix="/datasets", tags=["Trend Lifecycle"])


@router.get("/{dataset_id}/lifecycle")
async def lifecycle(dataset_id: UUID) -> dict:
    return await snapshot_analysis(dataset_id, analyze_lifecycle)


@router.get("/{dataset_id}/decay")
async def decay(dataset_id: UUID, event_start: Annotated[str | None, Query(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")] = None) -> dict:
    return await snapshot_analysis(dataset_id, analyze_decay, event_start=event_start)
