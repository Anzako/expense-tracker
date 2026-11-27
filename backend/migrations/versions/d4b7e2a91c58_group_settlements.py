"""Record group repayments without changing existing rows.

Revision ID: d4b7e2a91c58
Revises: 9f2c6b18e4a7

Creates an empty ``settlements`` table. Upgrade does not update or delete
existing groups, expenses, or memberships. Downgrade refuses to run while any
settlement is stored, so it does not delete that history.
"""

import sqlalchemy as sa
from alembic import op

revision = "d4b7e2a91c58"
down_revision = "9f2c6b18e4a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "settlements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("payer_user_id", sa.Uuid(), nullable=False),
        sa.Column("receiver_user_id", sa.Uuid(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("settled_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("canceled_by_user_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("amount_minor > 0", name="ck_settlements_amount_positive"),
        sa.CheckConstraint(
            "payer_user_id <> receiver_user_id",
            name="ck_settlements_distinct_parties",
        ),
        sa.CheckConstraint(
            "note IS NULL OR (length(btrim(note)) > 0 AND length(note) <= 200)",
            name="ck_settlements_note",
        ),
        sa.CheckConstraint(
            "(canceled_at IS NULL AND canceled_by_user_id IS NULL) OR "
            "(canceled_at IS NOT NULL AND canceled_by_user_id IS NOT NULL)",
            name="ck_settlements_cancel_state",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_settlements_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["group_id", "payer_user_id"],
            ["group_memberships.group_id", "group_memberships.user_id"],
            name="fk_settlements_payer_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["group_id", "receiver_user_id"],
            ["group_memberships.group_id", "group_memberships.user_id"],
            name="fk_settlements_receiver_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_settlements_creator",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["canceled_by_user_id"],
            ["users.id"],
            name="fk_settlements_canceler",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_settlements"),
    )
    op.create_index(
        "ix_settlements_group_created",
        "settlements",
        ["group_id", "created_at", "id"],
    )
    op.create_index(
        "ix_settlements_payer_user",
        "settlements",
        ["payer_user_id"],
    )
    op.create_index(
        "ix_settlements_receiver_user",
        "settlements",
        ["receiver_user_id"],
    )


def downgrade() -> None:
    op.execute("LOCK TABLE settlements IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM settlements) THEN
                RAISE EXCEPTION 'Cannot downgrade while settlements are stored';
            END IF;
        END $$;
    """)
    op.drop_index("ix_settlements_receiver_user", table_name="settlements")
    op.drop_index("ix_settlements_payer_user", table_name="settlements")
    op.drop_index("ix_settlements_group_created", table_name="settlements")
    op.drop_table("settlements")
