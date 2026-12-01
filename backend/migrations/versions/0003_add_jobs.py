"""add background review jobs

Revision ID: 0003_add_jobs
Revises: 0002_add_review_meta
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_add_jobs"
down_revision = "0002_add_review_meta"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "jobs" in inspector.get_table_names():
        return
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued", index=True),
        sa.Column("payload", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("result", sa.JSON, nullable=True),
        sa.Column("review_id", sa.Integer, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("jobs")
