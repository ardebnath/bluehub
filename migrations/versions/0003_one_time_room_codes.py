"""Add one-time five-digit room join codes."""

from alembic import op
import sqlalchemy as sa

revision = "0003_one_time_room_codes"
down_revision = "0002_room_id_requests"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "room_join_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "room_id",
            sa.String(20),
            sa.ForeignKey("rooms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_room_join_codes_room_id", "room_join_codes", ["room_id"])


def downgrade():
    op.drop_index("ix_room_join_codes_room_id", table_name="room_join_codes")
    op.drop_table("room_join_codes")
