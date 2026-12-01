"""add review metadata for pull-request diffs

Revision ID: 0002_add_review_meta
Revises: 0001_add_auth
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_add_review_meta"
down_revision = "0001_add_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("reviews")}
    if "meta" not in columns:
        op.add_column("reviews", sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("reviews", "meta")
