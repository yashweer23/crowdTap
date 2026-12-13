from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str = Field(strict=True, min_length=10, max_length=10, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    end: str = Field(strict=True, min_length=10, max_length=10, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class DatasetResponse(BaseModel):
    id: UUID
    created_at: datetime
    content_hash: str
    policy_version: str
    # Stored payload is returned verbatim, never interpreted by a newer policy.
    payload: dict[str, Any]
