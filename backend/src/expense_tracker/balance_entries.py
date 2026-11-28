"""Record and cancel debts and repayments. Balances stay derived, not stored."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from expense_tracker.access import AccessContext, require_membership
from expense_tracker.balances import get_group_balances, transfer_amount
from expense_tracker.errors import Conflict, Forbidden, InvalidData, NotFound
from expense_tracker.models import (
    BalanceEntry,
    Group,
    GroupMembership,
    GroupParticipant,
    User,
)
from expense_tracker.schemas import (
    ENTRY_AMOUNT_INVALID,
    ENTRY_SAME_PERSON,
    MAX_MINOR,
    BalanceEntryCreate,
    BalanceEntryList,
    BalanceEntryParty,
    BalanceEntryRead,
    entry_day_problem,
)

DEFAULT_ENTRY_LIMIT = 50
MAX_ENTRY_LIMIT = 100
LIMIT_INVALID = "Liczba wpisów na liście musi być od 1 do 100."
NOT_ACTIVE = "Strony wpisu muszą być aktywnymi osobami tej grupy."
NO_ACCOUNT_FORBIDDEN = (
    "Wpis z osobą bez konta może zapisać albo anulować "
    "strona z kontem albo właściciel grupy."
)
SETTLEMENT_FORBIDDEN = (
    "Spłatę może zapisać albo anulować tylko płatnik, odbiorca albo właściciel grupy."
)
DEBT_FORBIDDEN = (
    "Dług może zapisać albo anulować tylko osoba winna, "
    "osoba, której jest winna, albo właściciel grupy."
)
SAME_PERSON = ENTRY_SAME_PERSON
AMOUNT_INVALID = ENTRY_AMOUNT_INVALID
ENTRY_MISSING = "Nie znaleziono wpisu."
ALREADY_CANCELED = "Ten wpis jest już anulowany."


def list_balance_entries(
    session: Session,
    group_id: UUID,
    access: AccessContext,
    limit: int = DEFAULT_ENTRY_LIMIT,
) -> BalanceEntryList:
    actor = require_membership(session, group_id, access)
    bounded = _list_limit(limit)
    accounts = _accounts(session, group_id)
    return BalanceEntryList(
        actor_user_id=actor.user_id,
        actor_is_owner=actor.is_owner,
        limit=bounded,
        participants=_parties(session, group_id, accounts),
        entries=[
            _read_row(row, from_name, to_name, actor, accounts)
            for row, from_name, to_name in _rows(session, group_id, limit=bounded)
        ],
    )


def create_balance_entry(
    session: Session,
    group_id: UUID,
    data: BalanceEntryCreate,
    access: AccessContext,
) -> BalanceEntryRead:
    actor = require_membership(session, group_id, access)
    _lock_group(session, group_id)
    amount = _amount_minor(data.amount_minor)
    date_problem = entry_day_problem(data.settled_on)
    if date_problem is not None:
        raise InvalidData(date_problem)
    if data.from_participant_id == data.to_participant_id:
        raise InvalidData(SAME_PERSON)
    debtor = _active_participant(session, group_id, data.from_participant_id)
    creditor = _active_participant(session, group_id, data.to_participant_id)
    if debtor is None or creditor is None:
        raise InvalidData(NOT_ACTIVE)
    accounts = _accounts(session, group_id)
    from_user = _user_id(accounts, debtor.id)
    to_user = _user_id(accounts, creditor.id)
    if not _can_manage(actor, from_user, to_user):
        raise Forbidden(_forbidden(data.kind, from_user, to_user))
    if data.kind == "settlement":
        balances = get_group_balances(session, group_id, access)
        allowed = transfer_amount(balances.transfers, debtor.id, creditor.id)
        if amount > allowed:
            raise InvalidData(_overpayment_message(allowed))
    row = BalanceEntry(
        group_id=group_id,
        kind=data.kind,
        from_participant_id=debtor.id,
        to_participant_id=creditor.id,
        amount_minor=amount,
        settled_on=data.settled_on,
        note=data.note,
        created_by_user_id=actor.user_id,
    )
    session.add(row)
    session.flush()
    return _read_one(session, group_id, row.id, actor, accounts)


def cancel_balance_entry(
    session: Session,
    group_id: UUID,
    entry_id: UUID,
    access: AccessContext,
) -> BalanceEntryRead:
    actor = require_membership(session, group_id, access)
    _lock_group(session, group_id)
    row = session.scalar(
        select(BalanceEntry).where(
            BalanceEntry.id == entry_id, BalanceEntry.group_id == group_id
        )
    )
    if row is None:
        raise NotFound(ENTRY_MISSING)
    if row.canceled_at is not None:
        raise Conflict(ALREADY_CANCELED)
    accounts = _accounts(session, group_id)
    from_user = _user_id(accounts, row.from_participant_id)
    to_user = _user_id(accounts, row.to_participant_id)
    if not _can_manage(actor, from_user, to_user):
        raise Forbidden(_forbidden(row.kind, from_user, to_user))
    row.canceled_at = datetime.now(UTC)
    row.canceled_by_user_id = actor.user_id
    session.flush()
    return _read_one(session, group_id, row.id, actor, accounts)


def _lock_group(session: Session, group_id: UUID) -> None:
    session.execute(select(Group.id).where(Group.id == group_id).with_for_update())


def _active_participant(
    session: Session, group_id: UUID, participant_id: UUID
) -> GroupParticipant | None:
    return session.scalar(
        select(GroupParticipant).where(
            GroupParticipant.id == participant_id,
            GroupParticipant.group_id == group_id,
            GroupParticipant.retired_at.is_(None),
        )
    )


def _accounts(session: Session, group_id: UUID) -> dict[UUID, tuple[UUID, bool]]:
    rows = session.execute(
        select(
            GroupMembership.participant_id,
            GroupMembership.user_id,
            GroupMembership.is_owner,
        )
        .join(User, User.id == GroupMembership.user_id)
        .where(
            GroupMembership.group_id == group_id,
            GroupMembership.status == "active",
            User.is_active.is_(True),
        )
    )
    return {
        participant_id: (user_id, bool(is_owner))
        for participant_id, user_id, is_owner in rows
    }


def _user_id(
    accounts: dict[UUID, tuple[UUID, bool]], participant_id: UUID
) -> UUID | None:
    linked = accounts.get(participant_id)
    if linked is None:
        return None
    return linked[0]


def _can_manage(
    actor: GroupMembership,
    from_user_id: UUID | None,
    to_user_id: UUID | None,
) -> bool:
    if actor.is_owner:
        return True
    return actor.user_id == from_user_id or actor.user_id == to_user_id


def _forbidden(kind: str, from_user_id: UUID | None, to_user_id: UUID | None) -> str:
    if from_user_id is None or to_user_id is None:
        return NO_ACCOUNT_FORBIDDEN
    if kind == "debt":
        return DEBT_FORBIDDEN
    return SETTLEMENT_FORBIDDEN


def _list_limit(limit: int) -> int:
    if type(limit) is not int or not 1 <= limit <= MAX_ENTRY_LIMIT:
        raise InvalidData(LIMIT_INVALID)
    return limit


def _amount_minor(amount: int) -> int:
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise InvalidData(AMOUNT_INVALID)
    if amount <= 0 or amount > MAX_MINOR:
        raise InvalidData(AMOUNT_INVALID)
    return amount


def _overpayment_message(allowed: int) -> str:
    if allowed <= 0:
        return "Płatnik nie jest teraz winien pieniędzy temu odbiorcy."
    whole, cents = divmod(allowed, 100)
    return (
        "Kwota spłaty przekracza "
        f"{whole},{cents:02d} zł, które płatnik jest teraz winien odbiorcy."
    )


def _parties(
    session: Session,
    group_id: UUID,
    accounts: dict[UUID, tuple[UUID, bool]],
) -> list[BalanceEntryParty]:
    rows = session.scalars(
        select(GroupParticipant)
        .where(
            GroupParticipant.group_id == group_id,
            GroupParticipant.retired_at.is_(None),
        )
        .order_by(GroupParticipant.created_at, GroupParticipant.id)
    )
    parties: list[BalanceEntryParty] = []
    for person in rows:
        linked = accounts.get(person.id)
        user_id = None if linked is None else linked[0]
        is_owner = False if linked is None else linked[1]
        parties.append(
            BalanceEntryParty(
                participant_id=person.id,
                display_name=person.display_name,
                user_id=user_id,
                is_owner=is_owner,
            )
        )
    return parties


def _rows(session: Session, group_id: UUID, limit: int | None = None):
    source = aliased(GroupParticipant)
    target = aliased(GroupParticipant)
    statement = (
        select(BalanceEntry, source.display_name, target.display_name)
        .join(source, source.id == BalanceEntry.from_participant_id)
        .join(target, target.id == BalanceEntry.to_participant_id)
        .where(BalanceEntry.group_id == group_id)
        .order_by(BalanceEntry.created_at.desc(), BalanceEntry.id.desc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    return session.execute(statement)


def _read_one(
    session: Session,
    group_id: UUID,
    entry_id: UUID,
    actor: GroupMembership,
    accounts: dict[UUID, tuple[UUID, bool]],
) -> BalanceEntryRead:
    for row, from_name, to_name in _rows(session, group_id):
        if row.id == entry_id:
            return _read_row(row, from_name, to_name, actor, accounts)
    raise NotFound(ENTRY_MISSING)


def _read_row(
    row: BalanceEntry,
    from_name: str,
    to_name: str,
    actor: GroupMembership,
    accounts: dict[UUID, tuple[UUID, bool]],
) -> BalanceEntryRead:
    from_user = _user_id(accounts, row.from_participant_id)
    to_user = _user_id(accounts, row.to_participant_id)
    return BalanceEntryRead(
        id=row.id,
        group_id=row.group_id,
        kind=row.kind,
        from_participant_id=row.from_participant_id,
        to_participant_id=row.to_participant_id,
        from_display_name=from_name,
        to_display_name=to_name,
        amount_minor=row.amount_minor,
        settled_on=row.settled_on,
        note=row.note,
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        canceled_at=row.canceled_at,
        canceled_by_user_id=row.canceled_by_user_id,
        can_cancel=row.canceled_at is None and _can_manage(actor, from_user, to_user),
    )
