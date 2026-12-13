from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DateRange(BaseModel):
    start: date
    end: date


class SeriesSource(BaseModel):
    topic_id: UUID
    page_id: int
    project: Literal["en.wikipedia"] = "en.wikipedia"
    source_title: str
    article_url: str
    description: str | None = None
    access: Literal["all-access"] = "all-access"
    agent: Literal["user"] = "user"
    granularity: Literal["daily"] = "daily"


class Observation(BaseModel):
    date: date
    views: int = Field(ge=0)
    retrieved_at: datetime
    stale: bool
    origin: Literal["cache", "upstream"]


class RetrievalWarning(BaseModel):
    code: str
    message: str
    ranges: list[DateRange] = Field(default_factory=list)


class RetrievalInfo(BaseModel):
    requested_at: datetime
    completed_at: datetime
    upstream_requests: int
    fetched_ranges: list[DateRange]
    failed_ranges: list[DateRange]
    deferred_ranges: list[DateRange]
    unavailable_ranges: list[DateRange]
    cache_observations: int
    upstream_observations: int
    next_retry_at: datetime | None


class PageviewsResponse(BaseModel):
    source: SeriesSource
    requested_range: DateRange
    available_range: DateRange | None
    observations: list[Observation]
    observation_count: int
    requested_days: int
    missing_ranges: list[DateRange]
    coverage: Literal["complete", "partial", "empty"]
    status: Literal["complete", "partial", "empty"]
    freshness: Literal["fresh", "stale", "unavailable"]
    origin: Literal["cache", "upstream", "both", "none"]
    retrieval: RetrievalInfo
    warnings: list[RetrievalWarning]
