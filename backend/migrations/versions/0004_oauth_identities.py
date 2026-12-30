"""Provider subjects for login, independent of repository access."""
from alembic import op
import sqlalchemy as sa

revision = "0004_oauth_identities"
down_revision = "0003_add_jobs"
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table("oauth_identities"):
        op.create_table("oauth_identities",
            sa.Column("provider", sa.String(12), primary_key=True),
            sa.Column("subject", sa.String(255), primary_key=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.UniqueConstraint("user_id", "provider"))


def downgrade():
    op.drop_table("oauth_identities")
