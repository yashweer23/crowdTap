import asyncio
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.session import engine
from app.schemas.health import ErrorResponse, LiveResponse, ReadyResponse

router = APIRouter(prefix="/health", tags=["Health"])
logger = logging.getLogger(__name__)


@router.get("/live", response_model=LiveResponse)
async def live() -> LiveResponse:
    return LiveResponse()


@router.get("/ready", response_model=ReadyResponse, responses={503: {"model": ErrorResponse}})
async def ready() -> ReadyResponse | JSONResponse:
    try:
        # The deadline covers pool checkout, connection, query, and release.
        async with asyncio.timeout(get_settings().readiness_timeout_seconds):
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
    except (TimeoutError, SQLAlchemyError, OSError):
        logger.warning("Readiness check failed: database unavailable")
        return JSONResponse(
            status_code=503,
            content={"error": {"code": "database_unavailable", "message": "Database is unavailable."}},
        )
    return ReadyResponse()
