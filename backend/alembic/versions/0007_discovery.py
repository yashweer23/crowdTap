"""One bounded discovery job and its atomic result per catalogue, method and cutoff."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "discovery_runs",
        sa.Column("catalogue_version", sa.String(64), primary_key=True),
        sa.Column("method_version", sa.String(64), primary_key=True),
        sa.Column("cutoff", sa.Date(), primary_key=True),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("token", sa.Uuid()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("result", JSONB()),
        sa.CheckConstraint("state IN ('running','published','failed')"),
        sa.CheckConstraint("(state = 'running') = (token IS NOT NULL)"),
        sa.CheckConstraint("(state = 'running') = (finished_at IS NULL)"),
    )


def downgrade():
    op.drop_table("discovery_runs")

