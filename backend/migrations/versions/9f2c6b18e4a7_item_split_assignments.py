"""Store which people share each receipt item.

Revision ID: 9f2c6b18e4a7
Revises: 15ab3ed915d0

Existing expenses stay on equal split. Downgrade refuses to run while any
item split or assignment is stored, so it does not delete that data.
"""

import sqlalchemy as sa
from alembic import op

revision = "9f2c6b18e4a7"
down_revision = "15ab3ed915d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_expenses_split_mode", "expenses", type_="check")
    op.create_check_constraint(
        "ck_expenses_split_mode",
        "expenses",
        "split_mode IN ('equal', 'items')",
    )
    op.create_table(
        "receipt_item_assignments",
        sa.Column("expense_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["expense_id", "position"],
            ["receipt_items.expense_id", "receipt_items.position"],
            name="fk_receipt_item_assignments_item",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["expense_id", "participant_id"],
            ["expense_participants.expense_id", "expense_participants.participant_id"],
            name="fk_receipt_item_assignments_participant",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "expense_id",
            "position",
            "participant_id",
            name="pk_receipt_item_assignments",
        ),
    )
    op.create_index(
        "ix_receipt_item_assignments_participant",
        "receipt_item_assignments",
        ["expense_id", "participant_id"],
    )


def downgrade() -> None:
    op.execute("LOCK TABLE expenses IN ACCESS EXCLUSIVE MODE")
    op.execute("LOCK TABLE receipt_item_assignments IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF to_regclass('public.receipt_item_assignments') IS NOT NULL AND (
                EXISTS (SELECT 1 FROM receipt_item_assignments) OR
                EXISTS (SELECT 1 FROM expenses WHERE split_mode <> 'equal')
            ) THEN
                RAISE EXCEPTION 'Cannot downgrade while item splits are stored';
            END IF;
        END $$;
    """)
    op.drop_index(
        "ix_receipt_item_assignments_participant",
        table_name="receipt_item_assignments",
    )
    op.drop_table("receipt_item_assignments")
    op.drop_constraint("ck_expenses_split_mode", "expenses", type_="check")
    op.create_check_constraint(
        "ck_expenses_split_mode", "expenses", "split_mode = 'equal'"
    )
