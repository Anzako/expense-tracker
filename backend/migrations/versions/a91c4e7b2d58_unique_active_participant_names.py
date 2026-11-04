"""Add a normalised name key for active participants.

Revision ID: a91c4e7b2d58
Revises: f3a8c1d4e6b2
Create Date: 2026-11-04 18:00:00.000000

Active participants in one group must have a unique name after normalisation
(trim, collapse internal whitespace, case-insensitive). ``name_key`` stores
that form. A partial unique index enforces it where ``retired_at IS NULL``.
Retired rows may share a key so a person can be added again later.

Existing rows are kept. Nobody is retired or deleted. Names that do not
collide are left unchanged. If several active rows in one group normalise to
the same key, the earliest (``created_at``, then ``id``) keeps its name. Each
later row stays active, keeps its expenses, and gets a visible suffix
`` (2)``, `` (3)``, and so on, so the people list can tell them apart.
The table is locked for the backfill so a concurrent write cannot leave a
null or a duplicate key. A display name that normalises to an empty key
(not expected: the name is already non-blank) is stored as ``id:<uuid>``.

The trigger fills ``name_key`` only when the insert omitted it. Application
writes set the key themselves.

Downgrade drops the key, the index, the check, and the trigger functions.
It does not undo a suffix added to a duplicate name and does not un-retire
anyone.

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from expense_tracker.names import (
    FILL_NAME_KEY_FUNCTION_SQL,
    PARTICIPANT_NAME_KEY_FUNCTION_SQL,
    distinct_active_name,
    participant_name_key,
)

revision: str = "a91c4e7b2d58"
down_revision: str | Sequence[str] | None = "f3a8c1d4e6b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("LOCK TABLE group_participants IN SHARE ROW EXCLUSIVE MODE")
    op.add_column(
        "group_participants",
        sa.Column("name_key", sa.String(length=160), nullable=True),
    )
    _assign_name_keys()
    op.alter_column("group_participants", "name_key", nullable=False)
    op.create_check_constraint(
        "ck_group_participants_name_key_not_blank",
        "group_participants",
        "length(name_key) > 0",
    )
    op.create_index(
        "uq_group_participants_active_name",
        "group_participants",
        ["group_id", "name_key"],
        unique=True,
        postgresql_where=sa.text("retired_at IS NULL"),
    )
    op.execute(PARTICIPANT_NAME_KEY_FUNCTION_SQL)
    op.execute(FILL_NAME_KEY_FUNCTION_SQL)
    op.execute(
        """
        CREATE TRIGGER group_participants_fill_name_key
        BEFORE INSERT OR UPDATE OF display_name, name_key
        ON group_participants
        FOR EACH ROW
        EXECUTE FUNCTION group_participants_fill_name_key()
        """
    )


def downgrade() -> None:
    """Remove the name key. Participant rows and retired_at stay as they are."""
    op.execute(
        "DROP TRIGGER IF EXISTS group_participants_fill_name_key ON group_participants"
    )
    op.execute("DROP FUNCTION IF EXISTS group_participants_fill_name_key()")
    op.drop_index(
        "uq_group_participants_active_name",
        table_name="group_participants",
    )
    op.drop_constraint(
        "ck_group_participants_name_key_not_blank",
        "group_participants",
        type_="check",
    )
    op.drop_column("group_participants", "name_key")
    op.execute("DROP FUNCTION IF EXISTS participant_name_key(text)")


def _assign_name_keys() -> None:
    connection = op.get_bind()
    rows = (
        connection.execute(
            sa.text(
                """
                SELECT id, group_id, display_name, created_at, retired_at
                FROM group_participants
                """
            )
        )
        .mappings()
        .all()
    )
    ordered = sorted(rows, key=lambda row: (row["created_at"], row["id"]))
    assigned: dict[object, tuple[str, str]] = {}
    taken: dict[object, set[str]] = {}
    for row in ordered:
        display_name = row["display_name"]
        if row["retired_at"] is None:
            group_taken = taken.setdefault(row["group_id"], set())
            key = participant_name_key(display_name)
            if not key:
                key = f"id:{row['id']}"
                group_taken.add(key)
            elif key in group_taken:
                display_name, key = distinct_active_name(display_name, group_taken)
                group_taken.add(key)
            else:
                group_taken.add(key)
        else:
            key = participant_name_key(display_name) or f"id:{row['id']}"
        assigned[row["id"]] = (display_name, key)
    if not assigned:
        return
    connection.execute(
        sa.text(
            "UPDATE group_participants "
            "SET display_name = :display_name, name_key = :name_key "
            "WHERE id = :id"
        ),
        [
            {
                "id": participant_id,
                "display_name": display_name,
                "name_key": key,
            }
            for participant_id, (display_name, key) in assigned.items()
        ],
    )
