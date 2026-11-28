from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.orm import Mapped, column_property, foreign, mapped_column, relationship

from expense_tracker.database import Base


class IdentityMixin:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


class CreatedMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class UpdatedMixin:
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class User(IdentityMixin, CreatedMixin, UpdatedMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        CheckConstraint(
            "length(btrim(display_name)) > 0", name="ck_users_display_name"
        ),
        CheckConstraint(
            "length(btrim(password_hash)) > 0", name="ck_users_password_hash"
        ),
    )

    email: Mapped[str] = mapped_column(String(254))
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(512))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class AuthSession(IdentityMixin, CreatedMixin, Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
        CheckConstraint(
            "token_hash ~ '^[a-f0-9]{64}$'", name="ck_auth_sessions_token_hash"
        ),
        CheckConstraint("expires_at > created_at", name="ck_auth_sessions_expiry"),
        Index("ix_auth_sessions_user_id", "user_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT", name="fk_auth_sessions_user")
    )
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Group(Base):
    """A household or trip. Replaces the original ``households`` table."""

    receipt_item_categories_enabled: Mapped[bool] = mapped_column(
        server_default=text("true")
    )

    __tablename__ = "groups"
    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_groups_name_not_blank",
        ),
        CheckConstraint(
            "kind IN ('home', 'personal', 'trip', 'other')",
            name="ck_groups_kind",
        ),
        CheckConstraint("currency = 'PLN'", name="ck_groups_currency_pln"),
        CheckConstraint(
            "monthly_budget_minor IS NULL OR monthly_budget_minor > 0",
            name="ck_groups_monthly_budget_positive",
        ),
        CheckConstraint("version >= 1", name="ck_groups_version_positive"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
        server_default=text("'home'"),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_groups_creator", ondelete="RESTRICT")
    )
    monthly_budget_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        server_default=text("'PLN'"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )


class GroupParticipant(Base):
    """A person in a group's settlement, with or without an account."""

    __tablename__ = "group_participants"
    __table_args__ = (
        UniqueConstraint("group_id", "id", name="uq_group_participants_group_id_id"),
        CheckConstraint(
            "length(trim(display_name)) > 0",
            name="ck_group_participants_display_name_not_blank",
        ),
        CheckConstraint(
            "length(name_key) > 0",
            name="ck_group_participants_name_key_not_blank",
        ),
        ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_group_participants_group_id",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="ck_group_participants_version_positive"),
        Index("ix_group_participants_group_id", "group_id"),
        Index(
            "uq_group_participants_active_name",
            "group_id",
            "name_key",
            unique=True,
            postgresql_where=text("retired_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    group_id: Mapped[UUID] = mapped_column(nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    name_key: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("name", name="uq_categories_name"),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_categories_name_not_blank",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["group_id", "expense_id"],
            ["expenses.group_id", "expenses.id"],
            name="fk_receipts_expense",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "mime_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="ck_receipts_mime",
        ),
        CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 10485760", name="ck_receipts_size"
        ),
    )

    expense_id: Mapped[UUID] = mapped_column(primary_key=True)
    group_id: Mapped[UUID] = mapped_column()
    mime_type: Mapped[str] = mapped_column(String(16))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class ReceiptItem(Base):
    __tablename__ = "receipt_items"
    __table_args__ = (
        CheckConstraint("position >= 0", name="ck_receipt_items_position"),
        CheckConstraint("length(trim(name)) > 0", name="ck_receipt_items_name"),
        CheckConstraint("amount_minor >= 0", name="ck_receipt_items_amount"),
    )

    expense_id: Mapped[UUID] = mapped_column(
        ForeignKey("receipts.expense_id", ondelete="RESTRICT"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    category_id: Mapped[UUID] = mapped_column(ForeignKey("categories.id"))
    category: Mapped[Category] = relationship()


class ReceiptItemAssignment(Base):
    """People who share one receipt item. The final grosze live in equal_shares."""

    __tablename__ = "receipt_item_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["expense_id", "position"],
            ["receipt_items.expense_id", "receipt_items.position"],
            name="fk_receipt_item_assignments_item",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["expense_id", "participant_id"],
            [
                "expense_participants.expense_id",
                "expense_participants.participant_id",
            ],
            name="fk_receipt_item_assignments_participant",
            ondelete="CASCADE",
        ),
        Index(
            "ix_receipt_item_assignments_participant",
            "expense_id",
            "participant_id",
        ),
    )

    expense_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    participant_id: Mapped[UUID] = mapped_column(primary_key=True)


