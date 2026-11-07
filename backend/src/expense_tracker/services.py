from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from expense_tracker.access import (
    AccessContext,
    active_memberships,
    require_group,
    require_membership,
)
from expense_tracker.errors import Conflict, Forbidden, InvalidData, NotFound
from expense_tracker.models import (
    Category,
    EqualShare,
    Expense,
    ExpenseParticipant,
    Group,
    GroupMembership,
    GroupParticipant,
    ReceiptItem,
    User,
)
from expense_tracker.names import (
    distinct_active_name,
    normalise_display_name,
    participant_name_key,
)
from expense_tracker.schemas import (
    BUDGET_OUT_OF_RANGE,
    MAX_MINOR,
    EqualShareRead,
    ExpenseParticipantRead,
    ExpenseRead,
    ExpenseUpdate,
    ExpenseWrite,
    GroupCreate,
    GroupUpdate,
    ParticipantCreate,
    ParticipantRename,
    ReceiptItemData,
)

DUPLICATE_PARTICIPANT = "W tej grupie jest już osoba o takiej nazwie."
LAST_PARTICIPANT = "Nie można wycofać ostatniej aktywnej osoby w grupie."
PARTICIPANT_NOT_FOUND = "Nie znaleziono osoby."
PARTICIPANT_ALREADY_RETIRED = "Ta osoba jest już wycofana."
PARTICIPANT_RETIRED_RENAME = "Nie można zmienić nazwy wycofanej osoby."
PARTICIPANT_NAME_REQUIRED = "Podaj imię uczestnika."
RETIRED_PAYER_ON_UPDATE = (
    "Wycofanej osoby nie przywracam przy poprawianiu wydatku. "
    "Wybierz aktywną osobę albo zostaw dotychczasowego płatnika."
)
ACTIVE_NAME_INDEX = "uq_group_participants_active_name"

DEFAULT_GROUP_NAME = "Nasze gospodarstwo"
DEFAULT_PARTICIPANT_NAME = "Ja"
GROUP_VERSION_CONFLICT = (
    "Ta grupa została zmieniona w innym miejscu. Odśwież widok i spróbuj ponownie."
)
BUDGET_NOT_INTEGER = "Budżet podaj w całkowitych groszach."


@dataclass(frozen=True)
class SavedParticipant:
    """A participant write. ``reactivated`` is a previously retired row."""

    participant: GroupParticipant
    reactivated: bool


def list_groups(session: Session, access: AccessContext) -> list[Group]:
    group_ids = active_memberships(access.user_id).with_only_columns(
        GroupMembership.group_id
    )
    return list(
        session.scalars(
            select(Group)
            .where(Group.id.in_(group_ids))
            .order_by(Group.created_at, Group.id)
        )
    )


def create_group(session: Session, data: GroupCreate, access: AccessContext) -> Group:
    user = session.get(User, access.user_id)
    if user is None or not user.is_active:
        raise Forbidden("Konto jest niedostępne.")
    group = Group(
        name=data.name,
        kind=data.kind,
        currency="PLN",
        created_by_user_id=user.id,
        monthly_budget_minor=_budget_minor(data.monthly_budget_minor),
    )
    session.add(group)
    session.flush()
    _add_owner(session, group, user)
    return group


def _add_owner(session: Session, group: Group, user: User) -> None:
    keys = set(
        session.scalars(
            select(GroupParticipant.name_key).where(
                GroupParticipant.group_id == group.id
            )
        )
    )
    label = normalise_display_name(user.display_name) or DEFAULT_PARTICIPANT_NAME
    name, key = distinct_active_name(label, keys)
    participant = GroupParticipant(group_id=group.id, display_name=name, name_key=key)
    session.add(participant)
    session.flush()
    session.add(
        GroupMembership(
            group_id=group.id,
            participant_id=participant.id,
            user_id=user.id,
            is_owner=True,
        )
    )
    session.flush()


