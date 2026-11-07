from datetime import date

from fastapi.testclient import TestClient


def test_balances_include_older_and_retired_people_but_exclude_voids(
    client: TestClient,
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    guest = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()[
        "id"
    ]
    zero = client.post(f"{root}/participants", json={"display_name": "Ola"}).json()[
        "id"
    ]
    payload = {
        "title": "Bilet",
        "purchase_date": date(2020, 1, 1).isoformat(),
        "category": "Transport",
        "total_minor": 101,
        "payer_participant_id": payer,
        "participant_ids": [guest, payer],
    }
    assert client.post(f"{root}/expenses", json=payload).status_code == 201
    canceled = client.post(f"{root}/expenses", json=payload).json()
    assert (
        client.delete(f"{root}/expenses/{canceled['id']}?version=1").status_code == 204
    )
    assert (
        client.post(f"{root}/participants/{guest}/retire?version=1").status_code == 200
    )

    response = client.get(f"{root}/balances")
    assert response.status_code == 200
    data = response.json()
    people = {row["participant_id"]: row for row in data["balances"]}
    assert {person: row["balance_minor"] for person, row in people.items()} == {
        payer: "51",
        guest: "-51",
        zero: "0",
    }
    assert people[guest]["retired"] is True
    assert data["transfers"] == [
        {"from_participant_id": guest, "to_participant_id": payer, "amount_minor": "51"}
    ]
