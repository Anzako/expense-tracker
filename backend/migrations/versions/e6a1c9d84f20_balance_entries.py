"""Rename settlements to balance entries and point both sides at participants.

Revision ID: e6a1c9d84f20
Revises: d4b7e2a91c58

Existing rows become ``kind = 'settlement'``. Each account is mapped to the
participant linked by ``group_memberships`` in the same group. Upgrade stops
if a side has no such participant, and does not delete groups or expenses.
Downgrade stops when a row is a debt or a side has no account, so those rows
are not dropped or rewritten.
"""

import sqlalchemy as sa
from alembic import op

revision = "e6a1c9d84f20"
down_revision = "d4b7e2a91c58"
branch_labels = None
depends_on = None

_UNMAPPED_UPGRADE = """
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM settlements
        WHERE from_participant_id IS NULL
           OR to_participant_id IS NULL
           OR kind IS DISTINCT FROM 'settlement'
    ) THEN
        RAISE EXCEPTION
            'Cannot migrate a settlement without a participant for each account in the group';
    END IF;
END $$;
"""

_UNMAPPED_DOWNGRADE = """
DO $$ BEGIN
    IF EXISTS (
        SELECT 1
        FROM balance_entries AS entry
        WHERE entry.kind IS DISTINCT FROM 'settlement'
           OR NOT EXISTS (
                SELECT 1 FROM group_memberships AS membership
                WHERE membership.group_id = entry.group_id
                  AND membership.participant_id = entry.from_participant_id
           )
           OR NOT EXISTS (
                SELECT 1 FROM group_memberships AS membership
                WHERE membership.group_id = entry.group_id
                  AND membership.participant_id = entry.to_participant_id
           )
    ) THEN
        RAISE EXCEPTION
            'Cannot downgrade balance entries that are debts or have a party without an account';
    END IF;
END $$;
"""

_UNMAPPED_USERS = """
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM balance_entries
        WHERE payer_user_id IS NULL
           OR receiver_user_id IS NULL
           OR kind IS DISTINCT FROM 'settlement'
    ) THEN
        RAISE EXCEPTION
            'Cannot downgrade balance entries that are debts or have a party without an account';
    END IF;
END $$;
"""


def _rename_constraint(table: str, old: str, new: str) -> None:
    op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {old} TO {new}")


def _rename_index(old: str, new: str) -> None:
    op.execute(f"ALTER INDEX {old} RENAME TO {new}")


