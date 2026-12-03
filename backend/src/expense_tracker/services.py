from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import groupby
from uuid import UUID

from sqlalchemy import delete, func, insert, or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from expense_tracker.access import (
    AccessContext,
    active_memberships,
    require_group,
    require_membership,
)
from expense_tracker.errors import (
    Conflict,
    ConflictingExpensePeriods,
    Forbidden,
    InvalidData,
    NotFound,
)
from expense_tracker.models import (
    Category,
    EqualShare,
    Expense,
    ExpenseParticipant,
    Group,
    GroupMembership,
    GroupParticipant,
    ReceiptItem,
    ReceiptItemAssignment,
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
    ExpensePeriodSummary,
    ExpenseRead,
    ExpenseUpdate,
    ExpenseWrite,
    GroupCreate,
    GroupUpdate,
    ItemAssignmentRead,
    ItemAssignmentWrite,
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
EXPENSE_PAGE_SIZE = 200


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
        .where(*_expense_filters(group_id, month, None))
        .options(*EXPENSE_READ_OPTIONS)
        .order_by(*EXPENSE_ORDER)
    )
    rows = session.scalars(statement).unique()
    return [_expense_read(expense, membership) for expense in rows]


@dataclass(frozen=True)
class ExpensePage:
    expenses: list[ExpenseRead]
    total_count: int
    total_minor: int


def list_expense_page(
    session: Session,
    group_id: UUID,
    access: AccessContext,
    *,
    month: str | None,
    year: str | None,
    query: str | None,
    limit: int | None,
    offset: int,
) -> ExpensePage:
    membership = require_membership(session, group_id, access)
    filters = _expense_filters(group_id, month, year)
    if query and (search := query.strip()):
        if "\x00" in search:
            raise InvalidData("Wyszukiwanie zawiera niedozwolony znak.")
        filters.append(
            or_(
                Expense.title.icontains(search, autoescape=True),
                Expense.payer.has(
                    GroupParticipant.display_name.icontains(search, autoescape=True)
                ),
            )
        )
    if limit is None and month is None:
        limit = EXPENSE_PAGE_SIZE
    page_ids = (
        select(Expense.id)
        .where(*filters)
        .order_by(*EXPENSE_ORDER)
        .limit(limit)
        .offset(offset)
        .subquery()
    )
    # The page and its totals share a statement snapshot, including empty pages.
    totals = (
        select(
            func.count().label("total_count"),
            func.coalesce(func.sum(Expense.total_minor), 0).label("total_minor"),
        )
        .where(*filters)
        .subquery()
    )
    statement = (
        select(Expense, totals.c.total_count, totals.c.total_minor)
        .select_from(totals)
        .outerjoin(page_ids, true())
        .outerjoin(Expense, Expense.id == page_ids.c.id)
        .options(*EXPENSE_READ_OPTIONS)
        .order_by(*EXPENSE_ORDER)
    )
    rows = session.execute(statement).unique().all()
    return ExpensePage(
        [_expense_read(expense, membership) for expense, _, _ in rows if expense],
        rows[0].total_count,
        int(rows[0].total_minor),
    )


def _expense_filters(group_id: UUID, month: str | None, year: str | None):
    if month is not None and year is not None:
        raise ConflictingExpensePeriods("Wybierz miesiąc albo rok.")
    filters = [Expense.group_id == group_id, Expense.status == "confirmed"]
    if month is not None:
        start, end = _month_bounds(month)
        filters.append(Expense.purchase_date.between(start, end))
    elif year is not None:
        try:
            number = int(year)
            start, end = date(number, 1, 1), date(number, 12, 31)
        except ValueError as exc:
            raise InvalidData("Rok podaj jako RRRR.") from exc
        filters.append(Expense.purchase_date.between(start, end))
    return filters


def summarize_expenses(
    session: Session,
    group_id: UUID,
    access: AccessContext,
    month: str | None,
    year: str | None,
) -> ExpensePeriodSummary:
    membership = require_membership(session, group_id, access)
    item_category = aliased(Category)
    statement = (
        select(
            Expense.id,
            Expense.total_minor,
            Expense.payer_participant_id,
            Category.name,
            item_category.name.label("item_category"),
            ReceiptItem.amount_minor,
        )
        .select_from(Expense)
        .join(Category, Category.id == Expense.category_id)
        .outerjoin(ReceiptItem, ReceiptItem.expense_id == Expense.id)
        .outerjoin(item_category, item_category.id == ReceiptItem.category_id)
        .where(*_expense_filters(group_id, month, year))
        .order_by(*EXPENSE_ORDER, ReceiptItem.position)
        .execution_options(yield_per=EXPENSE_PAGE_SIZE)
    )
    count = total = paid = 0
    categories: dict[str, int] = defaultdict(int)
    with session.execute(statement) as expenses:
        for _, rows in groupby(expenses, key=lambda row: row.id):
            item_totals: dict[str, int] = defaultdict(int)
            for row in rows:
                if row.item_category is not None:
                    item_totals[row.item_category] += row.amount_minor
            count += 1
            total += row.total_minor
            if row.payer_participant_id == membership.participant_id:
                paid += row.total_minor
            weights = list(item_totals.values())
            if sum(weights) == 0:
                categories[row.name] += row.total_minor
            else:
                shares = _proportional_shares(row.total_minor, weights)
                for name, amount in zip(item_totals, shares, strict=True):
                    categories[name] += amount
    return ExpensePeriodSummary(
        count=count,
        total_minor=total,
        paid_by_me_minor=paid,
        category_totals=categories,
    )


