from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.analytics.explorer import AnalyticsError
from app.analytics.preparation import PreparationError, daily_date
from app.analytics.similarity import compare, query_window
from app.core.errors import AppError
from app.db.models import SimilarityResult
from app.db.session import SessionFactory
from app.services.datasets import get_dataset
from app.services.similarity import reference_pool

router = APIRouter(tags=["Trajectory similarity"])


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    end: str | None = None
    length: Literal[14, 28] = 14
    method: Literal["euclidean", "dtw"] = "euclidean"


def unavailable():
    return AppError(503, "database_unavailable", "Saved comparisons are temporarily unavailable. Please retry.")


@router.post("/datasets/{dataset_id}/similarity", status_code=201)
async def find_similar(dataset_id: UUID, body: Request):
    try:
        snapshot = (await get_dataset(dataset_id)).model_dump(mode="json")
        dates = snapshot["payload"]["requested_range"]
        query = query_window(snapshot, daily_date(body.end if body.end is not None else dates["end"]), body.length)
        references, coverage = await reference_pool(query)
        data = await run_in_threadpool(compare, query, references, body.method)
        data["scope"].update(coverage)
        key = uuid4()
        data.update(id=str(key), created_at=datetime.now(UTC).isoformat(), requested_range=dates)
        async with SessionFactory.begin() as session:
            session.add(SimilarityResult(id=key, snapshot_id=dataset_id, payload=data))
        return data
    except PreparationError as exc:
        raise AppError(422, "invalid_date", "Use a valid query end date in YYYY-MM-DD format.") from exc
    except AnalyticsError as exc:
        raise AppError(422, exc.code, str(exc)) from None
    except SQLAlchemyError:
        raise unavailable() from None


@router.get("/similarity/{result_id}")
async def reopen(result_id: UUID):
    try:
        async with SessionFactory() as session:
            saved = await session.get(SimilarityResult, result_id)
            if not saved:
                raise AppError(404, "similarity_not_found", "This saved comparison could not be found.")
            return saved.payload
    except SQLAlchemyError:
        raise unavailable() from None

