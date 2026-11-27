"""Record and cancel repayments. Balances stay derived, not stored."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, aliased

from expense_tracker.access import AccessContext, active_memberships, require_membership
from expense_tracker.balances import get_group_balances, transfer_amount
from expense_tracker.errors import Conflict, Forbidden, InvalidData, NotFound
from expense_tracker.models import (
    Group,
    GroupMembership,
    GroupParticipant,
    Settlement,
    User,
)
from expense_tracker.schemas import (
    MAX_MINOR,
    SETTLEMENT_AMOUNT_INVALID,
    SETTLEMENT_SAME_PERSON,
    SettlementCreate,
    SettlementList,
    SettlementMember,
    SettlementRead,
    settlement_day_problem,
)

DEFAULT_SETTLEMENT_LIMIT = 50
MAX_SETTLEMENT_LIMIT = 100
LIMIT_INVALID = "Liczba spłat na liście musi być od 1 do 100."

NOT_MEMBERS = "Płatnik i odbiorca muszą być aktywnymi członkami tej grupy."
SETTLEMENT_FORBIDDEN = (
    "Spłatę może zapisać albo anulować tylko płatnik, odbiorca albo właściciel grupy."
)
SAME_PERSON = SETTLEMENT_SAME_PERSON
AMOUNT_INVALID = SETTLEMENT_AMOUNT_INVALID
SETTLEMENT_MISSING = "Nie znaleziono spłaty."
ALREADY_CANCELED = "Ta spłata jest już anulowana."


def list_settlements(
    session: Session,
    group_id: UUID,
    access: AccessContext,
    limit: int = DEFAULT_SETTLEMENT_LIMIT,
) -> SettlementList:
    actor = require_membership(session, group_id, access)
    bounded = _list_limit(limit)
    return SettlementList(
        actor_user_id=actor.user_id,
        actor_is_owner=actor.is_owner,
        limit=bounded,
        members=_members(session, group_id),
        settlements=[
            _read_row(row, payer_name, receiver_name, actor)
            for row, payer_name, receiver_name in _rows(
                session, group_id, limit=bounded
            )
        ],
    )


def create_settlement(
    session: Session,
    group_id: UUID,
    data: SettlementCreate,
    access: AccessContext,
) -> SettlementRead:
    actor = require_membership(session, group_id, access)
    _lock_group(session, group_id)
    amount = _amount_minor(data.amount_minor)
    date_problem = settlement_day_problem(data.settled_on)
    if date_problem is not None:
        raise InvalidData(date_problem)
    if data.payer_user_id == data.receiver_user_id:
        raise InvalidData(SAME_PERSON)
    payer = _active_member(session, group_id, data.payer_user_id)
    receiver = _active_member(session, group_id, data.receiver_user_id)
    if payer is None or receiver is None:
        raise InvalidData(NOT_MEMBERS)
    if not _can_manage(actor, payer.user_id, receiver.user_id):
        raise Forbidden(SETTLEMENT_FORBIDDEN)
    balances = get_group_balances(session, group_id, access)
    allowed = transfer_amount(
        balances.transfers, payer.participant_id, receiver.participant_id
    )
    if amount > allowed:
        raise InvalidData(_overpayment_message(allowed))
    row = Settlement(
        group_id=group_id,
        payer_user_id=payer.user_id,
        receiver_user_id=receiver.user_id,
        amount_minor=amount,
        settled_on=data.settled_on,
        note=data.note,
        created_by_user_id=actor.user_id,
    )
    session.add(row)
    session.flush()
    session.refresh(row)
    return _read_one(session, group_id, row.id, actor)


def cancel_settlement(
    session: Session,
    group_id: UUID,
    settlement_id: UUID,
    access: AccessContext,
) -> SettlementRead:
    actor = require_membership(session, group_id, access)
    _lock_group(session, group_id)
    row = session.scalar(
        select(Settlement).where(
            Settlement.id == settlement_id, Settlement.group_id == group_id
        )
    )
    if row is None:
        raise NotFound(SETTLEMENT_MISSING)
    if row.canceled_at is not None:
        raise Conflict(ALREADY_CANCELED)
    if not _can_manage(actor, row.payer_user_id, row.receiver_user_id):
        raise Forbidden(SETTLEMENT_FORBIDDEN)
    row.canceled_at = datetime.now(UTC)
    row.canceled_by_user_id = actor.user_id
    session.flush()
    return _read_one(session, group_id, row.id, actor)


def _lock_group(session: Session, group_id: UUID) -> None:
    session.execute(select(Group.id).where(Group.id == group_id).with_for_update())


def _active_member(
    session: Session, group_id: UUID, user_id: UUID
) -> GroupMembership | None:
    return session.scalar(
        active_memberships(user_id).where(GroupMembership.group_id == group_id)
    )


def _can_manage(
    actor: GroupMembership, payer_user_id: UUID, receiver_user_id: UUID
) -> bool:
    return actor.is_owner or actor.user_id in {payer_user_id, receiver_user_id}


def _list_limit(limit: int) -> int:
    if type(limit) is not int or not 1 <= limit <= MAX_SETTLEMENT_LIMIT:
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


def _members(session: Session, group_id: UUID) -> list[SettlementMember]:
    rows = session.execute(
        select(GroupMembership, GroupParticipant.display_name)
        .join(GroupParticipant, GroupParticipant.id == GroupMembership.participant_id)
        .join(User, User.id == GroupMembership.user_id)
        .where(
            GroupMembership.group_id == group_id,
            GroupMembership.status == "active",
            GroupParticipant.retired_at.is_(None),
            User.is_active.is_(True),
        )
        .order_by(GroupParticipant.created_at, GroupParticipant.id)
    )
    return [
        SettlementMember(
            user_id=membership.user_id,
            participant_id=membership.participant_id,
            display_name=name,
            is_owner=membership.is_owner,
        )
        for membership, name in rows
    ]


def _rows(session: Session, group_id: UUID, limit: int | None = None):
    payer_member = aliased(GroupMembership)
    receiver_member = aliased(GroupMembership)
    payer = aliased(GroupParticipant)
    receiver = aliased(GroupParticipant)
    statement = (
        select(Settlement, payer.display_name, receiver.display_name)
        .join(
            payer_member,
            and_(
                payer_member.group_id == Settlement.group_id,
                payer_member.user_id == Settlement.payer_user_id,
            ),
        )
        .join(payer, payer.id == payer_member.participant_id)
        .join(
            receiver_member,
            and_(
                receiver_member.group_id == Settlement.group_id,
                receiver_member.user_id == Settlement.receiver_user_id,
            ),
        )
        .join(receiver, receiver.id == receiver_member.participant_id)
        .where(Settlement.group_id == group_id)
        .order_by(Settlement.created_at.desc(), Settlement.id.desc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    return session.execute(statement)


def _read_one(
    session: Session, group_id: UUID, settlement_id: UUID, actor: GroupMembership
) -> SettlementRead:
    for row, payer_name, receiver_name in _rows(session, group_id):
        if row.id == settlement_id:
            return _read_row(row, payer_name, receiver_name, actor)
    raise NotFound(SETTLEMENT_MISSING)


def _read_row(
    row: Settlement,
    payer_name: str,
    receiver_name: str,
    actor: GroupMembership,
) -> SettlementRead:
    return SettlementRead(
        id=row.id,
        group_id=row.group_id,
        payer_user_id=row.payer_user_id,
        receiver_user_id=row.receiver_user_id,
        payer_display_name=payer_name,
        receiver_display_name=receiver_name,
        amount_minor=row.amount_minor,
        settled_on=row.settled_on,
        note=row.note,
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        canceled_at=row.canceled_at,
        canceled_by_user_id=row.canceled_by_user_id,
        can_cancel=row.canceled_at is None
        and _can_manage(actor, row.payer_user_id, row.receiver_user_id),
    )
