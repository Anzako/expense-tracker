from datetime import date, timedelta
from uuid import uuid4

from conftest import CSRF
from fastapi.testclient import TestClient

from expense_tracker.main import app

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


def test_expense_period_search_and_totals(client: TestClient) -> None:
    group_id, payer_id = _household(client)
    root = f"/api/groups/{group_id}"
    guest = client.post(f"{root}/participants", json={"display_name": "Marta Kowalska"})
    assert guest.status_code == 201
    path = f"{root}/expenses"
    for title, day, payer, amount in (
        ("Bilet kolejowy", "2023-12-31", payer_id, 501),
        ("Nocleg", "2024-01-01", guest.json()["id"], 1200),
        ("Bilet 100%", "2024-12-31", payer_id, 700),
        ("Bilet anulowany", "2024-12-31", payer_id, 900),
    ):
        created = client.post(
            path, json=_expense(title, payer, purchase_date=day, total_minor=amount)
        )
        assert created.status_code == 201
    assert client.delete(f"{path}/{created.json()['id']}?version=1").status_code == 204

    def check(
        params: dict[str, str | int], titles: list[str], count: int, total: int
    ) -> None:
        response = client.get(path, params=params)
        assert response.status_code == 200
        assert [item["title"] for item in response.json()] == titles
        assert all(type(item["total_minor"]) is int for item in response.json())
        assert response.headers["X-Total-Count"] == str(count)
        assert response.headers["X-Total-Minor"] == str(total)

    check({}, ["Bilet 100%", "Nocleg", "Bilet kolejowy"], 3, 2401)
    check({"year": "2024"}, ["Bilet 100%", "Nocleg"], 2, 1900)
    check({"month": "2024-12"}, ["Bilet 100%"], 1, 700)
    check({"q": "  BiLeT  ", "limit": 1}, ["Bilet 100%"], 2, 1201)
    check({"q": "bilet", "limit": 1, "offset": 1}, ["Bilet kolejowy"], 2, 1201)
    check({"q": "bilet", "limit": 1, "offset": 2}, [], 2, 1201)
    check({"q": "  MARTA  ", "year": "2024"}, ["Nocleg"], 1, 1200)
    check({"q": "marta", "month": "2024-12"}, [], 0, 0)
    check({"q": "%"}, ["Bilet 100%"], 1, 700)
    check({"q": "  "}, ["Bilet 100%", "Nocleg", "Bilet kolejowy"], 3, 2401)

    assert (
        client.get(path, params={"month": "2024-12", "year": "2024"}).status_code == 400
    )
    for params in ({"year": "0000"}, {"limit": 501}, {"limit": 0}, {"offset": -1}):
        assert client.get(path, params=params).status_code == 422

    summary = client.get(f"{path}/summary")
    assert summary.status_code == 200
    assert summary.json() == {
        "count": 3,
        "total_minor": "2401",
        "paid_by_me_minor": "1201",
        "category_totals": {"Transport": "2401"},
    }

    with TestClient(app, base_url="https://testserver", headers=CSRF) as outsider:
        credentials = {
            "email": "outside@example.org",
            "password": "passphrase-for-outside-test",
        }
        assert (
            outsider.post(
                "/api/auth/register", json={**credentials, "display_name": "Gość"}
            ).status_code
            == 201
        )
        assert outsider.post("/api/auth/login", json=credentials).status_code == 200
        assert (
            outsider.post("/api/groups", json={"name": "Inna grupa"}).status_code == 201
        )
        assert outsider.get(path, params={"q": "bilet"}).status_code == 404
        assert outsider.get(f"{path}/summary").status_code == 404