def claim_legacy_group(session: Session, group_id: UUID, email: str) -> None:
    group = session.scalar(select(Group).where(Group.id == group_id).with_for_update())
    if group is None:
        raise NotFound("Nie znaleziono grupy.")
    if group.created_by_user_id is not None or session.scalar(
        select(GroupMembership.id).where(GroupMembership.group_id == group.id).limit(1)
    ):
        raise Conflict("Grupa ma już przypisane konto.")
    user = session.scalar(
        select(User).where(
            User.email == email.strip().lower(), User.is_active.is_(True)
        )
    )
    if user is None:
        raise NotFound("Nie znaleziono aktywnego konta.")
    group.created_by_user_id = user.id
    _add_owner(session, group, user)


def update_group(
    session: Session,
    group_id: UUID,
    data: GroupUpdate,
    access: AccessContext,
) -> Group:
    """Replace the name, kind and budget when ``version`` still matches.

    ``monthly_budget_minor`` is stored as given, including ``None`` to clear
    the budget. The row is locked so two phones cannot both win the same
    version. The caller commits.
    """
    group = require_group(session, group_id, access, owner=True)
    session.execute(select(Group).where(Group.id == group_id).with_for_update())
    session.refresh(group)
    if group.version != data.version:
        raise Conflict(GROUP_VERSION_CONFLICT)
    group.name = data.name
    group.kind = data.kind
    group.monthly_budget_minor = _budget_minor(data.monthly_budget_minor)
    if data.receipt_item_categories_enabled is not None:
        group.receipt_item_categories_enabled = data.receipt_item_categories_enabled
    group.version += 1
    group.updated_at = datetime.now(UTC)
    session.flush()
    session.refresh(group)
    return group


def _budget_minor(amount: int | None) -> int | None:
    """Accept a positive grosze amount or ``None``. Reject floats and bools."""
    if amount is None:
        return None
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise InvalidData(BUDGET_NOT_INTEGER)
    if amount <= 0 or amount > MAX_MINOR:
        raise InvalidData(BUDGET_OUT_OF_RANGE)
    return amount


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
) -> SavedParticipant:
    """Add an active participant, or reactivate a retired one with this name.

    An active name that normalises to the same key is a conflict. The caller
    commits. A concurrent insert is turned into the same conflict.
    """
    require_group(session, group_id, access, owner=True)
    session.execute(select(Group.id).where(Group.id == group_id).with_for_update())
    participant, reactivated = _participant_for_name(
        session,
        group_id,
        data.display_name,
        reuse_active=False,
    )
    return SavedParticipant(participant, reactivated)


def rename_participant(
    session: Session,
    group_id: UUID,
    participant_id: UUID,
    data: ParticipantRename,
    access: AccessContext,
) -> GroupParticipant:
    require_group(session, group_id, access, owner=True)
    session.execute(select(Group.id).where(Group.id == group_id).with_for_update())
    participant = _participant_in_group(session, group_id, participant_id)
    session.refresh(participant)
    _check_participant_version(participant, data.version)
    if participant.retired_at is not None:
        raise InvalidData(PARTICIPANT_RETIRED_RENAME)
    display_name, key = _name_parts(data.display_name)
    # An active row wins over a retired row with the same key. Renaming onto
    # a retired name is allowed; that retired row stays retired.
    if (
        key != participant.name_key
        and _active_by_key(session, group_id, key) is not None
    ):
        raise Conflict(DUPLICATE_PARTICIPANT)
    participant.display_name = display_name
    participant.name_key = key
    participant.version += 1
    _flush_name(session, participant)
    return participant


