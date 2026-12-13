from uuid import UUID

from fastapi import APIRouter

from app.analytics.forecasting import HORIZONS, analyze_forecasting
from app.core.errors import AppError
from app.api.snapshot_analysis import snapshot_analysis

router = APIRouter(prefix="/datasets", tags=["Forecasting"])


@router.get("/{dataset_id}/forecasting")
async def forecasting(dataset_id: UUID, horizon: int = 30, advanced: bool = False) -> dict:
    if horizon not in HORIZONS:
        raise AppError(422, "invalid_horizon", "Choose a horizon of 7, 30, 60 or 90 calendar days.")
    return await snapshot_analysis(dataset_id, analyze_forecasting, horizon=horizon, advanced=advanced)
