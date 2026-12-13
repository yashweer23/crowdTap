from datetime import date as DateValue, datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import JSONB

from app.db.session import Base


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("project", "page_id", name="uq_topics_project_page_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project: Mapped[str] = mapped_column(String(32))
    page_id: Mapped[int] = mapped_column(BigInteger)
    canonical_title: Mapped[str] = mapped_column(Text)
    article_url: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TopicResolution(Base):
    """Selection context is history, never part of canonical article identity."""
    __tablename__ = "topic_resolutions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    original_query: Mapped[str] = mapped_column(String(200))
    selected_page_id: Mapped[int] = mapped_column(BigInteger)
    selected_title: Mapped[str] = mapped_column(Text)
    canonical_title: Mapped[str] = mapped_column(Text)
    redirected: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PageviewSeries(Base):
    __tablename__ = "pageview_series"
    __table_args__ = (UniqueConstraint("topic_id", "project", "source_title", "access", "agent", "granularity",
                                      name="uq_pageview_series_source"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    project: Mapped[str] = mapped_column(String(32))
    source_title: Mapped[str] = mapped_column(Text)
    access: Mapped[str] = mapped_column(String(20))
    agent: Mapped[str] = mapped_column(String(20))
    granularity: Mapped[str] = mapped_column(String(10))


class PageviewDay(Base):
    """One day is both an optional observation and the latest fetch outcome."""
    __tablename__ = "pageview_days"
    __table_args__ = (
        CheckConstraint("views IS NULL OR views >= 0", name="ck_pageview_nonnegative"),
        CheckConstraint("state IN ('observed', 'missing', 'failed')", name="ck_pageview_state"),
        CheckConstraint("(views IS NULL) = (retrieved_at IS NULL)", name="ck_pageview_retrieval"),
    )
    series_id: Mapped[UUID] = mapped_column(ForeignKey("pageview_series.id", ondelete="CASCADE"), primary_key=True)
    date: Mapped[DateValue] = mapped_column(Date, primary_key=True)
    views: Mapped[int | None] = mapped_column(BigInteger)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(10))
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64))


class DatasetSnapshot(Base):
    __tablename__ = "dataset_snapshots"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    # Intentionally no cascading topic FK: historical payloads stand on their own.
    topic_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    content_hash: Mapped[str] = mapped_column(String(64))
    policy_version: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONB)


class SavedReport(Base):
    __tablename__ = "saved_reports"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    state: Mapped[str] = mapped_column(String(12))
    request: Mapped[dict] = mapped_column(JSONB)
    summary: Mapped[dict] = mapped_column(JSONB)
    stage: Mapped[str] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(default=0)
    token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    reuse: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    payload: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class NewsInvestigation(Base):
    __tablename__ = "news_investigations"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(ForeignKey("dataset_snapshots.id"))
    payload: Mapped[dict] = mapped_column(JSONB)


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"

    catalogue_version: Mapped[str] = mapped_column(String(64), primary_key=True)
    method_version: Mapped[str] = mapped_column(String(64), primary_key=True)
    cutoff: Mapped[DateValue] = mapped_column(Date, primary_key=True)
    state: Mapped[str] = mapped_column(String(12))
    token: Mapped[UUID | None] = mapped_column(Uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int]
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class SimilarityResult(Base):
    __tablename__ = "similarity_results"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(ForeignKey("dataset_snapshots.id"))
    payload: Mapped[dict] = mapped_column(JSONB)
