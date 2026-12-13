import asyncio
from uuid import UUID

import httpx
from fastapi import APIRouter
from sqlalchemy.exc import SQLAlchemyError

from app.analytics.preparation import PreparationError
from app.core.config import get_settings
from app.core.errors import AppError
from app.providers.pageviews import PageviewProvider
from app.schemas.datasets import DatasetRequest, DatasetResponse
from app.services.datasets import get_dataset, save_dataset
from app.services.pageview_cache import PageviewCache
from app.services.pageviews import retrieve_pageviews

router = APIRouter(tags=["Datasets"])


@router.post("/topics/{topic_id}/datasets", response_model=DatasetResponse, status_code=201)
async def create_dataset(topic_id: UUID, body: DatasetRequest) -> DatasetResponse:
    settings = get_settings()
    try:
        async with asyncio.timeout(settings.pageviews_budget_seconds):
            async with httpx.AsyncClient(headers={"User-Agent": settings.wikipedia_user_agent, "Accept": "application/json"},
                                         timeout=settings.wikipedia_timeout_seconds, follow_redirects=False) as client:
                # One retrieval capture only. Preparation and persistence make no provider calls.
                captured = await retrieve_pageviews(topic_id, body.start, body.end,
                    PageviewProvider(client, settings), PageviewCache(), settings)
            return await save_dataset(captured)
    except PreparationError as exc:
        raise AppError(422, "invalid_dataset", str(exc)) from None
    except TimeoutError:
        raise AppError(504, "dataset_budget_exhausted", "Dataset preparation exceeded the request deadline. Please retry.") from None
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The dataset database is unavailable. Please try again.") from None


@router.get("/datasets/{dataset_id}", response_model=DatasetResponse)
async def read_dataset(dataset_id: UUID) -> DatasetResponse:
    try:
        return await get_dataset(dataset_id)
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The dataset database is unavailable. Please try again.") from None
