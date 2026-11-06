from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from expense_tracker.services import equal_amounts


@pytest.mark.parametrize(
    ("total", "count", "expected"),
    [
        (100, 3, [34, 33, 33]),
        (2, 4, [1, 1, 0, 0]),
        (99_999_999_999, 2, [50_000_000_000, 49_999_999_999]),
        (30, 3, [10, 10, 10]),
    ],
)
def test_equal_amounts(total: int, count: int, expected: list[int]) -> None:
    amounts = equal_amounts(total, count)
    assert amounts == expected
    assert sum(amounts) == total


def test_expense_split_create_update_read(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    a = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()["id"]
    b = client.post(f"{root}/participants", json={"display_name": "Bartek"}).json()[
        "id"
    ]
    ids = [person["id"] for person in client.get(f"{root}/participants").json()]
    payload = {
        "title": "Zakupy",
        "total_minor": 101,
        "purchase_date": date.today().isoformat(),
        "category": "Pozostałe",
        "payer_participant_id": payer,
    }
    response = client.post(f"{root}/expenses", json=payload)
    assert response.status_code == 201
    created = response.json()
    assert created["split_mode"] == "equal"
    assert [row["participant_id"] for row in created["participants"]] == ids
    assert [row["allocation_order"] for row in created["participants"]] == [0, 1, 2]
    assert [row["amount_minor"] for row in created["equal_shares"]] == [34, 34, 33]
    url = f"{root}/expenses/{created['id']}"

    response = client.put(
        url, json={**payload, "version": 1, "participant_ids": [b, a]}
    )
    assert response.status_code == 200
    edited = response.json()
    assert edited["payer_participant_id"] == payer
    assert edited["equal_shares"] == [
        {"participant_id": b, "amount_minor": 51},
        {"participant_id": a, "amount_minor": 50},
    ]
    assert client.get(url).json() == edited
    assert client.get(f"{root}/expenses").json() == [edited]

    assert client.post(f"{root}/participants/{b}/retire?version=1").status_code == 200
    assert client.get(url).json() == edited
    response = client.put(url, json={**payload, "version": 2, "total_minor": 1})
    assert response.status_code == 200
    assert response.json()["equal_shares"] == [
        {"participant_id": b, "amount_minor": 1},
        {"participant_id": a, "amount_minor": 0},
    ]


def test_invalid_split_leaves_expense_and_participants_unchanged(
    client: TestClient,
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    other = client.post("/api/groups", json={"name": "Wyjazd"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    foreign = client.get(f"/api/groups/{other['id']}/participants").json()[0]["id"]
    retired = client.post(f"{root}/participants", json={"display_name": "Ela"}).json()[
        "id"
    ]
    assert (
        client.post(f"{root}/participants/{retired}/retire?version=1").status_code
        == 200
    )
    payload = {
        "title": "Zakupy",
        "total_minor": 101,
        "purchase_date": date.today().isoformat(),
        "category": "Pozostałe",
        "payer_participant_id": payer,
    }
    created = client.post(f"{root}/expenses", json=payload).json()
    url = f"{root}/expenses/{created['id']}"
    assert (
        client.get(f"/api/groups/{other['id']}/expenses/{created['id']}").status_code
        == 404
    )
    for invalid in (
        {"participant_ids": []},
        {"participant_ids": [payer, payer]},
        {"participant_ids": [foreign]},
        {"participant_ids": [retired]},
        {"participant_ids": [str(uuid4())]},
        {"split_mode": "items"},
        {"total_minor": 1.5},
    ):
        assert (
            client.put(url, json={**payload, "version": 1, **invalid}).status_code
            == 422
        )
        assert client.get(url).json() == created

    payload.pop("payer_participant_id")
    assert (
        client.post(
            f"{root}/expenses",
            json={
                **payload,
                "payer_name": "Nowy płatnik",
                "participant_ids": [foreign],
            },
        ).status_code
        == 422
    )
    assert [person["id"] for person in client.get(f"{root}/participants").json()] == [
        payer
    ]
