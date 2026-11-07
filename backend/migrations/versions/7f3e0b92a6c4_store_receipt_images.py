"""Store one private receipt image per expense."""

import sqlalchemy as sa
from alembic import op

revision = "7f3e0b92a6c4"
down_revision = "4c2a790be6d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "receipts",
        sa.Column("expense_id", sa.Uuid(), primary_key=True),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("mime_type", sa.String(16), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id", "expense_id"],
            ["expenses.group_id", "expenses.id"],
            name="fk_receipts_expense",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "mime_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="ck_receipts_mime",
        ),
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 10485760", name="ck_receipts_size"
        ),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM receipts) THEN
                RAISE EXCEPTION 'Cannot downgrade with stored receipts';
            END IF;
        END $$;
    """)
    op.drop_table("receipts")
