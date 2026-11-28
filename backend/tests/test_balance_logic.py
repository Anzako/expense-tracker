import logging
from collections import defaultdict
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext
from expense_tracker.balances import (
    get_group_balances,
    report_unbalanced,
    suggest_transfers,
    transfer_amount,
)
from expense_tracker.errors import NotFound, UnbalancedBalances
from expense_tracker.schemas import ParticipantBalance


def test_transfers_clear_net_balances_exactly() -> None:
    amounts = [5, -3, -5, 3, 0]
    balances = [
        ParticipantBalance(
            participant_id=UUID(int=index),
            display_name=str(index),
            retired=False,
            balance_minor=amount,
        )
        for index, amount in enumerate(amounts, start=1)
    ]
    changes: dict[UUID, int] = defaultdict(int)
    transfers = suggest_transfers(balances)
    assert [transfer.amount_minor for transfer in transfers] == [3, 2, 3]
    for transfer in transfers:
        changes[transfer.from_participant_id] += transfer.amount_minor
        changes[transfer.to_participant_id] -= transfer.amount_minor
    assert all(row.balance_minor + changes[row.participant_id] == 0 for row in balances)


def test_transfer_amount_is_only_the_matching_direction() -> None:
    debtor = UUID(int=1)
    creditor = UUID(int=2)
    other = UUID(int=3)
    balances = [
        ParticipantBalance(
            participant_id=debtor, display_name="A", retired=False, balance_minor=-80
        ),
        ParticipantBalance(
            participant_id=other, display_name="B", retired=False, balance_minor=-20
        ),
        ParticipantBalance(
            participant_id=creditor, display_name="C", retired=False, balance_minor=100
        ),
    ]
    transfers = suggest_transfers(balances)
    assert transfer_amount(transfers, debtor, creditor) == 80
    assert transfer_amount(transfers, other, creditor) == 20
    assert transfer_amount(transfers, creditor, debtor) == 0
    assert transfer_amount(transfers, debtor, other) == 0


def test_unbalanced_plan_reports_no_amounts_or_names() -> None:
    balances = [
        ParticipantBalance(
            participant_id=UUID(int=1),
            display_name="Ala",
            retired=False,
            balance_minor=10,
        ),
        ParticipantBalance(
            participant_id=UUID(int=2),
            display_name="Ola",
            retired=False,
            balance_minor=-3,
        ),
    ]
    with pytest.raises(UnbalancedBalances) as caught:
        suggest_transfers(balances)
    assert caught.value.message == "Salda grupy nie sumują się do zera."
    assert "10" not in caught.value.message
    assert "Ala" not in caught.value.message


def test_unbalanced_log_has_the_group_id_and_no_amounts() -> None:
    group_id = uuid4()
    messages: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: messages.append(record.getMessage())
    logger = logging.getLogger("expense_tracker.balances")
    previous_level = logger.level
    previous_disable = logging.root.manager.disable
    logger.addHandler(handler)
    logger.setLevel(logging.ERROR)
    logger.disabled = False
    logging.disable(logging.NOTSET)
    try:
        with pytest.raises(UnbalancedBalances):
            report_unbalanced(group_id)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
        logging.disable(previous_disable)
    assert messages == [f"group_balances_inconsistent group_id={group_id}"]
    assert "balance_minor" not in messages[0]


def test_balance_query_requires_membership_before_reading_expenses() -> None:
    session = Mock(spec=Session)
    session.scalar.return_value = None
    with pytest.raises(NotFound):
        get_group_balances(session, uuid4(), AccessContext(uuid4()))
    session.execute.assert_not_called()


def test_large_balance_serializes_without_losing_grosze() -> None:
    balance = ParticipantBalance(
        participant_id=uuid4(),
        display_name="Ala",
        retired=False,
        balance_minor=9_007_199_254_740_993,
    )
    assert balance.model_dump(mode="json")["balance_minor"] == "9007199254740993"
