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
    payer = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "Ja"},
    ).json()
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
    payer = client.post(
        f"/api/groups/{group['id']}/participants",
        json={"display_name": "Ja"},
    ).json()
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
