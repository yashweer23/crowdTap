"""Frozen shape comparisons and their follow-up evidence."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("similarity_results",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("dataset_snapshots.id"), nullable=False),
        sa.Column("payload", JSONB(), nullable=False))


def downgrade():
    op.drop_table("similarity_results")

