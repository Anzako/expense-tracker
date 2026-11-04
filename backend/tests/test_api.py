from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from expense_tracker.main import app


def test_failed_commit_returns_error_and_stores_nothing(
    clean_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del clean_database

    def fail_commit(self: Session) -> None:
        raise RuntimeError("commit failed")

    monkeypatch.setattr(Session, "commit", fail_commit)
    with TestClient(app, raise_server_exceptions=False) as raw:
        response = raw.post("/api/groups", json={"name": "Niezatwierdzona"})
        assert response.status_code >= 500
        listed = raw.get("/api/groups")
        assert listed.status_code == 200
        assert listed.json() == []


def test_expense_is_stored_updated_and_deleted(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "  Dom  "}).json()
    assert group["name"] == "Dom"
    assert group["currency"] == "PLN"
    payer = next(
        person
        for person in client.get(f"/api/groups/{group['id']}/participants").json()
        if person["display_name"] == "Ja"
    )
    other = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "Gabi"},
    ).json()
    today = date.today().isoformat()
    created = client.post(
        f"/api/groups/{group['id']}/expenses",
        json={
            "title": "Warzywa",
            "total_minor": 6740,
            "purchase_date": today,
            "category": "Zakupy spożywcze",
            "payer_participant_id": payer["id"],
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["total_minor"] == 6740
    assert body["payer_display_name"] == "Ja"

    again = client.get(f"/api/groups/{group['id']}/expenses")
    assert again.status_code == 200
    assert again.json()[0]["id"] == body["id"]

    edited = client.put(
        f"/api/groups/{group['id']}/expenses/{body['id']}",
        json={
            "title": "Warzywa i owoce",
            "total_minor": 6800,
            "purchase_date": today,
            "category": "Transport",
            "payer_participant_id": other["id"],
        },
    )
    assert edited.status_code == 200
    assert edited.json()["title"] == "Warzywa i owoce"
    assert edited.json()["payer_display_name"] == "Gabi"
    assert edited.json()["version"] == 2

    removed = client.delete(f"/api/groups/{group['id']}/expenses/{body['id']}")
    assert removed.status_code == 204
    assert client.get(f"/api/groups/{group['id']}/expenses").json() == []


def test_month_filter(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom", "kind": "home"}).json()
    payer = next(
        person
        for person in client.get(f"/api/groups/{group['id']}/participants").json()
        if person["display_name"] == "Ja"
    )
    today = date.today()
    earlier = today.replace(day=1) - timedelta(days=1)
    for title, day in (("Teraz", today), ("Wtedy", earlier)):
        response = client.post(
            f"/api/groups/{group['id']}/expenses",
            json={
                "title": title,
                "total_minor": 100,
                "purchase_date": day.isoformat(),
                "category": "Pozostałe",
                "payer_participant_id": payer["id"],
            },
        )
        assert response.status_code == 201

    month = f"{today.year:04d}-{today.month:02d}"
    listed = client.get(f"/api/groups/{group['id']}/expenses", params={"month": month})
    assert [item["title"] for item in listed.json()] == ["Teraz"]
    invalid = client.get(
        f"/api/groups/{group['id']}/expenses", params={"month": "2026-13"}
    )
    assert invalid.status_code == 422


def test_invalid_amounts_names_and_foreign_payer_are_rejected(
    client: TestClient,
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    other = client.post("/api/groups", json={"name": "Wyjazd", "kind": "trip"}).json()
    payer = client.post(
        f"/api/groups/{other['id']}/participants",
        json={"display_name": "Gość"},
    ).json()
    base = {
        "title": "Bilet",
        "total_minor": 100,
        "purchase_date": date.today().isoformat(),
        "category": "Transport",
        "payer_participant_id": payer["id"],
    }
    for amount in (0, -1, 1.234):
        response = client.post(
            f"/api/groups/{group['id']}/expenses",
            json={**base, "total_minor": amount},
        )
        assert response.status_code == 422

    blank = client.post("/api/groups", json={"name": "   "})
    assert blank.status_code == 422
    foreign = client.post(f"/api/groups/{group['id']}/expenses", json=base)
    assert foreign.status_code == 422
    missing = client.get(f"/api/groups/{uuid4()}/expenses")
    assert missing.status_code == 404


def test_participant_names_retire_and_payer_by_name(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    other = client.post("/api/groups", json={"name": "Wyjazd"}).json()
    created = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "  Hania  "},
    )
    assert created.status_code == 201
    hania = created.json()
    duplicate = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "hania"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "W tej grupie jest już osoba o takiej nazwie."
    same_name_elsewhere = client.post(
        f"/api/groups/{other['id']}/participants",
        json={"display_name": "Hania"},
    )
    assert same_name_elsewhere.status_code == 201
    gabi = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "Gabi"},
    ).json()

    today = date.today().isoformat()
    reused = client.post(
        f"/api/groups/{group['id']}/expenses",
        json={
            "title": "Sok",
            "total_minor": 500,
            "purchase_date": today,
            "category": "Zakupy spożywcze",
            "payer_name": " HANIA ",
        },
    )
    assert reused.status_code == 201
    assert reused.json()["payer_participant_id"] == hania["id"]
    assert reused.json()["payer_display_name"] == "Hania"
    people = client.get(f"/api/groups/{group['id']}/participants").json()
    assert [person["display_name"] for person in people] == ["Ja", "Hania", "Gabi"]

    renamed_conflict = client.patch(
        f"/api/groups/{group['id']}/participants/{hania['id']}",
        json={"display_name": "gabi"},
    )
    assert renamed_conflict.status_code == 409
    renamed = client.patch(
        f"/api/groups/{group['id']}/participants/{hania['id']}",
        json={"display_name": "Hania Maria"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["display_name"] == "Hania Maria"

    foreign = client.post(
        f"/api/groups/{group['id']}/expenses",
        json={
            "title": "Obcy",
            "total_minor": 100,
            "purchase_date": today,
            "category": "Transport",
            "payer_participant_id": same_name_elsewhere.json()["id"],
        },
    )
    assert foreign.status_code == 422
    stolen = client.post(f"/api/groups/{other['id']}/participants/{hania['id']}/retire")
    assert stolen.status_code == 404

    retired = client.post(
        f"/api/groups/{group['id']}/participants/{hania['id']}/retire"
    )
    assert retired.status_code == 200
    assert retired.json()["retired_at"] is not None
    visible = client.get(f"/api/groups/{group['id']}/participants").json()
    assert [person["display_name"] for person in visible] == ["Ja", "Gabi"]
    still_named = client.get(f"/api/groups/{group['id']}/expenses").json()
    assert still_named[0]["payer_display_name"] == "Hania Maria"
    assert still_named[0]["payer_participant_id"] == hania["id"]

    restored = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "hania maria"},
    )
    assert restored.status_code == 200
    assert restored.json()["id"] == hania["id"]
    assert restored.json()["retired_at"] is None

    client.post(f"/api/groups/{group['id']}/participants/{gabi['id']}/retire")
    ja = next(
        person
        for person in client.get(f"/api/groups/{group['id']}/participants").json()
        if person["display_name"] == "Ja"
    )
    client.post(f"/api/groups/{group['id']}/participants/{ja['id']}/retire")
    last = client.post(f"/api/groups/{group['id']}/participants/{hania['id']}/retire")
    assert last.status_code == 422
    assert last.json()["detail"] == (
        "Nie można wycofać ostatniej aktywnej osoby w grupie."
    )

    fresh = client.post(
        f"/api/groups/{group['id']}/expenses",
        json={
            "title": "Bilet",
            "total_minor": 100,
            "purchase_date": today,
            "category": "Transport",
            "payer_name": "Beata   Maria",
        },
    )
    assert fresh.status_code == 201
    assert fresh.json()["payer_display_name"] == "Beata Maria"
    future = client.post(
        f"/api/groups/{group['id']}/expenses",
        json={
            "title": "Jutro",
            "total_minor": 100,
            "purchase_date": (date.today() + timedelta(days=1)).isoformat(),
            "category": "Transport",
            "payer_name": "Ola",
        },
    )
    assert future.status_code == 422
    names = [
        person["display_name"]
        for person in client.get(f"/api/groups/{group['id']}/participants").json()
    ]
    assert names == ["Hania Maria", "Beata Maria"]
    assert "Ola" not in names


def test_create_participant_documents_both_success_statuses() -> None:
    post = app.openapi()["paths"]["/api/groups/{group_id}/participants"]["post"]
    assert "200" in post["responses"]
    assert "201" in post["responses"]