def create_expense(
    session: Session,
    group_id: UUID,
    data: ExpenseWrite,
    access: AccessContext,
) -> ExpenseRead:
    if data.split_mode == "items":
        raise InvalidData("Podział według pozycji wymaga pozycji paragonu.")
    expense = _insert_expense(session, group_id, data, access)
    members = _split_members(session, group_id, data.participant_ids)
    _save_split(
        session,
        expense,
        members,
        equal_amounts(expense.total_minor, len(members)),
    )
    return get_expense(session, group_id, expense.id, access)


def begin_item_split_expense(
    session: Session,
    group_id: UUID,
    data: ExpenseWrite,
    access: AccessContext,
) -> Expense:
    """Insert an item-split expense before its receipt items and shares exist."""
    if data.split_mode != "items" or not data.item_assignments:
        raise InvalidData("Podział według pozycji wymaga pozycji paragonu.")
    return _insert_expense(session, group_id, data, access)


def save_item_split(session: Session, expense: Expense, data: ExpenseWrite) -> None:
    if data.item_assignments is None:
        raise InvalidData("Wskaż osoby dla każdej pozycji.")
    members = _split_members(session, expense.group_id, data.participant_ids)
    _save_item_split(session, expense, members, data.item_assignments)


def _insert_expense(
    session: Session, group_id: UUID, data: ExpenseWrite, access: AccessContext
) -> Expense:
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
        split_mode=data.split_mode,
    )
    session.add(expense)
    session.flush()
    return expense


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
    _store_receipt_items(session, expense, data)
    expense.title = data.title
    expense.total_minor = data.total_minor
    expense.purchase_date = data.purchase_date
    expense.payer_participant_id = payer.id
    expense.category_id = category.id
    expense.payer = payer
    expense.category = category
    expense.split_mode = data.split_mode
    expense.version += 1
    expense.updated_at = datetime.now(UTC)
    session.flush()
    if data.split_mode == "equal":
        _save_split(
            session,
            expense,
            members,
            equal_amounts(expense.total_minor, len(members)),
        )
    else:
        if data.item_assignments is None:
            raise InvalidData("Wskaż osoby dla każdej pozycji.")
        _save_item_split(session, expense, members, data.item_assignments)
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
    session: Session,
    expense_id: UUID,
    items: list[ReceiptItemData],
    total_minor: int,
    *,
    match_total: bool = True,
) -> None:
    if items and match_total:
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
    return start, date(year, month_number, monthrange(year, month_number)[1])


