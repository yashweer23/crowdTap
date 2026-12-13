from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

QueryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00-\x1f\x7f]+$")]
PageId = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]


class ArticleCandidate(BaseModel):
    page_id: int
    title: str
    article_url: str
    description: str | None
    is_disambiguation: bool


class SearchResponse(BaseModel):
    query: str
    candidates: list[ArticleCandidate]


class ResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_id: PageId
    original_query: QueryText


class ResolutionContext(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    original_query: str
    selected_page_id: int
    selected_title: str
    canonical_title: str
    redirected: bool


class SavedTopic(BaseModel):
    id: UUID
    project: Literal["en.wikipedia"]
    page_id: int
    canonical_title: str
    article_url: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    resolution: ResolutionContext
