"""Resolved Wikipedia topics and explicit selection context."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "topics",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project", sa.String(32), nullable=False),
        sa.Column("page_id", sa.BigInteger(), nullable=False),
        sa.Column("canonical_title", sa.Text(), nullable=False),
        sa.Column("article_url", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "page_id", name="uq_topics_project_page_id"),
    )
    op.create_table(
        "topic_resolutions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("topic_id", sa.Uuid(), sa.ForeignKey("topics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_query", sa.String(200), nullable=False),
        sa.Column("selected_page_id", sa.BigInteger(), nullable=False),
        sa.Column("selected_title", sa.Text(), nullable=False),
        sa.Column("canonical_title", sa.Text(), nullable=False),
        sa.Column("redirected", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_topic_resolutions_topic_id", "topic_resolutions", ["topic_id"])


def downgrade() -> None:
    op.drop_index("ix_topic_resolutions_topic_id", table_name="topic_resolutions")
    op.drop_table("topic_resolutions")
    op.drop_table("topics")
