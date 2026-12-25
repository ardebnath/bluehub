"""Create account, persistent room, invitation, call, and audit tables."""

from alembic import op
from app.database import Base
from app import models  # noqa: F401

revision = "0001_bluehub_v2"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector_names = __import__("sqlalchemy").inspect(bind).get_table_names()
    if "rooms" in inspector_names:
        op.rename_table("rooms", "legacy_rooms_v1")
    # Old participant rows only represented process-local sockets and cannot
    # represent authenticated memberships after restart.
    inspector_names = __import__("sqlalchemy").inspect(bind).get_table_names()
    if "participants" in inspector_names:
        op.drop_table("participants")
    Base.metadata.create_all(bind=bind, checkfirst=True)
    if bind.dialect.name == "sqlite":
        op.execute("""CREATE TRIGGER room_member_capacity_insert
            BEFORE INSERT ON room_members
            WHEN (SELECT COUNT(*) FROM room_members WHERE room_id = NEW.room_id AND revoked_at IS NULL) >= 2
            BEGIN SELECT RAISE(ABORT, 'room capacity reached'); END""")
        op.execute("""CREATE TRIGGER room_member_capacity_update
            BEFORE UPDATE OF revoked_at, room_id ON room_members
            WHEN NEW.revoked_at IS NULL AND OLD.revoked_at IS NOT NULL
             AND (SELECT COUNT(*) FROM room_members WHERE room_id = NEW.room_id AND revoked_at IS NULL) >= 2
            BEGIN SELECT RAISE(ABORT, 'room capacity reached'); END""")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS room_member_capacity_insert")
        op.execute("DROP TRIGGER IF EXISTS room_member_capacity_update")
    for table_name in (
        "audit_events",
        "calls",
        "invitations",
        "room_members",
        "rooms",
        "sessions",
        "devices",
        "users",
    ):
        op.execute(f'DROP TABLE IF EXISTS "{table_name}"')
    if "legacy_rooms_v1" in __import__("sqlalchemy").inspect(bind).get_table_names():
        op.rename_table("legacy_rooms_v1", "rooms")