EXPENSE_ORDER = (Expense.purchase_date.desc(), Expense.id.desc())
EXPENSE_READ_OPTIONS = (
    joinedload(Expense.category),
    selectinload(Expense.receipt_items).joinedload(ReceiptItem.category),
    selectinload(Expense.item_assignments),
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
        item_assignments=_item_assignment_reads(expense),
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


def _item_assignment_reads(expense: Expense) -> list[ItemAssignmentRead]:
    if expense.split_mode != "items":
        return []
    order = {
        member.participant_id: member.allocation_order
        for member in expense.participants
    }
    grouped: dict[int, list[UUID]] = {}
    for row in expense.item_assignments:
        grouped.setdefault(row.position, []).append(row.participant_id)
    return [
        ItemAssignmentRead(
            position=position,
            participant_ids=sorted(people, key=lambda person: order[person]),
        )
        for position, people in sorted(grouped.items())
    ]


def _store_receipt_items(
    session: Session, expense: Expense, data: ExpenseUpdate
) -> None:
    items = data.items
    item_split = data.split_mode == "items"
    if items is None:
        if item_split and not expense.receipt_items:
            raise InvalidData(
                "Podział według pozycji wymaga co najmniej jednej pozycji."
            )
        if not item_split and expense.receipt_items:
            validate_receipt_total(expense.receipt_items, data.total_minor)
        return
    if not expense.has_receipt:
        if items:
            raise InvalidData("Pozycje wymagają zdjęcia paragonu.")
        return
    if item_split and not items:
        raise InvalidData("Podział według pozycji wymaga co najmniej jednej pozycji.")
    replace_receipt_items(
        session,
        expense.id,
        items,
        data.total_minor,
        match_total=not item_split,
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


def item_split_shares(
    item_amounts: list[int],
    assignees: list[list[int]],
    participant_count: int,
    expense_total: int,
) -> list[int]:
    """Return one non-negative share per participant. The shares sum to the expense.

    An item is split equally across the participant indexes assigned to it.
    Those indexes are the expense ``allocation_order``. The first
    ``amount % n`` people in that order each receive one extra grosz.

    ``difference = expense_total - sum(item_amounts)`` is then allocated by
    the largest-remainder method in proportion to each person's item total.
    A positive difference is an amount the items do not cover. A negative
    difference is a general discount. Extra grosze go to the largest
    fractional parts, and a tie goes to the earlier allocation order. A
    person whose items total zero receives none of the difference.
    """
    if participant_count < 1:
        raise InvalidData("Podział wymaga co najmniej jednej osoby.")
    if expense_total <= 0:
        raise InvalidData("Kwota wydatku musi być większa od zera.")
    if not item_amounts or len(assignees) != len(item_amounts):
        raise InvalidData("Liczba przypisań musi odpowiadać liczbie pozycji.")
    if any(amount < 0 for amount in item_amounts):
        raise InvalidData("Kwota pozycji nie może być ujemna.")
    totals = [0] * participant_count
    for amount, people in zip(item_amounts, assignees, strict=True):
        if not people:
            raise InvalidData(
                "Każda pozycja musi być przypisana co najmniej jednej osobie."
            )
        if len(set(people)) != len(people):
            raise InvalidData("Każda osoba może wystąpić tylko raz przy pozycji.")
        ordered = sorted(people)
        if ordered[0] < 0 or ordered[-1] >= participant_count:
            raise InvalidData(
                "Przypisane osoby muszą należeć do uczestników tego wydatku."
            )
        parts = equal_amounts(amount, len(ordered))
        for index, share in zip(ordered, parts, strict=True):
            totals[index] += share
    if sum(item_amounts) == 0:
        raise InvalidData(
            "Suma pozycji wynosi zero, więc nie można rozdzielić kwoty wydatku."
        )
    adjustments = _proportional_shares(expense_total - sum(item_amounts), totals)
    shares = [
        total + adjustment
        for total, adjustment in zip(totals, adjustments, strict=True)
    ]
    if any(share < 0 for share in shares) or sum(shares) != expense_total:
        raise InvalidData("Nie udało się rozdzielić kwoty wydatku na całkowite grosze.")
    return shares


def _proportional_shares(total: int, weights: list[int]) -> list[int]:
    if total == 0:
        return [0] * len(weights)
    weight_sum = sum(weights)
    if weight_sum <= 0:
        raise InvalidData(
            "Suma pozycji wynosi zero, więc nie można rozdzielić kwoty wydatku."
        )
    sign = 1 if total > 0 else -1
    magnitude = abs(total)
    bases: list[int] = []
    remainders: list[tuple[int, int]] = []
    for index, weight in enumerate(weights):
        base, remainder = divmod(magnitude * weight, weight_sum)
        bases.append(base)
        remainders.append((remainder, index))
    leftover = magnitude - sum(bases)
    remainders.sort(key=lambda item: (-item[0], item[1]))
    if leftover < 0 or leftover > len(remainders):
        raise InvalidData("Nie udało się rozdzielić kwoty wydatku na całkowite grosze.")
    for index in range(leftover):
        bases[remainders[index][1]] += 1
    return [sign * base for base in bases]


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
    session: Session,
    expense: Expense,
    members: list[tuple[UUID, str | None]],
    amounts: list[int],
) -> None:
    if (
        len(amounts) != len(members)
        or sum(amounts) != expense.total_minor
        or any(amount < 0 for amount in amounts)
    ):
        raise InvalidData("Nie udało się rozdzielić kwoty wydatku na całkowite grosze.")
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


def _save_item_split(
    session: Session,
    expense: Expense,
    members: list[tuple[UUID, str | None]],
    assignments: list[ItemAssignmentWrite],
) -> None:
    rows = session.execute(
        select(ReceiptItem.position, ReceiptItem.amount_minor)
        .where(ReceiptItem.expense_id == expense.id)
        .order_by(ReceiptItem.position)
    ).all()
    if [position for position, _ in rows] != list(range(len(rows))):
        raise InvalidData("Pozycje paragonu są niekompletne.")
    member_ids = [person for person, _ in members]
    index_by_id = {person: index for index, person in enumerate(member_ids)}
    assigned: list[list[int]] = []
    for assignment in assignments:
        orders: list[int] = []
        for person in assignment.participant_ids:
            order = index_by_id.get(person)
            if order is None:
                raise InvalidData(
                    "Przypisane osoby muszą należeć do uczestników tego wydatku."
                )
            orders.append(order)
        assigned.append(orders)
    shares = item_split_shares(
        [amount for _, amount in rows],
        assigned,
        len(members),
        expense.total_minor,
    )
    _save_split(session, expense, members, shares)
    session.execute(
        insert(ReceiptItemAssignment),
        [
            {
                "expense_id": expense.id,
                "position": position,
                "participant_id": member_ids[order],
            }
            for position, orders in enumerate(assigned)
            for order in orders
        ],
    )
