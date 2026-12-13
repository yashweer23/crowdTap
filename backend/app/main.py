import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.similarity import router as similarity_router
from app.api.discovery import router as discovery_router
from app.api.news import router as news_router
from app.api.reports import router as reports_router
from app.api.health import router as health_router
from app.api.topics import router as topics_router
from app.api.pageviews import router as pageviews_router
from app.api.datasets import router as datasets_router
from app.api.explorer import router as explorer_router
from app.api.comparisons import router as comparisons_router
from app.api.anomalies import router as anomalies_router
from app.api.forecasting import router as forecasting_router
from app.api.lifecycle import router as lifecycle_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.db.session import engine

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# SQL and connection details do not belong in routine application logs.
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.getLogger(__name__).info("crowdTap API started")
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.18.0",
    description="Public interest and trend intelligence — Topic selection and historical pageview retrieval.",
    lifespan=lifespan,
    debug=False,
)
register_error_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Accept", "Content-Type"],
)
app.include_router(health_router, prefix="/api/v1")

app.include_router(topics_router, prefix="/api/v1")

app.include_router(pageviews_router, prefix="/api/v1")

app.include_router(datasets_router, prefix="/api/v1")

app.include_router(explorer_router, prefix="/api/v1")
app.include_router(comparisons_router, prefix="/api/v1")
app.include_router(anomalies_router, prefix="/api/v1")
app.include_router(forecasting_router, prefix="/api/v1")
app.include_router(lifecycle_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")

app.include_router(similarity_router, prefix="/api/v1")
app.include_router(discovery_router, prefix="/api/v1")
app.include_router(news_router, prefix="/api/v1")