def retire_participant(
    session: Session,
    group_id: UUID,
    participant_id: UUID,
    access: AccessContext,
    version: int,
) -> GroupParticipant:
    """Mark a participant retired. The row and past expenses stay."""
    require_group(session, group_id, access, owner=True)
    session.execute(select(Group).where(Group.id == group_id).with_for_update())
    participant = _participant_in_group(session, group_id, participant_id)
    session.refresh(participant)
    _check_participant_version(participant, version)
    if participant.retired_at is not None:
        raise InvalidData(PARTICIPANT_ALREADY_RETIRED)
    active_ids = session.scalars(
        select(GroupParticipant.id).where(
            GroupParticipant.group_id == group_id,
            GroupParticipant.retired_at.is_(None),
        )
    ).all()
    if len(active_ids) <= 1:
        raise InvalidData(LAST_PARTICIPANT)
    if session.scalar(
        select(GroupMembership.id).where(
            GroupMembership.participant_id == participant.id,
            GroupMembership.status == "active",
        )
    ):
        raise InvalidData("Nie można wycofać osoby powiązanej z aktywnym kontem.")
    participant.retired_at = datetime.now(UTC)
    participant.version += 1
    session.flush()
    return participant


def _check_participant_version(participant: GroupParticipant, version: int) -> None:
    if participant.version != version:
        raise Conflict("Dane osoby zmieniły się. Odśwież widok.")


def list_expenses(
    session: Session,
    group_id: UUID,
    access: AccessContext,
    month: str | None,
) -> list[ExpenseRead]:
    membership = require_membership(session, group_id, access)
    statement = (
        select(Expense)
        .where(Expense.group_id == group_id, Expense.status == "confirmed")
        .options(*EXPENSE_READ_OPTIONS)
        .order_by(Expense.purchase_date.desc(), Expense.id.desc())
    )
    if month is not None:
        start, end = _month_bounds(month)
        statement = statement.where(
            Expense.purchase_date >= start,
            Expense.purchase_date < end,
        )
    rows = session.scalars(statement).unique()
    return [_expense_read(expense, membership) for expense in rows]


def create_expense(
    session: Session,
    group_id: UUID,
    data: ExpenseWrite,
    access: AccessContext,
) -> ExpenseRead:
    _lock_expense_group(session, group_id, access)
    _validate_date(data.purchase_date)
    category = _category(session, data.category)
    payer = _resolve_payer(session, group_id, data, expense=None)
    expense = Expense(
        group_id=group_id,
        created_by_user_id=access.user_id,
        payer_participant_id=payer.id,
        category_id=category.id,
        title=data.title,
        purchase_date=data.purchase_date,
        currency="PLN",
        total_minor=data.total_minor,
    )
    session.add(expense)
    session.flush()
    members = _split_members(session, group_id, data.participant_ids)
    _save_split(session, expense, members)
    return get_expense(session, group_id, expense.id, access)


def update_expense(
    session: Session,
    group_id: UUID,
    expense_id: UUID,
    data: ExpenseUpdate,
    access: AccessContext,
) -> ExpenseRead:
    _lock_expense_group(session, group_id, access)
    expense = _expense_in_group(session, group_id, expense_id)
    _check_expense_write(session, group_id, expense, access, data.version)
    members = _split_members(session, group_id, data.participant_ids, expense.id)
    _validate_date(data.purchase_date)
    category = _category(session, data.category)
    payer = _resolve_payer(session, group_id, data, expense=expense)
    if data.items is None:
        if expense.receipt_items:
            validate_receipt_total(expense.receipt_items, data.total_minor)
    elif expense.has_receipt:
        replace_receipt_items(session, expense.id, data.items, data.total_minor)
    elif data.items:
        raise InvalidData("Pozycje wymagają zdjęcia paragonu.")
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
    _save_split(session, expense, members)
    return get_expense(session, group_id, expense_id, access)


def get_expense(
    session: Session, group_id: UUID, expense_id: UUID, access: AccessContext
) -> ExpenseRead:
    membership = require_membership(session, group_id, access)
    return _expense_read(
        _expense_in_group(session, group_id, expense_id, with_split=True), membership
    )


