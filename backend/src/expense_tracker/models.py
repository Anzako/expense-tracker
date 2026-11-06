from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from expense_tracker.database import Base


class Group(Base):
    """A household or trip. Replaces the original ``households`` table."""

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


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("group_id", "id", name="uq_expenses_group_id_id"),
        CheckConstraint("total_minor > 0", name="ck_expenses_total_minor_positive"),
        CheckConstraint("currency = 'PLN'", name="ck_expenses_currency_pln"),
        CheckConstraint("length(trim(title)) > 0", name="ck_expenses_title_not_blank"),
        CheckConstraint("version >= 1", name="ck_expenses_version_positive"),
        CheckConstraint("split_mode = 'equal'", name="ck_expenses_split_mode"),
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
