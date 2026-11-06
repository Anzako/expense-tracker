from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from conftest import TEST_USER_ID
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext
from expense_tracker.errors import Conflict, InvalidData, NotFound
from expense_tracker.models import Category, Expense, Group, GroupParticipant
from expense_tracker.names import distinct_active_name, participant_name_key
from expense_tracker.schemas import (
    ExpenseUpdate,
    ExpenseWrite,
    GroupCreate,
    ParticipantCreate,
    ParticipantRename,
)
from expense_tracker.services import (
    DUPLICATE_PARTICIPANT,
    LAST_PARTICIPANT,
    RETIRED_PAYER_ON_UPDATE,
    add_participant,
    create_expense,
    create_group,
    list_expenses,
    list_groups,
    list_participants,
    rename_participant,
    retire_participant,
    seed_default_group,
    update_expense,
    void_expense,
)


def _group(session: Session, name: str = "Dom") -> object:
    return create_group(session, GroupCreate(name=name), AccessContext(TEST_USER_ID))


def _participant(session: Session, group_id: object, name: str = "Ja") -> object:
    # Creating a group already inserts „Ja”. Reuse that row in older tests.
    key = participant_name_key(name)
    if key == "ja":
        existing = session.scalar(
            select(GroupParticipant).where(
                GroupParticipant.group_id == group_id,
                GroupParticipant.name_key == key,
                GroupParticipant.retired_at.is_(None),
            )
        )
        if existing is not None:
            return existing
    return add_participant(
        session,
        group_id,
        ParticipantCreate(display_name=name),
        AccessContext(TEST_USER_ID),
    ).participant


def _expense(
    session: Session,
    group_id: object,
    payer_id: object,
    *,
    title: str = "Chleb",
    total_minor: int = 450,
    purchase_date: date | None = None,
    category: str = "Zakupy spożywcze",
    payer_name: str | None = None,
) -> object:
    payload: dict[str, object] = {
        "title": title,
        "total_minor": total_minor,
        "purchase_date": purchase_date or date.today(),
        "category": category,
    }
    if payer_name is None:
        payload["payer_participant_id"] = payer_id
    else:
        payload["payer_name"] = payer_name
    return create_expense(
        session,
        group_id,
        ExpenseWrite(**payload),
        AccessContext(TEST_USER_ID),
    )


def test_seed_creates_default_group_once(db_session: Session) -> None:
    assert seed_default_group(db_session) is True
    assert seed_default_group(db_session) is False

    groups = list(db_session.scalars(select(Group)))
    assert [group.name for group in groups] == ["Nasze gospodarstwo"]
    assert groups[0].kind == "home"
    participants = list(
        db_session.scalars(
            select(GroupParticipant).where(GroupParticipant.group_id == groups[0].id)
        )
    )
    assert [person.display_name for person in participants] == ["Ja"]


def test_seed_adds_ja_when_a_group_has_no_active_participant(
    db_session: Session,
) -> None:
    from datetime import UTC, datetime

    # Rows inserted directly, as a migrated household would be: no „Ja” yet.
    empty = Group(name="Po migracji", kind="home", currency="PLN")
    staffed = Group(name="Z Gabią", kind="home", currency="PLN")
    retired_group = Group(name="Tylko byli", kind="home", currency="PLN")
    db_session.add_all([empty, staffed, retired_group])
    db_session.flush()
    db_session.add(
        GroupParticipant(
            group_id=staffed.id,
            display_name="Gabi",
            name_key=participant_name_key("Gabi"),
        )
    )
    retired = GroupParticipant(
        group_id=retired_group.id,
        display_name="Były",
        name_key=participant_name_key("Były"),
        retired_at=datetime.now(UTC),
    )
    db_session.add(retired)
    db_session.flush()

    assert seed_default_group(db_session) is True
    assert [
        person.display_name
        for person in db_session.scalars(
            select(GroupParticipant).where(
                GroupParticipant.group_id == empty.id,
                GroupParticipant.retired_at.is_(None),
            )
        )
    ] == ["Ja"]
    assert [
        person.display_name
        for person in db_session.scalars(
            select(GroupParticipant).where(
                GroupParticipant.group_id == staffed.id,
                GroupParticipant.retired_at.is_(None),
            )
        )
    ] == ["Gabi"]
    assert [
        person.display_name
        for person in db_session.scalars(
            select(GroupParticipant).where(
                GroupParticipant.group_id == retired_group.id,
                GroupParticipant.retired_at.is_(None),
            )
        )
    ] == ["Ja"]
    assert seed_default_group(db_session) is False


