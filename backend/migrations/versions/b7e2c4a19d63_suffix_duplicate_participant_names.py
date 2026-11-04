"""Show duplicate participant names and stop the trigger overwriting keys.

Revision ID: b7e2c4a19d63
Revises: a91c4e7b2d58
Create Date: 2026-11-04 19:10:00.000000

Databases that already applied the first name-key migration may have later
active duplicates stored under a hidden key (the plain key, a newline, and
the id) while the visible name stayed the same. This revision gives those
rows a visible `` (2)`` / `` (3)`` suffix and the matching ``name_key``.

It also replaces the name function and the trigger. The trigger fills
``name_key`` only when it is null or blank. A fresh database already gets
that function from ``a91c4e7b2d58``; ``CREATE OR REPLACE`` keeps both paths
the same.

Downgrade leaves the suffixes and the corrected function in place. Removing
the suffix would hide the duplicates again.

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

revision: str = "b7e2c4a19d63"
down_revision: str | Sequence[str] | None = "a91c4e7b2d58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("LOCK TABLE group_participants IN SHARE ROW EXCLUSIVE MODE")
    op.execute(PARTICIPANT_NAME_KEY_FUNCTION_SQL)
    op.execute(FILL_NAME_KEY_FUNCTION_SQL)
    _suffix_hidden_duplicates()


def downgrade() -> None:
    """Keep suffixes and the corrected name function."""


def _suffix_hidden_duplicates() -> None:
    connection = op.get_bind()
    rows = (
        connection.execute(
            sa.text(
                """
                SELECT id, group_id, display_name, name_key, created_at, retired_at
                FROM group_participants
                """
            )
        )
        .mappings()
        .all()
    )
    hidden = [
        row
        for row in rows
        if row["retired_at"] is None and "\n" in (row["name_key"] or "")
    ]
    if not hidden:
        return
    taken: dict[object, set[str]] = {}
    for row in rows:
        if row["retired_at"] is not None or "\n" in (row["name_key"] or ""):
            continue
        taken.setdefault(row["group_id"], set()).add(row["name_key"])
    updates = []
    for row in sorted(hidden, key=lambda item: (item["created_at"], item["id"])):
        group_taken = taken.setdefault(row["group_id"], set())
        plain = participant_name_key(row["display_name"])
        if plain and plain not in group_taken:
            display_name, key = row["display_name"], plain
        else:
            display_name, key = distinct_active_name(row["display_name"], group_taken)
        group_taken.add(key)
        updates.append({"id": row["id"], "display_name": display_name, "name_key": key})
    connection.execute(
        sa.text(
            "UPDATE group_participants "
            "SET display_name = :display_name, name_key = :name_key "
            "WHERE id = :id"
        ),
        updates,
    )
