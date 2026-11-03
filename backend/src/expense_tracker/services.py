from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from expense_tracker.access import AccessContext, require_group
from expense_tracker.errors import InvalidData, NotFound
from expense_tracker.models import Category, Expense, Group, GroupParticipant
from expense_tracker.schemas import (
    ExpenseRead,
    ExpenseWrite,
    GroupCreate,
    ParticipantCreate,
)

DEFAULT_GROUP_NAME = "Nasze gospodarstwo"
DEFAULT_PARTICIPANT_NAME = "Ja"


def list_groups(session: Session, access: AccessContext) -> list[Group]:
    """Every group is visible. Later this filters by ``access.user_id``."""
    _ = access.user_id
    return list(session.scalars(select(Group).order_by(Group.created_at, Group.id)))


def create_group(session: Session, data: GroupCreate, access: AccessContext) -> Group:
    """Create a group. The owner id will be stored once accounts exist."""
    _ = access.user_id
    group = Group(name=data.name, kind=data.kind, currency="PLN")
    session.add(group)
    session.flush()
    session.refresh(group)
    return group


def list_participants(
    session: Session, group_id: UUID, access: AccessContext
) -> list[GroupParticipant]:
    require_group(session, group_id, access)
    statement = (
        select(GroupParticipant)
        .where(
            GroupParticipant.group_id == group_id,
            GroupParticipant.retired_at.is_(None),
        )
        .order_by(GroupParticipant.created_at, GroupParticipant.id)
    )
    return list(session.scalars(statement))


def add_participant(
    session: Session,
    group_id: UUID,
    data: ParticipantCreate,
    access: AccessContext,
) -> GroupParticipant:
    require_group(session, group_id, access)
    participant = GroupParticipant(group_id=group_id, display_name=data.display_name)
    session.add(participant)
    session.flush()
    session.refresh(participant)
    return participant


def list_expenses(
    session: Session,
    group_id: UUID,
    access: AccessContext,
    month: str | None,
) -> list[ExpenseRead]:
    require_group(session, group_id, access)
    statement = (
        select(Expense)
        .where(Expense.group_id == group_id)
        .options(joinedload(Expense.category), joinedload(Expense.payer))
        .order_by(Expense.purchase_date.desc(), Expense.id.desc())
    )
    if month is not None:
        start, end = _month_bounds(month)
        statement = statement.where(
            Expense.purchase_date >= start,
            Expense.purchase_date < end,
        )
    rows = session.scalars(statement).unique()
    return [_expense_read(expense) for expense in rows]


def create_expense(
    session: Session,
    group_id: UUID,
    data: ExpenseWrite,
    access: AccessContext,
) -> ExpenseRead:
    require_group(session, group_id, access)
    payer = _payer(session, group_id, data.payer_participant_id)
    category = _category(session, data.category)
    _validate_date(data.purchase_date)
    expense = Expense(
        group_id=group_id,
        payer_participant_id=payer.id,
        category_id=category.id,
        title=data.title,
        purchase_date=data.purchase_date,
        currency="PLN",
        total_minor=data.total_minor,
    )
    session.add(expense)
    session.flush()
    session.refresh(expense)
    return _expense_read(expense)


def update_expense(
    session: Session,
    group_id: UUID,
    expense_id: UUID,
    data: ExpenseWrite,
    access: AccessContext,
) -> ExpenseRead:
    require_group(session, group_id, access)
    expense = _expense_in_group(session, group_id, expense_id)
    payer = _payer(session, group_id, data.payer_participant_id)
    category = _category(session, data.category)
    _validate_date(data.purchase_date)
    expense.title = data.title
    expense.total_minor = data.total_minor
    expense.purchase_date = data.purchase_date
    expense.payer_participant_id = payer.id
    expense.category_id = category.id
    expense.payer = payer
    expense.category = category
    expense.version += 1
    expense.updated_at = datetime.now(UTC)
    session.flush()
    return _expense_read(expense)


def delete_expense(
    session: Session,
    group_id: UUID,
    expense_id: UUID,
    access: AccessContext,
) -> None:
    require_group(session, group_id, access)
    expense = _expense_in_group(session, group_id, expense_id)
    session.delete(expense)
    session.flush()


def seed_default_group(session: Session) -> bool:
    """Ensure there is a group and that every group has an active participant.

    A new database gets „Nasze gospodarstwo”. A group with no active
    participant, including a household migrated without members, gets „Ja”.
    A second run does not add another „Ja” and does not rename anything.
    """
    changed = False
    groups = list(session.scalars(select(Group).order_by(Group.created_at, Group.id)))
    if not groups:
        group = Group(name=DEFAULT_GROUP_NAME, kind="home", currency="PLN")
        session.add(group)
        session.flush()
        groups = [group]
        changed = True
    for group in groups:
        active = session.scalar(
            select(GroupParticipant.id)
            .where(
                GroupParticipant.group_id == group.id,
                GroupParticipant.retired_at.is_(None),
            )
            .limit(1)
        )
        if active is None:
            session.add(
                GroupParticipant(
                    group_id=group.id,
                    display_name=DEFAULT_PARTICIPANT_NAME,
                )
            )
            changed = True
    if changed:
        session.flush()
    return changed


def _payer(session: Session, group_id: UUID, participant_id: UUID) -> GroupParticipant:
    participant = session.get(GroupParticipant, participant_id)
    if (
        participant is None
        or participant.group_id != group_id
        or participant.retired_at is not None
    ):
        raise InvalidData("Płatnik musi być aktywnym uczestnikiem tej grupy.")
    return participant


def _category(session: Session, name: str) -> Category:
    category = session.scalar(
        select(Category).where(Category.name == name, Category.is_active.is_(True))
    )
    if category is None:
        raise InvalidData("Nieznana kategoria.")
    return category


def _validate_date(purchase_date: date) -> None:
    if purchase_date > date.today():
        raise InvalidData("Data nie może być późniejsza niż dzisiaj.")


def _month_bounds(month: str) -> tuple[date, date]:
    parts = month.split("-")
    if len(parts) != 2:
        raise InvalidData("Miesiąc podaj jako RRRR-MM.")
    try:
        year = int(parts[0])
        month_number = int(parts[1])
        start = date(year, month_number, 1)
    except ValueError as exc:
        raise InvalidData("Miesiąc podaj jako RRRR-MM.") from exc
    if month_number == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month_number + 1, 1)
    return start, end


def _expense_in_group(session: Session, group_id: UUID, expense_id: UUID) -> Expense:
    expense = session.scalar(
        select(Expense)
        .where(Expense.id == expense_id, Expense.group_id == group_id)
        .options(joinedload(Expense.category), joinedload(Expense.payer))
    )
    if expense is None:
        raise NotFound("Nie znaleziono wydatku.")
    return expense


def _expense_read(expense: Expense) -> ExpenseRead:
    return ExpenseRead(
        id=expense.id,
        group_id=expense.group_id,
        title=expense.title,
        total_minor=expense.total_minor,
        purchase_date=expense.purchase_date,
        category=expense.category.name,
        payer_participant_id=expense.payer_participant_id,
        payer_display_name=expense.payer.display_name,
        currency=expense.currency,
        version=expense.version,
        created_at=expense.created_at,
        updated_at=expense.updated_at,
    )