def test_account_without_memberships_lists_no_groups(
    db_session: Session,
) -> None:
    _group(db_session, "A")
    _group(db_session, "B")

    names = {
        group.name for group in list_groups(db_session, AccessContext(user_id=uuid4()))
    }
    assert names == set()


def test_active_participant_names_are_unique_after_normalisation(
    db_session: Session,
) -> None:
    group = _group(db_session)
    other = _group(db_session, "Wyjazd")
    first = _participant(db_session, group.id, "Hania")
    _participant(db_session, other.id, " hania ")

    for duplicate in ("hania", " Hania ", "HANIA", "Hania   "):
        with pytest.raises(Conflict, match=DUPLICATE_PARTICIPANT):
            _participant(db_session, group.id, duplicate)

    saved = add_participant(
        db_session,
        group.id,
        ParticipantCreate(display_name="Hania   Maria"),
        AccessContext(TEST_USER_ID),
    ).participant
    assert saved.display_name == "Hania Maria"
    assert saved.name_key == participant_name_key("Hania   Maria")
    assert first.name_key == "hania"
    names = {
        person.display_name
        for person in list_participants(
            db_session, group.id, AccessContext(TEST_USER_ID)
        )
    }
    assert names == {"Ja", "Hania", "Hania Maria"}
    assert {
        person.display_name
        for person in list_participants(
            db_session, other.id, AccessContext(TEST_USER_ID)
        )
    } == {"Ja", "hania"}


def test_expense_round_trip_uses_integer_grosze(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id)
    created = _expense(db_session, group.id, payer.id, total_minor=10)
    stored = list_expenses(
        db_session, group.id, AccessContext(TEST_USER_ID), month=None
    )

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
    visible = list_expenses(db_session, group.id, AccessContext(TEST_USER_ID), month)
    assert [item.title for item in visible] == ["Dziś"]

    updated = update_expense(
        db_session,
        group.id,
        current.id,
        ExpenseUpdate(
            version=1,
            title="Dziś poprawione",
            total_minor=99,
            purchase_date=today,
            category="Transport",
            payer_participant_id=payer.id,
        ),
        AccessContext(TEST_USER_ID),
    )
    assert updated.title == "Dziś poprawione"
    assert updated.total_minor == 99
    assert updated.version == 2

    void_expense(
        db_session, group.id, current.id, AccessContext(TEST_USER_ID), updated.version
    )
    assert list_expenses(db_session, group.id, AccessContext(TEST_USER_ID), month) == []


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
        list_expenses(db_session, uuid4(), AccessContext(TEST_USER_ID), None)
    with pytest.raises(InvalidData):
        list_expenses(db_session, group.id, AccessContext(TEST_USER_ID), "2026-13")


def test_retired_participant_cannot_pay_and_is_hidden(db_session: Session) -> None:
    group = _group(db_session)
    payer = _participant(db_session, group.id, "Emil")
    payer.retired_at = datetime.now(UTC)
    db_session.flush()

    assert [
        person.display_name
        for person in list_participants(
            db_session, group.id, AccessContext(TEST_USER_ID)
        )
    ] == ["Ja"]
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
            for item in list_expenses(
                db_session, group.id, AccessContext(TEST_USER_ID), month
            )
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


