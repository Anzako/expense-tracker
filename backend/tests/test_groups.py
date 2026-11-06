"""Groups: kinds, optional budget, automatic „Ja”, and isolation."""

from datetime import date
from uuid import uuid4

import pytest
from conftest import TEST_USER_ID
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext
from expense_tracker.errors import Conflict, NotFound
from expense_tracker.models import Group
from expense_tracker.schemas import MAX_MINOR, GroupCreate, GroupUpdate
from expense_tracker.services import (
    GROUP_VERSION_CONFLICT,
    create_group,
    list_expenses,
    list_groups,
    list_participants,
    update_group,
)


def test_create_and_update_group_with_personal_kind_and_budget(
    client: TestClient,
) -> None:
    created = client.post(
        "/api/groups",
        json={
            "name": "  Osobiste  ",
            "kind": "personal",
            "monthly_budget_minor": 450000,
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Osobiste"
    assert body["kind"] == "personal"
    assert body["monthly_budget_minor"] == 450000
    assert body["version"] == 1
    assert isinstance(body["monthly_budget_minor"], int)

    same_name = client.post("/api/groups", json={"name": "Osobiste", "kind": "home"})
    assert same_name.status_code == 201
    assert same_name.json()["id"] != body["id"]
    assert same_name.json()["monthly_budget_minor"] is None

    updated = client.patch(
        f"/api/groups/{body['id']}",
        json={
            "name": "Tylko ja",
            "kind": "other",
            "monthly_budget_minor": None,
            "version": body["version"],
        },
    )
    assert updated.status_code == 200
    saved = updated.json()
    assert saved["name"] == "Tylko ja"
    assert saved["kind"] == "other"
    assert saved["monthly_budget_minor"] is None
    assert saved["version"] == 2

    stale = client.patch(
        f"/api/groups/{body['id']}",
        json={
            "name": "Wyścig",
            "kind": "trip",
            "monthly_budget_minor": 100,
            "version": body["version"],
        },
    )
    assert stale.status_code == 409
    assert stale.json()["detail"] == GROUP_VERSION_CONFLICT
    listed = client.get("/api/groups").json()
    current = next(item for item in listed if item["id"] == body["id"])
    assert current["name"] == "Tylko ja"
    assert current["monthly_budget_minor"] is None
    assert current["version"] == 2


def test_budget_rejects_zero_float_and_the_amount_cap(client: TestClient) -> None:
    for amount in (0, -1, 1.5, True, "100", MAX_MINOR + 1):
        response = client.post(
            "/api/groups",
            json={"name": "Dom", "monthly_budget_minor": amount},
        )
        assert response.status_code == 422, amount

    created = client.post("/api/groups", json={"name": "Dom"}).json()
    over = client.patch(
        f"/api/groups/{created['id']}",
        json={
            "name": "Dom",
            "kind": "home",
            "monthly_budget_minor": 12.34,
            "version": created["version"],
        },
    )
    assert over.status_code == 422
    stored = client.get("/api/groups").json()
    assert stored[0]["monthly_budget_minor"] is None
    assert stored[0]["version"] == 1

    missing = client.patch(
        f"/api/groups/{uuid4()}",
        json={
            "name": "Brak",
            "kind": "home",
            "monthly_budget_minor": None,
            "version": 1,
        },
    )
    assert missing.status_code == 404


def test_new_group_gets_its_own_ja_participant(client: TestClient) -> None:
    first = client.post("/api/groups", json={"name": "Dom", "kind": "home"}).json()
    second = client.post("/api/groups", json={"name": "Wyjazd", "kind": "trip"}).json()
    home = client.get(f"/api/groups/{first['id']}/participants").json()
    trip = client.get(f"/api/groups/{second['id']}/participants").json()
    assert [person["display_name"] for person in home] == ["Ja"]
    assert [person["display_name"] for person in trip] == ["Ja"]
    assert home[0]["id"] != trip[0]["id"]
    assert home[0]["group_id"] == first["id"]
    assert trip[0]["group_id"] == second["id"]


def test_expenses_participants_and_category_totals_stay_in_their_group(
    client: TestClient,
) -> None:
    home = client.post("/api/groups", json={"name": "Dom", "kind": "home"}).json()
    trip = client.post("/api/groups", json={"name": "Wyjazd", "kind": "trip"}).json()
    home_ja = client.get(f"/api/groups/{home['id']}/participants").json()[0]
    trip_ja = client.get(f"/api/groups/{trip['id']}/participants").json()[0]
    gabi = client.post(
        f"/api/groups/{home['id']}/participants",
        json={"display_name": "Gabi"},
    ).json()
    today = date.today().isoformat()
    month = today[:7]

    food = client.post(
        f"/api/groups/{home['id']}/expenses",
        json={
            "title": "Warzywa",
            "total_minor": 2500,
            "purchase_date": today,
            "category": "Zakupy spożywcze",
            "payer_participant_id": home_ja["id"],
        },
    )
    assert food.status_code == 201
    ticket = client.post(
        f"/api/groups/{trip['id']}/expenses",
        json={
            "title": "Bilet",
            "total_minor": 8000,
            "purchase_date": today,
            "category": "Transport",
            "payer_participant_id": trip_ja["id"],
        },
    )
    assert ticket.status_code == 201

    home_people = client.get(f"/api/groups/{home['id']}/participants").json()
    trip_people = client.get(f"/api/groups/{trip['id']}/participants").json()
    assert [person["display_name"] for person in home_people] == ["Ja", "Gabi"]
    assert [person["id"] for person in trip_people] == [trip_ja["id"]]
    assert gabi["id"] not in {person["id"] for person in trip_people}

    def totals(group_id: str) -> dict[str, int]:
        rows = client.get(
            f"/api/groups/{group_id}/expenses",
            params={"month": month},
        ).json()
        summed: dict[str, int] = {}
        for row in rows:
            summed[row["category"]] = (
                summed.get(row["category"], 0) + row["total_minor"]
            )
        return summed

    assert totals(home["id"]) == {"Zakupy spożywcze": 2500}
    assert totals(trip["id"]) == {"Transport": 8000}
    home_rows = client.get(f"/api/groups/{home['id']}/expenses").json()
    trip_rows = client.get(f"/api/groups/{trip['id']}/expenses").json()
    assert [row["title"] for row in home_rows] == ["Warzywa"]
    assert [row["title"] for row in trip_rows] == ["Bilet"]
    assert home_rows[0]["payer_participant_id"] == home_ja["id"]
    assert trip_rows[0]["payer_participant_id"] == trip_ja["id"]


def test_service_update_uses_version_and_keeps_groups_apart(
    db_session: Session,
) -> None:
    access = AccessContext(TEST_USER_ID)
    home = create_group(
        db_session,
        GroupCreate(name="Dom", kind="home", monthly_budget_minor=10000),
        access,
    )
    personal = create_group(
        db_session,
        GroupCreate(name="Osobiste", kind="personal"),
        access,
    )
    assert home.monthly_budget_minor == 10000
    assert personal.monthly_budget_minor is None
    assert personal.kind == "personal"
    assert [
        person.display_name for person in list_participants(db_session, home.id, access)
    ] == ["Ja"]
    assert (
        list_participants(db_session, home.id, access)[0].id
        != list_participants(db_session, personal.id, access)[0].id
    )

    saved = update_group(
        db_session,
        home.id,
        GroupUpdate(
            name="Nasz dom",
            kind="home",
            monthly_budget_minor=None,
            version=home.version,
        ),
        access,
    )
    assert saved.name == "Nasz dom"
    assert saved.monthly_budget_minor is None
    assert saved.version == 2
    with pytest.raises(Conflict, match=GROUP_VERSION_CONFLICT):
        update_group(
            db_session,
            home.id,
            GroupUpdate(
                name="Inna",
                kind="trip",
                monthly_budget_minor=50,
                version=1,
            ),
            access,
        )
    assert {group.name for group in list_groups(db_session, access)} == {
        "Nasz dom",
        "Osobiste",
    }
    with pytest.raises(NotFound):
        list_expenses(db_session, uuid4(), access, None)


def test_database_rejects_non_positive_budget_and_unknown_kind(
    db_session: Session,
) -> None:
    group_id = uuid4()
    db_session.execute(
        text(
            "INSERT INTO groups (id, name, kind, monthly_budget_minor) "
            "VALUES (:id, 'Dom', 'personal', NULL)"
        ),
        {"id": group_id},
    )
    db_session.flush()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO groups (id, name, kind, monthly_budget_minor) "
                "VALUES (:id, 'Dom', 'home', 0)"
            ),
            {"id": uuid4()},
        )
        db_session.flush()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.execute(
            text("INSERT INTO groups (id, name, kind) VALUES (:id, 'Dom', 'work')"),
            {"id": uuid4()},
        )
        db_session.flush()


