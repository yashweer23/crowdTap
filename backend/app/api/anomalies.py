from uuid import UUID

from fastapi import APIRouter
from app.analytics.anomalies import analyze_anomalies
from app.analytics.change_points import analyze_change_points
from app.api.snapshot_analysis import snapshot_analysis

router = APIRouter(prefix="/datasets", tags=["Anomalies"])


@router.get("/{dataset_id}/anomalies")
async def anomalies(dataset_id: UUID) -> dict:
    return await snapshot_analysis(dataset_id, analyze_anomalies)


@router.get("/{dataset_id}/change-points")
async def change_points(dataset_id: UUID) -> dict:
    return await snapshot_analysis(dataset_id, analyze_change_points)