def upgrade() -> None:
    op.execute("LOCK TABLE settlements IN ACCESS EXCLUSIVE MODE")
    op.execute("LOCK TABLE group_memberships IN SHARE MODE")
    op.add_column("settlements", sa.Column("kind", sa.Text(), nullable=True))
    op.execute("UPDATE settlements SET kind = 'settlement' WHERE kind IS NULL")
    op.alter_column("settlements", "kind", nullable=False)
    op.add_column(
        "settlements", sa.Column("from_participant_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "settlements", sa.Column("to_participant_id", sa.Uuid(), nullable=True)
    )
    op.execute("""
        UPDATE settlements AS entry
        SET from_participant_id = membership.participant_id
        FROM group_memberships AS membership
        WHERE membership.group_id = entry.group_id
          AND membership.user_id = entry.payer_user_id
          AND entry.from_participant_id IS NULL
    """)
    op.execute("""
        UPDATE settlements AS entry
        SET to_participant_id = membership.participant_id
        FROM group_memberships AS membership
        WHERE membership.group_id = entry.group_id
          AND membership.user_id = entry.receiver_user_id
          AND entry.to_participant_id IS NULL
    """)
    op.execute(_UNMAPPED_UPGRADE)
    op.alter_column("settlements", "from_participant_id", nullable=False)
    op.alter_column("settlements", "to_participant_id", nullable=False)
    op.drop_constraint("fk_settlements_payer_member", "settlements", type_="foreignkey")
    op.drop_constraint(
        "fk_settlements_receiver_member", "settlements", type_="foreignkey"
    )
    op.drop_index("ix_settlements_payer_user", table_name="settlements")
    op.drop_index("ix_settlements_receiver_user", table_name="settlements")
    op.drop_constraint("ck_settlements_distinct_parties", "settlements", type_="check")
    op.drop_column("settlements", "payer_user_id")
    op.drop_column("settlements", "receiver_user_id")
    op.rename_table("settlements", "balance_entries")
    _rename_constraint("balance_entries", "pk_settlements", "pk_balance_entries")
    _rename_constraint(
        "balance_entries",
        "ck_settlements_amount_positive",
        "ck_balance_entries_amount_positive",
    )
    _rename_constraint(
        "balance_entries", "ck_settlements_note", "ck_balance_entries_note"
    )
    _rename_constraint(
        "balance_entries",
        "ck_settlements_cancel_state",
        "ck_balance_entries_cancel_state",
    )
    _rename_constraint(
        "balance_entries", "fk_settlements_group", "fk_balance_entries_group"
    )
    _rename_constraint(
        "balance_entries", "fk_settlements_creator", "fk_balance_entries_creator"
    )
    _rename_constraint(
        "balance_entries", "fk_settlements_canceler", "fk_balance_entries_canceler"
    )
    _rename_index("ix_settlements_group_created", "ix_balance_entries_group_created")
    op.create_check_constraint(
        "ck_balance_entries_kind",
        "balance_entries",
        "kind IN ('debt', 'settlement')",
    )
    op.create_check_constraint(
        "ck_balance_entries_distinct_parties",
        "balance_entries",
        "from_participant_id <> to_participant_id",
    )
    op.create_foreign_key(
        "fk_balance_entries_from_participant",
        "balance_entries",
        "group_participants",
        ["group_id", "from_participant_id"],
        ["group_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_balance_entries_to_participant",
        "balance_entries",
        "group_participants",
        ["group_id", "to_participant_id"],
        ["group_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_balance_entries_from_participant",
        "balance_entries",
        ["from_participant_id"],
    )
    op.create_index(
        "ix_balance_entries_to_participant",
        "balance_entries",
        ["to_participant_id"],
    )


def downgrade() -> None:
    op.execute("LOCK TABLE balance_entries IN ACCESS EXCLUSIVE MODE")
    op.execute("LOCK TABLE group_memberships IN SHARE MODE")
    op.execute(_UNMAPPED_DOWNGRADE)
    op.add_column(
        "balance_entries", sa.Column("payer_user_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "balance_entries", sa.Column("receiver_user_id", sa.Uuid(), nullable=True)
    )
    op.execute("""
        UPDATE balance_entries AS entry
        SET payer_user_id = membership.user_id
        FROM group_memberships AS membership
        WHERE membership.group_id = entry.group_id
          AND membership.participant_id = entry.from_participant_id
          AND entry.payer_user_id IS NULL
    """)
    op.execute("""
        UPDATE balance_entries AS entry
        SET receiver_user_id = membership.user_id
        FROM group_memberships AS membership
        WHERE membership.group_id = entry.group_id
          AND membership.participant_id = entry.to_participant_id
          AND entry.receiver_user_id IS NULL
    """)
    op.execute(_UNMAPPED_USERS)
    op.alter_column("balance_entries", "payer_user_id", nullable=False)
    op.alter_column("balance_entries", "receiver_user_id", nullable=False)
    op.drop_constraint(
        "fk_balance_entries_from_participant",
        "balance_entries",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_balance_entries_to_participant",
        "balance_entries",
        type_="foreignkey",
    )
    op.drop_index("ix_balance_entries_from_participant", table_name="balance_entries")
    op.drop_index("ix_balance_entries_to_participant", table_name="balance_entries")
    op.drop_constraint(
        "ck_balance_entries_distinct_parties", "balance_entries", type_="check"
    )
    op.drop_constraint("ck_balance_entries_kind", "balance_entries", type_="check")
    op.drop_column("balance_entries", "from_participant_id")
    op.drop_column("balance_entries", "to_participant_id")
    op.drop_column("balance_entries", "kind")
    op.create_foreign_key(
        "fk_settlements_payer_member",
        "balance_entries",
        "group_memberships",
        ["group_id", "payer_user_id"],
        ["group_id", "user_id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_settlements_receiver_member",
        "balance_entries",
        "group_memberships",
        ["group_id", "receiver_user_id"],
        ["group_id", "user_id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_settlements_distinct_parties",
        "balance_entries",
        "payer_user_id <> receiver_user_id",
    )
    op.create_index("ix_settlements_payer_user", "balance_entries", ["payer_user_id"])
    op.create_index(
        "ix_settlements_receiver_user", "balance_entries", ["receiver_user_id"]
    )
    op.rename_table("balance_entries", "settlements")
    _rename_constraint("settlements", "pk_balance_entries", "pk_settlements")
    _rename_constraint(
        "settlements",
        "ck_balance_entries_amount_positive",
        "ck_settlements_amount_positive",
    )
    _rename_constraint("settlements", "ck_balance_entries_note", "ck_settlements_note")
    _rename_constraint(
        "settlements",
        "ck_balance_entries_cancel_state",
        "ck_settlements_cancel_state",
    )
    _rename_constraint(
        "settlements", "fk_balance_entries_group", "fk_settlements_group"
    )
    _rename_constraint(
        "settlements", "fk_balance_entries_creator", "fk_settlements_creator"
    )
    _rename_constraint(
        "settlements", "fk_balance_entries_canceler", "fk_settlements_canceler"
    )
    _rename_index("ix_balance_entries_group_created", "ix_settlements_group_created")
