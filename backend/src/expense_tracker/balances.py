"""Read-only group balances from confirmed shares and open settlements.

``equal_shares`` stores the final grosze for both equal and item splits.
A settlement adds that many grosze to the payer's participant and subtracts
them from the receiver's participant. Canceled settlements are ignored.
"""

import logging
from collections import deque
from uuid import UUID

from sqlalchemy import func, select, union_all
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext, require_membership
from expense_tracker.errors import UnbalancedBalances
from expense_tracker.models import (
    EqualShare,
    Expense,
    GroupMembership,
    GroupParticipant,
    Settlement,
)
from expense_tracker.schemas import GroupBalances, ParticipantBalance, SuggestedTransfer

logger = logging.getLogger(__name__)
UNBALANCED_MESSAGE = "Salda grupy nie sumują się do zera."


def get_group_balances(
    session: Session, group_id: UUID, access: AccessContext
) -> GroupBalances:
    require_membership(session, group_id, access)
    confirmed = (
        select(Expense.id, Expense.payer_participant_id, Expense.total_minor)
        .where(Expense.group_id == group_id, Expense.status == "confirmed")
        .cte()
    )
    open_settlements = (
        select(
            Settlement.payer_user_id,
            Settlement.receiver_user_id,
            Settlement.amount_minor,
        )
        .where(Settlement.group_id == group_id, Settlement.canceled_at.is_(None))
        .cte("open_settlements")
    )
    members = (
        select(GroupMembership.user_id, GroupMembership.participant_id)
        .where(GroupMembership.group_id == group_id)
        .cte("settlement_members")
    )
    movements = union_all(
        select(
            confirmed.c.payer_participant_id.label("participant_id"),
            confirmed.c.total_minor.label("amount"),
        ),
        select(
            EqualShare.participant_id.label("participant_id"),
            (-EqualShare.amount_minor).label("amount"),
        ).join(confirmed, confirmed.c.id == EqualShare.expense_id),
        select(
            members.c.participant_id.label("participant_id"),
            open_settlements.c.amount_minor.label("amount"),
        )
        .select_from(open_settlements)
        .join(members, members.c.user_id == open_settlements.c.payer_user_id),
        select(
            members.c.participant_id.label("participant_id"),
            (-open_settlements.c.amount_minor).label("amount"),
        )
        .select_from(open_settlements)
        .join(members, members.c.user_id == open_settlements.c.receiver_user_id),
    ).subquery()
    totals = (
        select(
            movements.c.participant_id, func.sum(movements.c.amount).label("balance")
        )
        .group_by(movements.c.participant_id)
        .subquery()
    )
    people = session.execute(
        select(
            GroupParticipant.id,
            GroupParticipant.display_name,
            GroupParticipant.retired_at,
            func.coalesce(totals.c.balance, 0),
        )
        .outerjoin(totals, totals.c.participant_id == GroupParticipant.id)
        .where(
            GroupParticipant.group_id == group_id,
            GroupParticipant.retired_at.is_(None) | (totals.c.balance != 0),
        )
        .order_by(GroupParticipant.created_at, GroupParticipant.id)
    )
    balances = [
        ParticipantBalance(
            participant_id=person_id,
            display_name=name,
            retired=retired_at is not None,
            balance_minor=int(amount),
        )
        for person_id, name, retired_at, amount in people
    ]
    try:
        transfers = suggest_transfers(balances)
    except UnbalancedBalances:
        report_unbalanced(group_id)
        raise
    return GroupBalances(balances=balances, transfers=transfers)


def report_unbalanced(group_id: UUID) -> None:
    """Log the group id only, then stop the request. Amounts stay out of the log."""
    logger.error("group_balances_inconsistent group_id=%s", group_id)
    raise UnbalancedBalances(UNBALANCED_MESSAGE)


def transfer_amount(
    transfers: list[SuggestedTransfer],
    from_participant_id: UUID,
    to_participant_id: UUID,
) -> int:
    """Grosze the simplified plan currently sends from one person to another."""
    return sum(
        transfer.amount_minor
        for transfer in transfers
        if transfer.from_participant_id == from_participant_id
        and transfer.to_participant_id == to_participant_id
    )


def suggest_transfers(balances: list[ParticipantBalance]) -> list[SuggestedTransfer]:
    """Match debtors and creditors in stable participant order."""
    debtors = deque(
        (row.participant_id, -row.balance_minor)
        for row in balances
        if row.balance_minor < 0
    )
    creditors = deque(
        (row.participant_id, row.balance_minor)
        for row in balances
        if row.balance_minor > 0
    )
    transfers = []
    while debtors and creditors:
        debtor, debt = debtors.popleft()
        creditor, credit = creditors.popleft()
        amount = min(debt, credit)
        transfers.append(
            SuggestedTransfer(
                from_participant_id=debtor,
                to_participant_id=creditor,
                amount_minor=amount,
            )
        )
        if debt > amount:
            debtors.appendleft((debtor, debt - amount))
        if credit > amount:
            creditors.appendleft((creditor, credit - amount))
    if debtors or creditors:
        raise UnbalancedBalances(UNBALANCED_MESSAGE)
    return transfers
