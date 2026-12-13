"""Title-specific daily pageview cache with per-day fetch state."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pageview_series",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("topic_id", sa.Uuid(), sa.ForeignKey("topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project", sa.String(32), nullable=False),
        sa.Column("source_title", sa.Text(), nullable=False),
        sa.Column("access", sa.String(20), nullable=False),
        sa.Column("agent", sa.String(20), nullable=False),
        sa.Column("granularity", sa.String(10), nullable=False),
        sa.UniqueConstraint("topic_id", "project", "source_title", "access", "agent", "granularity", name="uq_pageview_series_source"),
    )
    op.create_table(
        "pageview_days",
        sa.Column("series_id", sa.Uuid(), sa.ForeignKey("pageview_series.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("views", sa.BigInteger(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.CheckConstraint("views IS NULL OR views >= 0", name="ck_pageview_nonnegative"),
        sa.CheckConstraint("state IN ('observed', 'missing', 'failed')", name="ck_pageview_state"),
        sa.CheckConstraint("(views IS NULL) = (retrieved_at IS NULL)", name="ck_pageview_retrieval"),
    )


def downgrade() -> None:
    op.drop_table("pageview_days")
    op.drop_table("pageview_series")
