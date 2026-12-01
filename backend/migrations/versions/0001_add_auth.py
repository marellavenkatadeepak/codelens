"""add users and review ownership

Revision ID: 0001_add_auth
Revises:
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_add_auth"
down_revision = None
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("email", sa.String(255), nullable=False),
            sa.Column("username", sa.String(50), nullable=False),
            sa.Column("hashed_password", sa.String(255), nullable=False),
            sa.Column("github_id", sa.String(100), nullable=True),
            sa.Column("github_login", sa.String(100), nullable=True),
            sa.Column("github_access_token", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("email"),
            sa.UniqueConstraint("username"),
            sa.UniqueConstraint("github_id"),
        )
        op.create_index("ix_users_email", "users", ["email"], unique=True)
        op.create_index("ix_users_username", "users", ["username"], unique=True)

    if "reviews" not in tables:
        op.create_table(
            "reviews",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("source", sa.String(30), nullable=False),
            sa.Column("source_ref", sa.String(500), nullable=False),
            sa.Column("language", sa.String(40), nullable=False),
            sa.Column("score", sa.Integer(), nullable=False),
            sa.Column("findings", sa.JSON(), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_reviews_user_id", "reviews", ["user_id"], unique=False)
        return

    review_columns = {column["name"] for column in inspector.get_columns("reviews")}
    if "user_id" not in review_columns:
        op.add_column("reviews", sa.Column("user_id", sa.Integer(), nullable=True))
        op.create_index("ix_reviews_user_id", "reviews", ["user_id"], unique=False)

def downgrade() -> None:
    op.drop_index("ix_reviews_user_id", table_name="reviews")
    op.drop_column("reviews", "user_id")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
