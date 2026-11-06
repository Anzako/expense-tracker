from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from expense_tracker.schemas import (
    MAX_MINOR,
    ExpenseWrite,
    GroupCreate,
    GroupUpdate,
    ParticipantCreate,
    ParticipantRename,
)


def expense_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": "Zakupy",
        "total_minor": 1234,
        "purchase_date": date(2026, 11, 1),
        "category": "Transport",
        "payer_participant_id": uuid4(),
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize("amount", [0, -1, 1.234, True, MAX_MINOR + 1])
def test_amount_must_be_a_positive_integer_of_grosze(amount: object) -> None:
    with pytest.raises(ValidationError):
        ExpenseWrite(**expense_payload(total_minor=amount))


@pytest.mark.parametrize(
    "factory, field, value",
    [
        (GroupCreate, "name", "   "),
        (ParticipantCreate, "display_name", " "),
        (ExpenseWrite, "title", "  "),
        (ExpenseWrite, "category", ""),
    ],
)
def test_blank_names_are_rejected(factory: type, field: str, value: str) -> None:
    raw = expense_payload() if factory is ExpenseWrite else {}
    raw[field] = value
    with pytest.raises(ValidationError):
        factory(**raw)


def test_names_are_stripped() -> None:
    group = GroupCreate(name="  Dom  ", kind="personal")
    participant = ParticipantCreate(display_name="  Ja  ")

    assert group.name == "Dom"
    assert group.kind == "personal"
    assert group.monthly_budget_minor is None
    assert participant.display_name == "Ja"


@pytest.mark.parametrize(
    "amount",
    [0, -1, 1.5, True, "100", MAX_MINOR + 1],
)
def test_group_budget_rejects_non_positive_and_non_integer(amount: object) -> None:
    with pytest.raises(ValidationError):
        GroupCreate(name="Dom", monthly_budget_minor=amount)
    with pytest.raises(ValidationError):
        GroupUpdate(
            name="Dom",
            kind="home",
            monthly_budget_minor=amount,
            version=1,
        )


def test_group_budget_accepts_null_and_a_positive_cap() -> None:
    empty = GroupCreate(name="Dom", monthly_budget_minor=None)
    capped = GroupUpdate(
        name="  Wyjazd  ",
        kind="trip",
        monthly_budget_minor=MAX_MINOR,
        version=1,
    )
    assert empty.monthly_budget_minor is None
    assert capped.name == "Wyjazd"
    assert capped.monthly_budget_minor == MAX_MINOR


def test_unknown_group_kind_is_rejected() -> None:
    with pytest.raises(ValidationError):
        GroupCreate(name="Dom", kind="work")


def test_expense_payer_is_an_id_or_a_new_name() -> None:
    payer_id = uuid4()
    by_id = ExpenseWrite(**expense_payload(payer_participant_id=payer_id))
    named = expense_payload()
    named.pop("payer_participant_id")
    by_name = ExpenseWrite(**named, payer_name="  Gabi  ")
    assert by_id.payer_participant_id == payer_id
    assert by_id.payer_name is None
    assert by_name.payer_name == "Gabi"
    assert by_name.payer_participant_id is None

    with pytest.raises(ValidationError):
        ExpenseWrite(**named)
    with pytest.raises(ValidationError):
        ExpenseWrite(**expense_payload(payer_name="Gabi"))
    with pytest.raises(ValidationError):
        ParticipantRename(version=1, display_name="   ")
