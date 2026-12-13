import asyncio
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_session
from app.providers.wikipedia import WikipediaProvider
from app.schemas.topics import QueryText, ResolveRequest, SavedTopic, SearchResponse
from app.services.topics import load_topic, save_topic

router = APIRouter(prefix="/topics", tags=["Topics"])


async def provider() -> AsyncIterator[WikipediaProvider]:
    settings = get_settings()
    async with httpx.AsyncClient(
        headers={"User-Agent": settings.wikipedia_user_agent, "Accept": "application/json"},
        timeout=settings.wikipedia_timeout_seconds, follow_redirects=False,
    ) as client:
        yield WikipediaProvider(client, settings)


Provider = Annotated[WikipediaProvider, Depends(provider)]
Session = Annotated[AsyncSession, Depends(get_session)]


def provider_timeout() -> AppError:
    return AppError(504, "provider_timeout", "Wikipedia took too long to respond. Please try again.")


def database_failure() -> AppError:
    return AppError(503, "database_unavailable", "The topic database is unavailable. Please try again.")


@router.get("/search", response_model=SearchResponse)
async def search_topics(q: Annotated[QueryText, Query()], wikipedia: Provider,
                        limit: Annotated[int, Query(ge=1, le=20)] = 10) -> SearchResponse:
    try:
        async with asyncio.timeout(30):
            candidates = await wikipedia.search(q, limit)
    except TimeoutError:
        raise provider_timeout() from None
    return SearchResponse(query=q, candidates=candidates)


@router.post("/resolve", response_model=SavedTopic)
async def resolve_topic(body: ResolveRequest, wikipedia: Provider, session: Session) -> SavedTopic:
    try:
        async with asyncio.timeout(30):
            candidate, context = await wikipedia.resolve(body.page_id, body.original_query)
    except TimeoutError:
        raise provider_timeout() from None
    try:
        return await save_topic(session, candidate, context)
    except SQLAlchemyError:
        raise database_failure() from None


@router.get("/{topic_id}", response_model=SavedTopic)
async def get_topic(topic_id: UUID, session: Session) -> SavedTopic:
    try:
        return await load_topic(session, topic_id)
    except SQLAlchemyError:
        raise database_failure() from None
