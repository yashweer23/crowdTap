"""Immutable, snapshot-scoped GDELT search evidence."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "news_investigations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), sa.ForeignKey("dataset_snapshots.id"), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
    )


def downgrade():
    op.drop_table("news_investigations")

