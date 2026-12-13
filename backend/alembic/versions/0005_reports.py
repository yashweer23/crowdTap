"""Durable report jobs and atomic, self-contained completed reports."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "saved_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("request", JSONB(), nullable=False),
        sa.Column("summary", JSONB(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("token", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text()),
        sa.Column("reuse", JSONB()),
        sa.Column("payload", JSONB()),
        sa.CheckConstraint("state IN ('queued','running','completed','failed')"),
        sa.CheckConstraint("(state = 'completed') = (payload IS NOT NULL)"),
        sa.CheckConstraint("(state = 'running') = (token IS NOT NULL AND lease_until IS NOT NULL)"),
    )
    op.create_index("ix_saved_reports_state_created", "saved_reports", ["state", "created_at"])
    op.execute("""
        CREATE TRIGGER saved_report_immutable BEFORE UPDATE ON saved_reports
        FOR EACH ROW WHEN (OLD.state = 'completed')
        EXECUTE FUNCTION crowdpulse_reject_snapshot_update()
    """)


def downgrade():
    op.drop_table("saved_reports")