def void_expense(
    session: Session,
    group_id: UUID,
    expense_id: UUID,
    access: AccessContext,
    version: int,
) -> None:
    _lock_expense_group(session, group_id, access)
    expense = _expense_in_group(session, group_id, expense_id)
    _check_expense_write(session, group_id, expense, access, version)
    expense.status = "voided"
    expense.voided_at = expense.updated_at = datetime.now(UTC)
    expense.voided_by_user_id = access.user_id
    expense.version += 1
    session.flush()


def _can_edit_expense(expense: Expense, membership: GroupMembership) -> bool:
    return membership.is_owner or expense.created_by_user_id == membership.user_id


def _check_expense_write(
    session: Session,
    group_id: UUID,
    expense: Expense,
    access: AccessContext,
    version: int,
) -> None:
    membership = require_membership(session, group_id, access)
    if not _can_edit_expense(expense, membership):
        raise Forbidden("Możesz zmieniać tylko własne wydatki.")
    if expense.version != version or expense.status != "confirmed":
        raise Conflict("Wydatek zmienił się lub został anulowany. Odśwież widok.")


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
            # A retired „Ja” is restored instead of inserting a second row.
            _participant_for_name(
                session,
                group.id,
                DEFAULT_PARTICIPANT_NAME,
                reuse_active=True,
            )
            changed = True
    if changed:
        session.flush()
    return changed


def _resolve_payer(
    session: Session,
    group_id: UUID,
    data: ExpenseWrite,
    *,
    expense: Expense | None,
) -> GroupParticipant:
    if data.payer_participant_id is not None:
        if (
            expense is not None
            and data.payer_participant_id == expense.payer_participant_id
        ):
            return _participant_in_group(session, group_id, data.payer_participant_id)
        return _payer(session, group_id, data.payer_participant_id)
    if data.payer_name is None:
        raise InvalidData("Wskaż płatnika: istniejącą osobę albo nowe imię.")
    payer, _reactivated = _participant_for_name(
        session,
        group_id,
        data.payer_name,
        reuse_active=True,
        reactivate=expense is None,
    )
    return payer


def _name_parts(raw_name: str) -> tuple[str, str]:
    display_name = normalise_display_name(raw_name)
    key = participant_name_key(raw_name)
    if not display_name or not key:
        raise InvalidData(PARTICIPANT_NAME_REQUIRED)
    return display_name, key


def _participant_for_name(
    session: Session,
    group_id: UUID,
    raw_name: str,
    *,
    reuse_active: bool,
    reactivate: bool = True,
) -> tuple[GroupParticipant, bool]:
    """Return a participant for this name and whether a retired row was restored.

    An active row is preferred over a retired row with the same key. Active
    matches are reused only when ``reuse_active`` is set (expense payer by
    name). Otherwise they are a conflict. A retired match is reactivated
    instead of inserting a second row, except while updating an expense.
    The most recently retired row wins.
    """
    display_name, key = _name_parts(raw_name)
    active = _active_by_key(session, group_id, key)
    if active is not None:
        if reuse_active:
            return active, False
        raise Conflict(DUPLICATE_PARTICIPANT)
    retired = _retired_by_key(session, group_id, key)
    if retired is not None and not reactivate:
        raise InvalidData(RETIRED_PAYER_ON_UPDATE)
    if retired is not None:
        retired.retired_at = None
        retired.version += 1
        try:
            with session.begin_nested():
                session.flush()
        except IntegrityError as exc:
            session.expire(retired)
            if not _is_active_name_conflict(exc):
                raise
            if reuse_active:
                raced = _active_by_key(session, group_id, key)
                if raced is not None:
                    return raced, False
            raise Conflict(DUPLICATE_PARTICIPANT) from exc
        session.refresh(retired)
        return retired, True
    participant = GroupParticipant(
        group_id=group_id,
        display_name=display_name,
        name_key=key,
    )
    session.add(participant)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        session.expunge(participant)
        if not _is_active_name_conflict(exc):
            raise
        if reuse_active:
            raced = _active_by_key(session, group_id, key)
            if raced is not None:
                return raced, False
        raise Conflict(DUPLICATE_PARTICIPANT) from exc
    session.refresh(participant)
    return participant, False


