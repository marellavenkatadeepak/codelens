"""Discoverable credentials and short-lived WebAuthn challenges."""
from alembic import op
import sqlalchemy as sa

revision = "0005_passkeys"
down_revision = "0004_oauth_identities"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("passkeys"):
        op.create_table("passkeys",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("credential_id", sa.LargeBinary(), unique=True, nullable=False),
            sa.Column("public_key", sa.LargeBinary(), nullable=False),
            sa.Column("handle", sa.LargeBinary(), nullable=False),
            sa.Column("counter", sa.BigInteger(), nullable=False),
            sa.Column("label", sa.String(60), nullable=False),
            sa.Column("created", sa.BigInteger(), nullable=False),
            sa.Column("last_used", sa.BigInteger()))
        op.create_index("ix_passkeys_user_id", "passkeys", ["user_id"])
    if not inspector.has_table("passkey_challenges"):
        op.create_table("passkey_challenges",
            sa.Column("ticket", sa.String(64), primary_key=True),
            sa.Column("challenge", sa.LargeBinary(), nullable=False),
            sa.Column("expires", sa.BigInteger(), nullable=False),
            sa.Column("binding", sa.String(64)),
            sa.Column("handle", sa.LargeBinary()))
        op.create_index("ix_passkey_challenges_expires", "passkey_challenges", ["expires"])


def downgrade():
    op.drop_table("passkey_challenges")
    op.drop_table("passkeys")