class Expense(Base):
    receipt_items: Mapped[list[ReceiptItem]] = relationship(
        primaryjoin=lambda: Expense.id == foreign(ReceiptItem.expense_id),
        order_by=ReceiptItem.position,
        viewonly=True,
    )
    item_assignments: Mapped[list[ReceiptItemAssignment]] = relationship(
        primaryjoin=lambda: Expense.id == foreign(ReceiptItemAssignment.expense_id),
        order_by=ReceiptItemAssignment.position,
        viewonly=True,
    )

    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("group_id", "id", name="uq_expenses_group_id_id"),
        CheckConstraint("total_minor > 0", name="ck_expenses_total_minor_positive"),
        CheckConstraint("currency = 'PLN'", name="ck_expenses_currency_pln"),
        CheckConstraint("length(trim(title)) > 0", name="ck_expenses_title_not_blank"),
        CheckConstraint("version >= 1", name="ck_expenses_version_positive"),
        CheckConstraint(
            "(status = 'confirmed' AND voided_at IS NULL AND voided_by_user_id IS NULL) OR "
            "(status = 'voided' AND voided_at IS NOT NULL AND voided_by_user_id IS NOT NULL)",
            name="ck_expenses_void_state",
        ),
        CheckConstraint(
            "split_mode IN ('equal', 'items')", name="ck_expenses_split_mode"
        ),
        ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_expenses_group_id",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["group_id", "payer_participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_expenses_payer_same_group",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_expenses_category_id",
            ondelete="RESTRICT",
        ),
        Index("ix_expenses_group_purchase_date", "group_id", "purchase_date", "id"),
        Index("ix_expenses_group_payer", "group_id", "payer_participant_id"),
        Index("ix_expenses_category_id", "category_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    group_id: Mapped[UUID] = mapped_column(nullable=False)
    payer_participant_id: Mapped[UUID] = mapped_column(nullable=False)
    category_id: Mapped[UUID] = mapped_column(nullable=False)
    has_receipt: Mapped[bool] = column_property(
        select(Receipt.expense_id)
        .where(Receipt.expense_id == id)
        .correlate_except(Receipt)
        .exists()
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        server_default=text("'PLN'"),
    )
    total_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    split_mode: Mapped[str] = mapped_column(Text, server_default=text("'equal'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )

    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_expenses_creator", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(Text, server_default=text("'confirmed'"))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", name="fk_expenses_voider", ondelete="RESTRICT")
    )

    category: Mapped[Category] = relationship(
        primaryjoin="Expense.category_id == Category.id",
        foreign_keys=[category_id],
    )
    payer: Mapped[GroupParticipant] = relationship(
        primaryjoin="Expense.payer_participant_id == GroupParticipant.id",
        foreign_keys=[payer_participant_id],
    )

    participants: Mapped[list["ExpenseParticipant"]] = relationship(
        order_by="ExpenseParticipant.allocation_order", passive_deletes="all"
    )


class ExpenseParticipant(Base):
    __tablename__ = "expense_participants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["group_id", "expense_id"],
            ["expenses.group_id", "expenses.id"],
            name="fk_expense_participants_expense",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["group_id", "participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_expense_participants_same_group",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "expense_id", "allocation_order", name="uq_expense_participants_order"
        ),
        CheckConstraint("allocation_order >= 0", name="ck_expense_participants_order"),
    )

    expense_id: Mapped[UUID] = mapped_column(primary_key=True)
    participant_id: Mapped[UUID] = mapped_column(primary_key=True)
    group_id: Mapped[UUID] = mapped_column()
    allocation_order: Mapped[int] = mapped_column()
    name_snapshot: Mapped[str | None] = mapped_column(String(100))
    share: Mapped["EqualShare"] = relationship(passive_deletes="all")