def _active_by_key(
    session: Session, group_id: UUID, key: str
) -> GroupParticipant | None:
    return session.scalar(
        select(GroupParticipant).where(
            GroupParticipant.group_id == group_id,
            GroupParticipant.name_key == key,
            GroupParticipant.retired_at.is_(None),
        )
    )


def _retired_by_key(
    session: Session, group_id: UUID, key: str
) -> GroupParticipant | None:
    return session.scalar(
        select(GroupParticipant)
        .where(
            GroupParticipant.group_id == group_id,
            GroupParticipant.name_key == key,
            GroupParticipant.retired_at.is_not(None),
        )
        .order_by(
            GroupParticipant.retired_at.desc(),
            GroupParticipant.created_at.desc(),
            GroupParticipant.id.desc(),
        )
        .limit(1)
    )


def _participant_in_group(
    session: Session, group_id: UUID, participant_id: UUID
) -> GroupParticipant:
    participant = session.get(GroupParticipant, participant_id)
    if participant is None or participant.group_id != group_id:
        raise NotFound(PARTICIPANT_NOT_FOUND)
    return participant


def _flush_name(session: Session, participant: GroupParticipant) -> None:
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        session.expire(participant)
        if _is_active_name_conflict(exc):
            raise Conflict(DUPLICATE_PARTICIPANT) from exc
        raise
    session.refresh(participant)


def _is_active_name_conflict(exc: IntegrityError) -> bool:
    orig = exc.orig
    constraint = getattr(getattr(orig, "diag", None), "constraint_name", None)
    if constraint == ACTIVE_NAME_INDEX:
        return True
    return ACTIVE_NAME_INDEX in str(exc)


def _payer(session: Session, group_id: UUID, participant_id: UUID) -> GroupParticipant:
    participant = session.get(GroupParticipant, participant_id)
    if (
        participant is None
        or participant.group_id != group_id
        or participant.retired_at is not None
    ):
        raise InvalidData("Płatnik musi być aktywnym uczestnikiem tej grupy.")
    return participant


def validate_receipt_total(
    items: list[ReceiptItem] | list[ReceiptItemData], total_minor: int
) -> None:
    difference = total_minor - sum(item.amount_minor for item in items)
    if difference:
        raise InvalidData(
            f"Różnica między kwotą paragonu a sumą pozycji: {difference:+d} gr."
        )


def replace_receipt_items(
    session: Session, expense_id: UUID, items: list[ReceiptItemData], total_minor: int
) -> None:
    if items:
        validate_receipt_total(items, total_minor)
    names = {item.category for item in items}
    categories = (
        {
            category.name: category.id
            for category in session.scalars(
                select(Category).where(
                    Category.name.in_(names), Category.is_active.is_(True)
                )
            )
        }
        if names
        else {}
    )
    if categories.keys() != names:
        raise InvalidData("Nieznana kategoria pozycji paragonu.")
    session.execute(delete(ReceiptItem).where(ReceiptItem.expense_id == expense_id))
    session.add_all(
        ReceiptItem(
            expense_id=expense_id,
            position=position,
            name=item.name,
            amount_minor=item.amount_minor,
            category_id=categories[item.category],
        )
        for position, item in enumerate(items)
    )
    session.flush()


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


EXPENSE_READ_OPTIONS = (
    joinedload(Expense.category),
    selectinload(Expense.receipt_items).joinedload(ReceiptItem.category),
    joinedload(Expense.payer),
    joinedload(Expense.participants).joinedload(ExpenseParticipant.share),
)