def test_readding_a_retired_name_reactivates_that_row(db_session: Session) -> None:
    group = _group(db_session)
    hania = _participant(db_session, group.id, "Hania")
    _participant(db_session, group.id, "Ja")
    retired = retire_participant(
        db_session, group.id, hania.id, AccessContext(TEST_USER_ID), hania.version
    )
    assert retired.retired_at is not None
    assert (
        list_participants(db_session, group.id, AccessContext(TEST_USER_ID))[
            0
        ].display_name
        == "Ja"
    )

    restored = add_participant(
        db_session,
        group.id,
        ParticipantCreate(display_name="  hania "),
        AccessContext(TEST_USER_ID),
    )
    assert restored.reactivated is True
    assert restored.participant.id == hania.id
    assert restored.participant.retired_at is None
    assert restored.participant.display_name == "Hania"
    assert {
        person.display_name
        for person in list_participants(
            db_session, group.id, AccessContext(TEST_USER_ID)
        )
    } == {"Hania", "Ja"}


def test_reactivation_prefers_the_most_recently_retired_row(
    db_session: Session,
) -> None:
    group = _group(db_session)
    older = GroupParticipant(
        group_id=group.id,
        display_name="Hania",
        name_key="hania",
        retired_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    newer = GroupParticipant(
        group_id=group.id,
        display_name="Hania",
        name_key="hania",
        retired_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    db_session.add_all([older, newer])
    db_session.flush()

    restored = add_participant(
        db_session,
        group.id,
        ParticipantCreate(display_name="Hania"),
        AccessContext(TEST_USER_ID),
    )
    assert restored.reactivated is True
    assert restored.participant.id == newer.id
    assert older.retired_at is not None


def test_rename_rejects_another_active_name_and_keeps_case_changes(
    db_session: Session,
) -> None:
    group = _group(db_session)
    hania = _participant(db_session, group.id, "Hania")
    _participant(db_session, group.id, "Gabi")

    with pytest.raises(Conflict, match=DUPLICATE_PARTICIPANT):
        rename_participant(
            db_session,
            group.id,
            hania.id,
            ParticipantRename(version=1, display_name=" gabi "),
            AccessContext(TEST_USER_ID),
        )

    renamed = rename_participant(
        db_session,
        group.id,
        hania.id,
        ParticipantRename(version=1, display_name="  Hania   Maria "),
        AccessContext(TEST_USER_ID),
    )
    assert renamed.display_name == "Hania Maria"
    assert renamed.name_key == "hania maria"
    same_person = rename_participant(
        db_session,
        group.id,
        hania.id,
        ParticipantRename(version=renamed.version, display_name="hania maria"),
        AccessContext(TEST_USER_ID),
    )
    assert same_person.id == hania.id
    assert same_person.display_name == "hania maria"


def test_last_active_participant_cannot_be_retired(db_session: Session) -> None:
    group = _group(db_session)
    only = _participant(db_session, group.id, "Ja")
    with pytest.raises(InvalidData, match=LAST_PARTICIPANT):
        retire_participant(
            db_session, group.id, only.id, AccessContext(TEST_USER_ID), only.version
        )
    assert only.retired_at is None

    other = _participant(db_session, group.id, "Gabi")
    with pytest.raises(InvalidData, match="aktywnym kontem"):
        retire_participant(
            db_session, group.id, only.id, AccessContext(TEST_USER_ID), only.version
        )
    assert only.retired_at is None
    visible = list_participants(db_session, group.id, AccessContext(TEST_USER_ID))
    assert {person.id for person in visible} == {only.id, other.id}
    stored = db_session.get(GroupParticipant, only.id)
    assert stored is not None


def test_expense_payer_name_reuses_or_restores_one_participant(
    db_session: Session,
) -> None:
    group = _group(db_session)
    other = _group(db_session, "Wyjazd")
    hania = _participant(db_session, group.id, "Hania")
    _participant(db_session, group.id, "Ja")
    outsider = _participant(db_session, other.id, "Hania")

    reused = _expense(
        db_session,
        group.id,
        payer_id=None,
        title="Sok",
        payer_name="  hania ",
    )
    assert reused.payer_participant_id == hania.id
    assert (
        len(list_participants(db_session, group.id, AccessContext(TEST_USER_ID))) == 2
    )

    created = create_expense(
        db_session,
        group.id,
        ExpenseWrite(
            title="Bilet",
            total_minor=100,
            purchase_date=date.today(),
            category="Transport",
            payer_name="Bartek",
        ),
        AccessContext(TEST_USER_ID),
    )
    assert created.payer_display_name == "Bartek"
    assert created.payer_participant_id != hania.id
    names = {
        person.display_name
        for person in list_participants(
            db_session, group.id, AccessContext(TEST_USER_ID)
        )
    }
    assert names == {"Hania", "Ja", "Bartek"}
    other_people = list_participants(db_session, other.id, AccessContext(TEST_USER_ID))
    assert {person.display_name for person in other_people} == {"Ja", "Hania"}
    assert outsider.id in {person.id for person in other_people}

    retire_participant(
        db_session, group.id, hania.id, AccessContext(TEST_USER_ID), hania.version
    )
    restored = create_expense(
        db_session,
        group.id,
        ExpenseWrite(
            title="Herbata",
            total_minor=100,
            purchase_date=date.today(),
            category="Pozostałe",
            payer_name="HANIA",
        ),
        AccessContext(TEST_USER_ID),
    )
    assert restored.payer_participant_id == hania.id
    assert restored.payer_display_name == "Hania"
    with pytest.raises(InvalidData):
        _expense(db_session, group.id, outsider.id)


def test_participant_of_another_group_cannot_be_renamed_or_retired(
    db_session: Session,
) -> None:
    home = _group(db_session, "Dom")
    trip = _group(db_session, "Wyjazd")
    person = _participant(db_session, home.id, "Gabi")
    _participant(db_session, trip.id, "Ja")

    with pytest.raises(NotFound):
        rename_participant(
            db_session,
            trip.id,
            person.id,
            ParticipantRename(version=1, display_name="Inna"),
            AccessContext(TEST_USER_ID),
        )
    with pytest.raises(NotFound):
        retire_participant(
            db_session, trip.id, person.id, AccessContext(TEST_USER_ID), person.version
        )
    assert person.display_name == "Gabi"
    assert person.retired_at is None


def test_database_name_key_matches_python_for_polish_names(db_session: Session) -> None:
    samples = (
        "Hania",
        "hania",
        " Hania ",
        "Hania   Maria",
        "ŁUKASZ",
        "ŻÓŁĆ",
        "AĄBCĆDEĘFGHIJKLŁMNŃOÓPRSŚTUWYZŹŻ",
        "Hania\tMaria",
        " \n Hania \n ",
        "Ha\u00a0nia",
        "Ha\u202fnia",
        "İpek",
        "İPEK",
    )
    for raw in samples:
        stored = db_session.execute(
            text("SELECT participant_name_key(:raw)"),
            {"raw": raw},
        ).scalar_one()
        assert stored == participant_name_key(raw)


def test_special_spaces_and_dotted_i_share_one_active_row(db_session: Session) -> None:
    group = _group(db_session)
    created = _participant(db_session, group.id, "Ha\u00a0nia")
    assert created.display_name == "Ha nia"
    assert created.name_key == "ha nia"
    with pytest.raises(Conflict, match=DUPLICATE_PARTICIPANT):
        _participant(db_session, group.id, "Ha\u202fnia")

    ipek = _participant(db_session, group.id, "İpek")
    assert ipek.name_key == participant_name_key("İpek")
    assert ipek.name_key == "i\u0307pek"
    renamed = rename_participant(
        db_session,
        group.id,
        ipek.id,
        ParticipantRename(version=1, display_name="İPEK"),
        AccessContext(TEST_USER_ID),
    )
    assert renamed.id == ipek.id
    assert renamed.name_key == participant_name_key("İPEK")
    with pytest.raises(Conflict, match=DUPLICATE_PARTICIPANT):
        _participant(db_session, group.id, "İpek")
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            text(
                "INSERT INTO group_participants (id, group_id, display_name) "
                "VALUES (:id, :group_id, :name)"
            ),
            {"id": uuid4(), "group_id": group.id, "name": "Ha\u00a0nia"},
        )


def test_visible_duplicate_suffix_skips_taken_names() -> None:
    taken = {"hania", "hania (2)"}
    display_name, key = distinct_active_name("Hania", taken)
    assert display_name == "Hania (3)"
    assert key == "hania (3)"
    long_name = "Ą" * 100
    suffixed, suffixed_key = distinct_active_name(
        long_name, {participant_name_key(long_name)}
    )
    assert len(suffixed) <= 100
    assert suffixed.endswith(" (2)")
    assert suffixed_key not in {participant_name_key(long_name)}


def test_seed_reuses_a_retired_ja(db_session: Session) -> None:
    group = _group(db_session, "Puste")
    ja = _participant(db_session, group.id, "Ja")
    ja.retired_at = datetime.now(UTC)
    db_session.flush()

    assert seed_default_group(db_session) is True
    active = list_participants(db_session, group.id, AccessContext(TEST_USER_ID))
    assert [person.id for person in active] == [ja.id]
    assert ja.retired_at is None
    assert seed_default_group(db_session) is False
    stored = db_session.scalars(
        select(GroupParticipant).where(GroupParticipant.group_id == group.id)
    ).all()
    assert len(stored) == 1


def test_rename_onto_a_retired_name_keeps_that_row_retired(db_session: Session) -> None:
    group = _group(db_session)
    gabi = _participant(db_session, group.id, "Gabi")
    hania = _participant(db_session, group.id, "Hania")
    retire_participant(
        db_session, group.id, gabi.id, AccessContext(TEST_USER_ID), gabi.version
    )

    renamed = rename_participant(
        db_session,
        group.id,
        hania.id,
        ParticipantRename(version=1, display_name=" gabi "),
        AccessContext(TEST_USER_ID),
    )
    assert renamed.id == hania.id
    assert renamed.display_name == "gabi"
    assert gabi.retired_at is not None
    with pytest.raises(Conflict, match=DUPLICATE_PARTICIPANT):
        _participant(db_session, group.id, "Gabi")
    assert gabi.retired_at is not None
    visible = list_participants(db_session, group.id, AccessContext(TEST_USER_ID))
    assert {person.display_name for person in visible} == {"Ja", "gabi"}
    assert renamed.id in {person.id for person in visible}


def test_update_keeps_a_retired_payer_without_reactivating(db_session: Session) -> None:
    group = _group(db_session)
    hania = _participant(db_session, group.id, "Hania")
    _participant(db_session, group.id, "Ja")
    expense = _expense(db_session, group.id, hania.id, title="Sok")
    retire_participant(
        db_session, group.id, hania.id, AccessContext(TEST_USER_ID), hania.version
    )

    updated = update_expense(
        db_session,
        group.id,
        expense.id,
        ExpenseUpdate(
            version=1,
            title="Sok poprawiony",
            total_minor=500,
            purchase_date=date.today(),
            category="Zakupy spożywcze",
            payer_participant_id=hania.id,
        ),
        AccessContext(TEST_USER_ID),
    )
    assert updated.payer_participant_id == hania.id
    assert updated.payer_display_name == "Hania"
    assert hania.retired_at is not None
    assert [
        person.display_name
        for person in list_participants(
            db_session, group.id, AccessContext(TEST_USER_ID)
        )
    ] == ["Ja"]

    with pytest.raises(InvalidData, match=RETIRED_PAYER_ON_UPDATE):
        update_expense(
            db_session,
            group.id,
            expense.id,
            ExpenseUpdate(
                version=updated.version,
                title="Sok poprawiony",
                total_minor=500,
                purchase_date=date.today(),
                category="Zakupy spożywcze",
                payer_name="Hania",
            ),
            AccessContext(TEST_USER_ID),
        )
    assert hania.retired_at is not None
    names = {
        person.display_name
        for person in db_session.scalars(
            select(GroupParticipant).where(GroupParticipant.group_id == group.id)
        ).all()
    }
    assert names == {"Hania", "Ja"}
