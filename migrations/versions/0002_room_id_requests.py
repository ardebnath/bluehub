"""Allow authenticated users to request membership by room ID."""

from alembic import op
import sqlalchemy as sa

revision = "0002_room_id_requests"
down_revision = "0001_bluehub_v2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "room_join_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "room_id",
            sa.String(20),
            sa.ForeignKey("rooms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("room_id", "user_id", name="uq_room_join_request_user"),
    )
    op.create_index(
        "ix_room_join_requests_status", "room_join_requests", ["room_id", "status"]
    )


def downgrade():
    op.drop_index("ix_room_join_requests_status", table_name="room_join_requests")
    op.drop_table("room_join_requests")
