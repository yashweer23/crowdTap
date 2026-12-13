import asyncio
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Query
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.errors import AppError
from app.providers.pageviews import PageviewProvider
from app.schemas.pageviews import PageviewsResponse
from app.services.pageview_cache import PageviewCache
from app.services.pageviews import retrieve_pageviews

router = APIRouter(prefix="/topics", tags=["Pageviews"])


@router.get("/{topic_id}/pageviews", response_model=PageviewsResponse)
async def pageviews(topic_id: UUID, start: Annotated[str, Query(max_length=10)],
                    end: Annotated[str, Query(max_length=10)]) -> PageviewsResponse:
    settings = get_settings()
    try:
        # Hard wall-clock cap includes client setup, cache I/O, fetching and commit.
        async with asyncio.timeout(settings.pageviews_budget_seconds):
            async with httpx.AsyncClient(headers={"User-Agent": settings.wikipedia_user_agent, "Accept": "application/json"},
                                         timeout=settings.wikipedia_timeout_seconds, follow_redirects=False) as client:
                return await retrieve_pageviews(topic_id, start, end, PageviewProvider(client, settings), PageviewCache(), settings)
    except TimeoutError:
        raise AppError(504, "pageviews_budget_exhausted", "The retrieval deadline was reached. Retry to continue from committed cache progress.") from None
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "The pageview cache is unavailable. Please try again.") from None