def test_second_session_loses_the_same_group_version(
    clean_database: None, engine: Engine
) -> None:
    del clean_database
    access = AccessContext(TEST_USER_ID)
    with Session(engine) as setup:
        group = create_group(setup, GroupCreate(name="Dom"), access)
        setup.commit()
        group_id = group.id

    winner = Session(engine)
    loser = Session(engine)
    try:
        saved = update_group(
            winner,
            group_id,
            GroupUpdate(
                name="Wygrany",
                kind="home",
                monthly_budget_minor=100,
                version=1,
            ),
            access,
        )
        winner.commit()
        assert saved.version == 2
        with pytest.raises(Conflict, match=GROUP_VERSION_CONFLICT):
            update_group(
                loser,
                group_id,
                GroupUpdate(
                    name="Przegrany",
                    kind="trip",
                    monthly_budget_minor=50,
                    version=1,
                ),
                access,
            )
    finally:
        winner.rollback()
        loser.rollback()
        winner.close()
        loser.close()

    with Session(engine) as check:
        stored = check.get(Group, group_id)
        assert stored is not None
        assert stored.name == "Wygrany"
        assert stored.kind == "home"
        assert stored.monthly_budget_minor == 100
        assert stored.version == 2


def test_schema_still_rejects_a_float_budget() -> None:
    with pytest.raises(ValidationError):
        GroupCreate(name="Dom", monthly_budget_minor=10.5)
