"""Self-contained immutable dataset snapshots."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dataset_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
    )
    op.create_index("ix_dataset_snapshots_topic_id", "dataset_snapshots", ["topic_id"])
    op.execute("""
        CREATE FUNCTION crowdpulse_reject_snapshot_update() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Dataset snapshots cannot be updated';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER dataset_snapshot_immutable
        BEFORE UPDATE ON dataset_snapshots
        FOR EACH ROW EXECUTE FUNCTION crowdpulse_reject_snapshot_update()
    """)


def downgrade() -> None:
    op.drop_table("dataset_snapshots")
    op.execute("DROP FUNCTION crowdpulse_reject_snapshot_update()")
