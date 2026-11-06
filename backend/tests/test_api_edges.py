from datetime import date, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

MAX_MINOR = 99_999_999_999


def _household(client: TestClient, name: str = "Dom") -> tuple[str, str]:
    group = client.post("/api/groups", json={"name": name}).json()
    people = client.get(f"/api/groups/{group['id']}/participants").json()
    payer = next(person for person in people if person["display_name"] == "Ja")
    return group["id"], payer["id"]


def _expense(title: str, payer_id: str, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": title,
        "total_minor": 100,
        "purchase_date": date.today().isoformat(),
        "category": "Transport",
        "payer_participant_id": payer_id,
    }
    payload.update(overrides)
    return payload


def test_invalid_json_missing_fields_and_wrong_types(client: TestClient) -> None:
    group_id, payer_id = _household(client)
    invalid = client.post(
        f"/api/groups/{group_id}/expenses",
        content=b"{",
        headers={"content-type": "application/json"},
    )
    assert invalid.status_code == 422

    missing = client.post(f"/api/groups/{group_id}/expenses", json={})
    assert missing.status_code == 422

    today = date.today().isoformat()
    base = {
        "title": "Bilet",
        "purchase_date": today,
        "category": "Transport",
        "payer_participant_id": payer_id,
    }
    for amount in ("100", True, 1.5):
        response = client.post(
            f"/api/groups/{group_id}/expenses",
            json={**base, "total_minor": amount},
        )
        assert response.status_code == 422

    extra = client.post(
        f"/api/groups/{group_id}/expenses",
        json={**_expense("Bilet", payer_id), "note": "nie"},
    )
    assert extra.status_code == 422

    blank = client.post(
        f"/api/groups/{group_id}/expenses",
        json=_expense("   ", payer_id),
    )
    assert blank.status_code == 422
    too_long = client.post(
        f"/api/groups/{group_id}/expenses",
        json=_expense("ą" * 201, payer_id),
    )
    assert too_long.status_code == 422
    assert "najwyżej 200" in str(too_long.json()["detail"])

    malformed = client.get("/api/groups/nie-uuid/expenses")
    assert malformed.status_code == 422
    future = client.post(
        f"/api/groups/{group_id}/expenses",
        json=_expense(
            "Jutro",
            payer_id,
            purchase_date=(date.today() + timedelta(days=1)).isoformat(),
        ),
    )
    assert future.status_code == 422
    assert future.json()["detail"] == "Data nie może być późniejsza niż dzisiaj."


def test_boundary_amounts_and_unicode_titles_round_trip(client: TestClient) -> None:
    group_id, payer_id = _household(client)
    created = client.post(
        f"/api/groups/{group_id}/expenses",
        json=_expense("🍕 Żółć", payer_id, total_minor=1),
    )
    assert created.status_code == 201
    assert created.json()["title"] == "🍕 Żółć"
    assert created.json()["total_minor"] == 1

    long_title = "ą" * 200
    long = client.post(
        f"/api/groups/{group_id}/expenses",
        json=_expense(long_title, payer_id, total_minor=MAX_MINOR),
    )
    assert long.status_code == 201
    assert long.json()["title"] == long_title
    assert long.json()["total_minor"] == MAX_MINOR

    over = client.post(
        f"/api/groups/{group_id}/expenses",
        json=_expense("Za dużo", payer_id, total_minor=MAX_MINOR + 1),
    )
    assert over.status_code == 422
    stored = client.get(f"/api/groups/{group_id}/expenses")
    assert "Za dużo" not in [item["title"] for item in stored.json()]


def test_other_group_ids_do_not_reveal_or_change_expenses(client: TestClient) -> None:
    home_id, home_payer = _household(client, "Dom")
    trip_id, trip_payer = _household(client, "Wyjazd")
    created = client.post(
        f"/api/groups/{trip_id}/expenses",
        json=_expense("Bilet", trip_payer, total_minor=1250),
    )
    assert created.status_code == 201
    expense_id = created.json()["id"]

    stolen = client.put(
        f"/api/groups/{home_id}/expenses/{expense_id}",
        json={**_expense("Podmiana", home_payer), "version": 1},
    )
    assert stolen.status_code == 404
    removed = client.delete(f"/api/groups/{home_id}/expenses/{expense_id}?version=1")
    assert removed.status_code == 404
    unknown = client.put(
        f"/api/groups/{home_id}/expenses/{uuid4()}",
        json={**_expense("Brak", home_payer), "version": 1},
    )
    assert unknown.status_code == 404

    trip_rows = client.get(f"/api/groups/{trip_id}/expenses").json()
    assert [row["title"] for row in trip_rows] == ["Bilet"]
    assert trip_rows[0]["total_minor"] == 1250
    assert client.get(f"/api/groups/{home_id}/expenses").json() == []


def test_month_filter_keeps_the_boundary_day_in_its_own_month(
    client: TestClient,
) -> None:
    group_id, payer_id = _household(client)
    first = date.today().replace(day=1)
    previous = first - timedelta(days=1)
    for title, day in (("Ostatni", previous), ("Pierwszy", first)):
        response = client.post(
            f"/api/groups/{group_id}/expenses",
            json=_expense(title, payer_id, purchase_date=day.isoformat()),
        )
        assert response.status_code == 201

    def titles(month: str) -> list[str]:
        response = client.get(
            f"/api/groups/{group_id}/expenses",
            params={"month": month},
        )
        assert response.status_code == 200
        return [row["title"] for row in response.json()]

    assert titles(f"{previous.year:04d}-{previous.month:02d}") == ["Ostatni"]
    assert titles(f"{first.year:04d}-{first.month:02d}") == ["Pierwszy"]
    assert (
        client.get(
            f"/api/groups/{group_id}/expenses",
            params={"month": "2026-00"},
        ).status_code
        == 422
    )
