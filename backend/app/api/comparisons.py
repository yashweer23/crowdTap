from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from app.analytics.comparison import compare_snapshots
from app.analytics.explorer import AnalyticsError
from app.core.errors import AppError
from app.reporting.reuse import remember
from app.services.datasets import get_dataset

router = APIRouter(tags=["Comparisons"])


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_ids: list[UUID] = Field(min_length=2, max_length=5)


@router.post("/comparisons")
async def compare(request: ComparisonRequest) -> dict:
    try:
        snapshots = [(await get_dataset(key)).model_dump(mode="json") for key in request.snapshot_ids]
        result = compare_snapshots(snapshots)
        remember("comparison", [(s["id"], s["content_hash"]) for s in snapshots], {}, result)
        return result
    except AnalyticsError as exc:
        raise AppError(422, exc.code, str(exc)) from None
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The dataset database is unavailable. Please try again.") from None