def _expense_in_group(
    session: Session, group_id: UUID, expense_id: UUID, *, with_split: bool = False
) -> Expense:
    statement = select(Expense).where(
        Expense.id == expense_id, Expense.group_id == group_id
    )
    if with_split:
        statement = statement.options(*EXPENSE_READ_OPTIONS).execution_options(
            populate_existing=True
        )
    expense = session.scalars(statement).unique().one_or_none()
    if expense is None:
        raise NotFound("Nie znaleziono wydatku.")
    return expense


def _expense_read(expense: Expense, membership: GroupMembership) -> ExpenseRead:
    return ExpenseRead(
        has_receipt=expense.has_receipt,
        items=[
            ReceiptItemData(
                name=item.name,
                amount_minor=item.amount_minor,
                category=item.category.name,
            )
            for item in expense.receipt_items
        ],
        split_mode=expense.split_mode,
        status=expense.status,
        voided_at=expense.voided_at,
        voided_by_user_id=expense.voided_by_user_id,
        can_edit=expense.status == "confirmed"
        and _can_edit_expense(expense, membership),
        paid_by_me=expense.payer_participant_id == membership.participant_id,
        participants=[
            ExpenseParticipantRead.model_validate(member)
            for member in expense.participants
        ],
        equal_shares=[
            EqualShareRead.model_validate(member.share)
            for member in expense.participants
        ],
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


def _lock_expense_group(
    session: Session, group_id: UUID, access: AccessContext
) -> None:
    require_group(session, group_id, access)
    # Serialize expense writes and participant retirement within the same group.
    session.execute(select(Group.id).where(Group.id == group_id).with_for_update())


def equal_amounts(total_minor: int, count: int) -> list[int]:
    if count < 1:
        raise ValueError("Podział wymaga co najmniej jednej osoby.")
    base, remainder = divmod(total_minor, count)
    return [base + (index < remainder) for index in range(count)]


def _split_members(
    session: Session,
    group_id: UUID,
    requested: list[UUID] | None,
    expense_id: UUID | None = None,
) -> list[tuple[UUID, str | None]]:
    previous = {}
    if expense_id is not None:
        previous = dict(
            session.execute(
                select(
                    ExpenseParticipant.participant_id, ExpenseParticipant.name_snapshot
                )
                .where(ExpenseParticipant.expense_id == expense_id)
                .order_by(ExpenseParticipant.allocation_order)
            ).all()
        )
        if requested is None:
            return list(previous.items())

    active = dict(
        session.execute(
            select(GroupParticipant.id, GroupParticipant.display_name)
            .where(
                GroupParticipant.group_id == group_id,
                GroupParticipant.retired_at.is_(None),
            )
            .order_by(GroupParticipant.created_at, GroupParticipant.id)
        ).all()
    )
    if requested is None:
        requested = list(active)
    if not requested or any(
        person not in active and person not in previous for person in requested
    ):
        raise InvalidData(
            "Wybierz co najmniej jednego uczestnika tej grupy. Nie można dodać wycofanej osoby."
        )
    return [(person, previous.get(person, active.get(person))) for person in requested]


def _save_split(
    session: Session, expense: Expense, members: list[tuple[UUID, str | None]]
) -> None:
    amounts = equal_amounts(expense.total_minor, len(members))
    session.execute(
        delete(ExpenseParticipant).where(ExpenseParticipant.expense_id == expense.id)
    )
    session.execute(
        insert(ExpenseParticipant),
        [
            {
                "expense_id": expense.id,
                "group_id": expense.group_id,
                "participant_id": person,
                "allocation_order": index,
                "name_snapshot": name,
            }
            for index, (person, name) in enumerate(members)
        ],
    )
    session.execute(
        insert(EqualShare),
        [
            {"expense_id": expense.id, "participant_id": person, "amount_minor": amount}
            for (person, _), amount in zip(members, amounts, strict=True)
        ],
    )
