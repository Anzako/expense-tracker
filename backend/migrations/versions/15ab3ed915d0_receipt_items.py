"""Store categorized receipt items and group preferences."""

import sqlalchemy as sa
from alembic import op

revision = "15ab3ed915d0"
down_revision = "7f3e0b92a6c4"
branch_labels = None
depends_on = None

CATEGORY_ID = "793829ef-ae89-45a1-83d7-d98f343afddf"


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column(
            "receipt_item_categories_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.create_table(
        "receipt_items",
        sa.Column(
            "expense_id",
            sa.Uuid(),
            sa.ForeignKey("receipts.expense_id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column(
            "category_id", sa.Uuid(), sa.ForeignKey("categories.id"), nullable=False
        ),
        sa.CheckConstraint("position >= 0", name="ck_receipt_items_position"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_receipt_items_name"),
        sa.CheckConstraint("amount_minor >= 0", name="ck_receipt_items_amount"),
    )
    op.execute(f"""
        INSERT INTO categories (id, name, sort_order)
        VALUES ('{CATEGORY_ID}', 'Higiena i kosmetyki', 25)
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM receipt_items) OR
               EXISTS (SELECT 1 FROM expenses WHERE category_id = '{CATEGORY_ID}') OR
               EXISTS (SELECT 1 FROM groups WHERE NOT receipt_item_categories_enabled) THEN
                RAISE EXCEPTION 'Cannot downgrade with stored receipt categorization data';
            END IF;
        END $$;
    """)
    op.drop_table("receipt_items")
    op.execute(f"DELETE FROM categories WHERE id = '{CATEGORY_ID}'")
    op.drop_column("groups", "receipt_item_categories_enabled")
