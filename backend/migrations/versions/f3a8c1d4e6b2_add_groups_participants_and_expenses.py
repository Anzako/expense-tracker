"""Rename households to groups and add participants and expenses.

Revision ID: f3a8c1d4e6b2
Revises: c47dca04048e
Create Date: 2026-11-03 18:10:00.000000

Existing household rows are kept: the table is renamed, not dropped.
Downgrade deletes expenses, participants and categories, then restores
the households table. Do not downgrade a database that still needs those rows.

"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision: str = "f3a8c1d4e6b2"
down_revision: str | Sequence[str] | None = "c47dca04048e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# uuid5(UUID("8c2e4a1b-7d55-4e3a-9f10-6b0c2d4e5f60"), name)
CATEGORIES = (
    ("b8b6303a-5ea3-5568-8e52-5309eb11e758", "Zakupy spożywcze", 10),
    ("ce839744-f975-5789-9ce0-d51fd428fae1", "Dom i rachunki", 20),
    ("02245366-015b-54da-9a23-bc25e154a688", "Transport", 30),
    ("d9ef2e09-3842-508a-b68a-8c5cf760d0e2", "Przyjemności", 40),
    ("531116ce-a731-50fa-9502-0a6901a821dd", "Pozostałe", 50),
)


def upgrade() -> None:
    """Upgrade schema."""
    op.rename_table("households", "groups")
    op.execute("ALTER TABLE groups RENAME CONSTRAINT households_pkey TO groups_pkey")
    op.execute(
        "ALTER TABLE groups RENAME CONSTRAINT ck_households_name_not_blank "
        "TO ck_groups_name_not_blank"
    )
    op.add_column(
        "groups",
        sa.Column("kind", sa.Text(), server_default=sa.text("'home'"), nullable=False),
    )
    op.add_column(
        "groups",
        sa.Column(
            "currency",
            sa.String(length=3),
            server_default=sa.text("'PLN'"),
            nullable=False,
        ),
    )
    op.add_column(
        "groups",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column("groups", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.add_column(
        "groups",
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_check_constraint(
        "ck_groups_kind", "groups", "kind IN ('home', 'trip', 'other')"
    )
    op.create_check_constraint("ck_groups_currency_pln", "groups", "currency = 'PLN'")
    op.create_check_constraint("ck_groups_version_positive", "groups", "version >= 1")
    op.execute("UPDATE groups SET updated_at = created_at")

    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.CheckConstraint(
            "length(trim(name)) > 0", name="ck_categories_name_not_blank"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_categories_name"),
    )
    categories = sa.table(
        "categories",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("is_active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )
    op.bulk_insert(
        categories,
        [
            {
                "id": UUID(category_id),
                "name": name,
                "is_active": True,
                "sort_order": sort_order,
            }
            for category_id, name, sort_order in CATEGORIES
        ],
    )

    op.create_table(
        "group_participants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "length(trim(display_name)) > 0",
            name="ck_group_participants_display_name_not_blank",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_group_participants_group_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "id", name="uq_group_participants_group_id_id"),
    )
    op.create_index(
        "ix_group_participants_group_id", "group_participants", ["group_id"]
    )

    op.create_table(
        "expenses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("payer_participant_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=3),
            server_default=sa.text("'PLN'"),
            nullable=False,
        ),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint("total_minor > 0", name="ck_expenses_total_minor_positive"),
        sa.CheckConstraint("currency = 'PLN'", name="ck_expenses_currency_pln"),
        sa.CheckConstraint(
            "length(trim(title)) > 0", name="ck_expenses_title_not_blank"
        ),
        sa.CheckConstraint("version >= 1", name="ck_expenses_version_positive"),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_expenses_group_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["group_id", "payer_participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_expenses_payer_same_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_expenses_category_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "id", name="uq_expenses_group_id_id"),
    )
    op.create_index(
        "ix_expenses_group_purchase_date",
        "expenses",
        ["group_id", "purchase_date", "id"],
    )
    op.create_index(
        "ix_expenses_group_payer",
        "expenses",
        ["group_id", "payer_participant_id"],
    )
    op.create_index("ix_expenses_category_id", "expenses", ["category_id"])


def downgrade() -> None:
    """Downgrade schema. Expenses, participants and categories are deleted."""
    op.drop_index("ix_expenses_category_id", table_name="expenses")
    op.drop_index("ix_expenses_group_payer", table_name="expenses")
    op.drop_index("ix_expenses_group_purchase_date", table_name="expenses")
    op.drop_table("expenses")
    op.drop_index("ix_group_participants_group_id", table_name="group_participants")
    op.drop_table("group_participants")
    op.drop_table("categories")
    op.drop_constraint("ck_groups_version_positive", "groups", type_="check")
    op.drop_constraint("ck_groups_currency_pln", "groups", type_="check")
    op.drop_constraint("ck_groups_kind", "groups", type_="check")
    op.drop_column("groups", "version")
    op.drop_column("groups", "archived_at")
    op.drop_column("groups", "updated_at")
    op.drop_column("groups", "currency")
    op.drop_column("groups", "kind")
    op.execute(
        "ALTER TABLE groups RENAME CONSTRAINT ck_groups_name_not_blank "
        "TO ck_households_name_not_blank"
    )
    op.execute("ALTER TABLE groups RENAME CONSTRAINT groups_pkey TO households_pkey")
    op.rename_table("groups", "households")
