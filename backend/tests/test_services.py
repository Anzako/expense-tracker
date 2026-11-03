from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext
from expense_tracker.errors import InvalidData, NotFound
from expense_tracker.models import Category, Expense
from expense_tracker.schemas import ExpenseWrite, GroupCreate, ParticipantCreate
from expense_tracker.services import (
    add_participant,
    create_expense,
    create_group,
    delete_expense,
    list_expenses,
    list_groups,
    list_participants,
    seed_default_group,
    update_expense,
)


def _group(session: Session, name: str = "Dom") -> object:
    return create_group(session, GroupCreate(name=name), AccessContext())


def _participant(session: Session, group_id: object, name: str = "Ja") -> object:
    return add_participant(
        session, group_id, ParticipantCreate(display_name=name), AccessContext()
    )


def _expense(
    session: Session,
    group_id: object,
    payer_id: object,
    *,
    title: str = "Chleb",
    total_minor: int = 450,
    purchase_date: date | None = None,
    category: str = "Zakupy spożywcze",
) -> object:
    return create_expense(
        session,
        group_id,
        ExpenseWrite(
            title=title,
            total_minor=total_minor,
            purchase_date=purchase_date or date.today(),
            category=category,
            payer_participant_id=payer_id,
        ),
        AccessContext(),
    )


def test_seed_creates_default_group_once(db_session: Session) -> None:
    assert seed_default_group(db_session) is True
    assert seed_default_group(db_session) is False

    groups = list_groups(db_session, AccessContext())
    assert [group.name for group in groups] == ["Nasze gospodarstwo"]
    assert groups[0].kind == "home"
    participants = list_participants(db_session, groups[0].id, AccessContext())
    assert [person.display_name for person in participants] == ["Ja"]


def test_seed_adds_ja_when_a_group_has_no_active_participant(
    db_session: Session,
) -> None:
    from datetime import UTC, datetime

    empty = _group(db_session, "Po migracji")
    staffed = _group(db_session, "Z Gabią")
    _participant(db_session, staffed.id, "Gabi")
    retired_group = _group(db_session, "Tylko byli")
    retired = _participant(db_session, retired_group.id, "Były")
    retired.retired_at = datetime.now(UTC)
    db_session.flush()

    assert seed_default_group(db_session) is True
    assert [
        person.display_name
        for person in list_participants(db_session, empty.id, AccessContext())
    ] == ["Ja"]
    assert [
        person.display_name
        for person in list_participants(db_session, staffed.id, AccessContext())
    ] == ["Gabi"]
    assert [
        person.display_name
        for person in list_participants(db_session, retired_group.id, AccessContext())
    ] == ["Ja"]
    assert seed_default_group(db_session) is False


def test_anonymous_access_lists_every_group_until_accounts_exist(
    db_session: Session,
) -> None:
    _group(db_session, "A")
    _group(db_session, "B")

    names = {
        group.name for group in list_groups(db_session, AccessContext(user_id=uuid4()))
    }
    assert names == {"A", "B"}


def test_duplicate_participant_names_are_allowed(db_session: Session) -> None:
    group = _group(db_session)
    _participant(db_session, group.id, "Ala")
    _participant(db_session, group.id, "Ala")

    names = [
        person.display_name
        for person in list_participants(db_session, group.id, AccessContext())
    ]
    assert names == ["Ala", "Ala"]


