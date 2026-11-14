"""Read-only group balances derived from confirmed expense shares.

``equal_shares`` stores the final grosze for both equal and item splits.
"""

from collections import deque
from uuid import UUID

from sqlalchemy import func, select, union_all
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext, require_membership
from expense_tracker.models import EqualShare, Expense, GroupParticipant
from expense_tracker.schemas import GroupBalances, ParticipantBalance, SuggestedTransfer


def get_group_balances(
    session: Session, group_id: UUID, access: AccessContext
) -> GroupBalances:
    require_membership(session, group_id, access)
    confirmed = (
        select(Expense.id, Expense.payer_participant_id, Expense.total_minor)
        .where(Expense.group_id == group_id, Expense.status == "confirmed")
        .cte()
    )
    movements = union_all(
        select(
            confirmed.c.payer_participant_id.label("participant_id"),
            confirmed.c.total_minor.label("amount"),
        ),
        select(EqualShare.participant_id, -EqualShare.amount_minor).join(
            confirmed, confirmed.c.id == EqualShare.expense_id
        ),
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
    return GroupBalances(balances=balances, transfers=suggest_transfers(balances))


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
        raise ValueError("Group balances do not sum to zero.")
    return transfers
