"""Add accounts memberships and expense voiding

Revision ID: 4c2a790be6d1
Revises: b5e1a8d439c2
Create Date: 2026-11-06 12:12:11.294926

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4c2a790be6d1"
down_revision: str | Sequence[str] | None = "b5e1a8d439c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "users",
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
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
        sa.CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        sa.CheckConstraint(
            "length(btrim(display_name)) > 0", name="ck_users_display_name"
        ),
        sa.CheckConstraint(
            "length(btrim(password_hash)) > 0", name="ck_users_password_hash"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "token_hash ~ '^[a-f0-9]{64}$'", name="ck_auth_sessions_token_hash"
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_auth_sessions_expiry"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_auth_sessions_user", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_index(
        "ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"], unique=False
    )
    op.create_index(
        "ix_auth_sessions_user_id", "auth_sessions", ["user_id"], unique=False
    )
    op.create_table(
        "group_memberships",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "is_owner", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "status", sa.Text(), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'left', 'revoked')", name="ck_memberships_status"
        ),
        sa.ForeignKeyConstraint(
            ["group_id", "participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_memberships_participant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_memberships_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_memberships_user", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_memberships_group_user"),
        sa.UniqueConstraint("participant_id", name="uq_memberships_participant"),
    )
    op.create_index(
        "ix_memberships_user_id", "group_memberships", ["user_id"], unique=False
    )
    op.create_index(
        "uq_memberships_active_owner",
        "group_memberships",
        ["group_id"],
        unique=True,
        postgresql_where=sa.text("is_owner AND status = 'active'"),
    )
    op.add_column("expenses", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.add_column(
        "expenses",
        sa.Column(
            "status", sa.Text(), server_default=sa.text("'confirmed'"), nullable=False
        ),
    )
    op.add_column(
        "expenses", sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("expenses", sa.Column("voided_by_user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_expenses_creator",
        "expenses",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_expenses_voider",
        "expenses",
        "users",
        ["voided_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column(
        "group_participants",
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_check_constraint(
        "ck_group_participants_version_positive", "group_participants", "version >= 1"
    )
    op.add_column("groups", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_groups_creator",
        "groups",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_expenses_void_state",
        "expenses",
        "(status = 'confirmed' AND voided_at IS NULL AND voided_by_user_id IS NULL) OR "
        "(status = 'voided' AND voided_at IS NOT NULL AND voided_by_user_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM expenses WHERE status = 'voided') THEN
                RAISE EXCEPTION 'Cannot downgrade with voided expenses';
            END IF;
        END $$;
    """)
    op.drop_constraint("ck_expenses_void_state", "expenses", type_="check")
    op.drop_constraint(
        "ck_group_participants_version_positive", "group_participants", type_="check"
    )
    op.drop_column("group_participants", "version")
    op.drop_constraint("fk_groups_creator", "groups", type_="foreignkey")
    op.drop_column("groups", "created_by_user_id")
    op.drop_constraint("fk_expenses_voider", "expenses", type_="foreignkey")
    op.drop_constraint("fk_expenses_creator", "expenses", type_="foreignkey")
    op.drop_column("expenses", "voided_by_user_id")
    op.drop_column("expenses", "voided_at")
    op.drop_column("expenses", "status")
    op.drop_column("expenses", "created_by_user_id")
    op.drop_index(
        "uq_memberships_active_owner",
        table_name="group_memberships",
        postgresql_where=sa.text("is_owner AND status = 'active'"),
    )
    op.drop_index("ix_memberships_user_id", table_name="group_memberships")
    op.drop_table("group_memberships")
    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_expires_at", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_table("users")
