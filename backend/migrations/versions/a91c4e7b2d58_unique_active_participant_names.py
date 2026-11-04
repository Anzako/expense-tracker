"""Add a normalised name key for active participants.

Revision ID: a91c4e7b2d58
Revises: f3a8c1d4e6b2
Create Date: 2026-11-04 18:00:00.000000

Active participants in one group must have a unique name after normalisation
(trim, collapse internal whitespace, case-insensitive). ``name_key`` stores
that form. A partial unique index enforces it where ``retired_at IS NULL``.
Retired rows may share a key so a person can be added again later.

Existing rows are kept. Display names are not rewritten and nobody is retired
or deleted. If several active rows in one group normalise to the same key,
the earliest (``created_at``, then ``id``) keeps the plain key. Each later
row keeps its display name and expenses, and receives ``name_key`` equal to
the plain key, a newline, and its id. That key cannot be produced by
normalising a typed name, so new writes still collide with the earliest row
instead of creating another duplicate. A display name that normalises to an
empty key (not expected: the name is already non-blank) is stored as
``id:<uuid>`` so the row still loads.

Downgrade drops the key, the index, the check, and the trigger functions.
It does not restore anything else and does not un-retire participants.

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from expense_tracker.names import participant_name_key

revision: str = "a91c4e7b2d58"
down_revision: str | Sequence[str] | None = "f3a8c1d4e6b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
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
    op.execute(
        """
        CREATE FUNCTION participant_name_key(raw text)
        RETURNS text
        LANGUAGE sql
        IMMUTABLE
        PARALLEL SAFE
        AS $$
            SELECT lower(
                regexp_replace(
                    regexp_replace(
                        coalesce(raw, ''),
                        '^[[:space:]]+|[[:space:]]+$',
                        '',
                        'g'
                    ),
                    '[[:space:]]+',
                    ' ',
                    'g'
                )
            );
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION group_participants_fill_name_key()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.name_key IS NULL OR btrim(NEW.name_key) = '' THEN
                    NEW.name_key := participant_name_key(NEW.display_name);
                END IF;
            ELSIF NEW.display_name IS DISTINCT FROM OLD.display_name
                  AND NEW.name_key IS NOT DISTINCT FROM OLD.name_key THEN
                NEW.name_key := participant_name_key(NEW.display_name);
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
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
    assigned: dict[object, str] = {}
    seen_active: set[tuple[object, str]] = set()
    for row in ordered:
        key = participant_name_key(row["display_name"]) or f"id:{row['id']}"
        if row["retired_at"] is None:
            slot = (row["group_id"], key)
            if slot in seen_active:
                key = f"{key}\n{row['id']}"
            else:
                seen_active.add(slot)
        assigned[row["id"]] = key
    if not assigned:
        return
    connection.execute(
        sa.text("UPDATE group_participants SET name_key = :name_key WHERE id = :id"),
        [
            {"id": participant_id, "name_key": key}
            for participant_id, key in assigned.items()
        ],
    )
