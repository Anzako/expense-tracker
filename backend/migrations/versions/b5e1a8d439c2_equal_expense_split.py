"""Persist equal expense shares and preserve old expenses as payer-only.

Revision ID: b5e1a8d439c2
Revises: c1d8e4a7b903
"""

import sqlalchemy as sa
from alembic import op

revision = "b5e1a8d439c2"
down_revision = "c1d8e4a7b903"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "expenses",
        sa.Column("split_mode", sa.Text(), nullable=False, server_default="equal"),
    )
    op.create_check_constraint(
        "ck_expenses_split_mode", "expenses", "split_mode = 'equal'"
    )
    op.create_table(
        "expense_participants",
        sa.Column("expense_id", sa.Uuid(), primary_key=True),
        sa.Column("participant_id", sa.Uuid(), primary_key=True),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("allocation_order", sa.Integer(), nullable=False),
        sa.Column("name_snapshot", sa.String(100)),
        sa.ForeignKeyConstraint(
            ["group_id", "expense_id"],
            ["expenses.group_id", "expenses.id"],
            name="fk_expense_participants_expense",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["group_id", "participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_expense_participants_same_group",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "expense_id", "allocation_order", name="uq_expense_participants_order"
        ),
        sa.CheckConstraint(
            "allocation_order >= 0", name="ck_expense_participants_order"
        ),
    )
    op.create_table(
        "equal_shares",
        sa.Column("expense_id", sa.Uuid(), primary_key=True),
        sa.Column("participant_id", sa.Uuid(), primary_key=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["expense_id", "participant_id"],
            ["expense_participants.expense_id", "expense_participants.participant_id"],
            name="fk_equal_shares_expense_participant",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "amount_minor >= 0", name="ck_equal_shares_amount_nonnegative"
        ),
    )
    op.execute("""
        INSERT INTO expense_participants
            (expense_id, participant_id, group_id, allocation_order, name_snapshot)
        SELECT e.id, e.payer_participant_id, e.group_id, 0, p.display_name
        FROM expenses e
        JOIN group_participants p ON p.id = e.payer_participant_id AND p.group_id = e.group_id
    """)
    op.execute("""
        INSERT INTO equal_shares (expense_id, participant_id, amount_minor)
        SELECT id, payer_participant_id, total_minor FROM expenses
    """)


def downgrade() -> None:
    op.drop_table("equal_shares")
    op.drop_table("expense_participants")
    op.drop_constraint("ck_expenses_split_mode", "expenses", type_="check")
    op.drop_column("expenses", "split_mode")