class EqualShare(Base):
    """Final per-person cost in grosze for both equal and item splits."""

    __tablename__ = "equal_shares"
    __table_args__ = (
        ForeignKeyConstraint(
            ["expense_id", "participant_id"],
            ["expense_participants.expense_id", "expense_participants.participant_id"],
            name="fk_equal_shares_expense_participant",
            ondelete="CASCADE",
        ),
        CheckConstraint("amount_minor >= 0", name="ck_equal_shares_amount_nonnegative"),
    )

    expense_id: Mapped[UUID] = mapped_column(primary_key=True)
    participant_id: Mapped[UUID] = mapped_column(primary_key=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)


class GroupMembership(IdentityMixin, Base):
    __tablename__ = "group_memberships"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_memberships_group_user"),
        UniqueConstraint("participant_id", name="uq_memberships_participant"),
        ForeignKeyConstraint(
            ["group_id", "participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_memberships_participant",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('active', 'left', 'revoked')", name="ck_memberships_status"
        ),
        Index("ix_memberships_user_id", "user_id"),
        Index(
            "uq_memberships_active_owner",
            "group_id",
            unique=True,
            postgresql_where=text("is_owner AND status = 'active'"),
        ),
    )

    group_id: Mapped[UUID] = mapped_column(
        ForeignKey("groups.id", name="fk_memberships_group", ondelete="RESTRICT")
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", name="fk_memberships_user", ondelete="RESTRICT")
    )
    participant_id: Mapped[UUID] = mapped_column()
    is_owner: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BalanceEntry(IdentityMixin, CreatedMixin, Base):
    """A debt or a repayment between two participants. Cancellation keeps the row."""

    __tablename__ = "balance_entries"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_balance_entries_amount_positive"),
        CheckConstraint(
            "kind IN ('debt', 'settlement')",
            name="ck_balance_entries_kind",
        ),
        CheckConstraint(
            "from_participant_id <> to_participant_id",
            name="ck_balance_entries_distinct_parties",
        ),
        CheckConstraint(
            "note IS NULL OR (length(btrim(note)) > 0 AND length(note) <= 200)",
            name="ck_balance_entries_note",
        ),
        CheckConstraint(
            "(canceled_at IS NULL AND canceled_by_user_id IS NULL) OR "
            "(canceled_at IS NOT NULL AND canceled_by_user_id IS NOT NULL)",
            name="ck_balance_entries_cancel_state",
        ),
        ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_balance_entries_group",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["group_id", "from_participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_balance_entries_from_participant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["group_id", "to_participant_id"],
            ["group_participants.group_id", "group_participants.id"],
            name="fk_balance_entries_to_participant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_balance_entries_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["canceled_by_user_id"],
            ["users.id"],
            name="fk_balance_entries_canceler",
            ondelete="RESTRICT",
        ),
        Index("ix_balance_entries_group_created", "group_id", "created_at", "id"),
        Index("ix_balance_entries_from_participant", "from_participant_id"),
        Index("ix_balance_entries_to_participant", "to_participant_id"),
    )

    group_id: Mapped[UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    from_participant_id: Mapped[UUID] = mapped_column(nullable=False)
    to_participant_id: Mapped[UUID] = mapped_column(nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settled_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))
    created_by_user_id: Mapped[UUID] = mapped_column(nullable=False)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    canceled_by_user_id: Mapped[UUID | None] = mapped_column()
