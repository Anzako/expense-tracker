from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from expense_tracker.schemas import (
    MAX_MINOR,
    ExpenseWrite,
    GroupCreate,
    ParticipantCreate,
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
    group = GroupCreate(name="  Dom  ")
    participant = ParticipantCreate(display_name="  Ja  ")

    assert group.name == "Dom"
    assert participant.display_name == "Ja"