def test_expense_round_trip_uses_integer_grosze(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    created = _expense(db_session, group.id, payer.id, total_minor=10)
    stored = list_expenses(db_session, group.id, AccessContext(), month=None)

    assert stored[0].id == created.id
    assert stored[0].total_minor == 10
    assert stored[0].payer_display_name == "Ja"
    assert stored[0].category == "Zakupy spożywcze"
    assert stored[0].currency == "PLN"
    assert isinstance(stored[0].total_minor, int)


def test_month_filter_and_update_and_delete(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    today = date.today()
    earlier = today.replace(day=1) - timedelta(days=1)
    current = _expense(
        db_session, group.id, payer.id, title="Dziś", purchase_date=today
    )
    _expense(db_session, group.id, payer.id, title="Wcześniej", purchase_date=earlier)

    month = f"{today.year:04d}-{today.month:02d}"
    visible = list_expenses(db_session, group.id, AccessContext(), month)
    assert [item.title for item in visible] == ["Dziś"]

    updated = update_expense(
        db_session,
        group.id,
        current.id,
        ExpenseWrite(
            title="Dziś poprawione",
            total_minor=99,
            purchase_date=today,
            category="Transport",
            payer_participant_id=payer.id,
        ),
        AccessContext(),
    )
    assert updated.title == "Dziś poprawione"
    assert updated.total_minor == 99
    assert updated.version == 2

    delete_expense(db_session, group.id, current.id, AccessContext())
    assert list_expenses(db_session, group.id, AccessContext(), month) == []


def test_payer_must_belong_to_the_group(db_session: Session) -> None:
    home = _group(db_session, "Dom")
    trip = _group(db_session, "Wyjazd")
    outsider = _participant(db_session, trip.id, "Gość")

    with pytest.raises(InvalidData):
        _expense(db_session, home.id, outsider.id)


def test_unknown_category_future_date_and_missing_rows(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    with pytest.raises(InvalidData):
        _expense(db_session, group.id, payer.id, category="Nie istnieje")
    with pytest.raises(InvalidData):
        _expense(
            db_session,
            group.id,
            payer.id,
            purchase_date=date.today() + timedelta(days=1),
        )
    with pytest.raises(NotFound):
        list_expenses(db_session, uuid4(), AccessContext(), None)
    with pytest.raises(InvalidData):
        list_expenses(db_session, group.id, AccessContext(), "2026-13")


def test_retired_participant_cannot_pay_and_is_hidden(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    payer.retired_at = datetime.now(UTC)
    db_session.flush()

    assert list_participants(db_session, group.id, AccessContext()) == []
    with pytest.raises(InvalidData):
        _expense(db_session, group.id, payer.id)


def test_inactive_category_is_rejected(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    category = db_session.scalar(select(Category).where(Category.name == "Transport"))
    assert category is not None
    category.is_active = False
    db_session.flush()

    with pytest.raises(InvalidData):
        _expense(db_session, group.id, payer.id, category="Transport")


def test_month_bounds_include_the_last_day_only(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    category_id = db_session.scalar(
        select(Category.id).where(Category.name == "Pozostałe")
    )
    for title, day in (
        ("koniec-roku", date(2026, 12, 31)),
        ("nowy-rok", date(2027, 1, 1)),
        ("koniec-lutego", date(2024, 2, 29)),
        ("marzec", date(2024, 3, 1)),
    ):
        db_session.add(
            Expense(
                group_id=group.id,
                payer_participant_id=payer.id,
                category_id=category_id,
                title=title,
                purchase_date=day,
                total_minor=100,
            )
        )
    db_session.flush()

    def titles(month: str) -> list[str]:
        return [
            item.title
            for item in list_expenses(db_session, group.id, AccessContext(), month)
        ]

    assert titles("2026-12") == ["koniec-roku"]
    assert titles("2027-01") == ["nowy-rok"]
    assert titles("2024-02") == ["koniec-lutego"]
    assert titles("2024-03") == ["marzec"]


def test_database_rejects_blank_name_and_zero_amount(db_session: Session) -> None:
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("INSERT INTO groups (id, name) VALUES (:id, '   ')"),
            {"id": uuid4()},
        )
        db_session.flush()
    db_session.rollback()

    group = _group(db_session)
    payer = _participant(db_session, group.id)
    category_id = db_session.scalar(select(Category.id).limit(1))
    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO expenses ("
                "id, group_id, payer_participant_id, category_id, title, "
                "purchase_date, total_minor"
                ") VALUES ("
                ":id, :group_id, :payer_id, :category_id, 'Zakupy', :day, 0)"
            ),
            {
                "id": uuid4(),
                "group_id": group.id,
                "payer_id": payer.id,
                "category_id": category_id,
                "day": date.today(),
            },
        )
        db_session.flush()
