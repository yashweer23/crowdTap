from fastapi import APIRouter
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError
from app.services.discovery import feed

router = APIRouter(tags=["Discovery"])


@router.get("/discovery")
async def discovery():
    try:
        return await feed()
    except SQLAlchemyError:
        raise AppError(503, "database_unavailable", "Saved discovery results are unavailable. Try again later.") from None

