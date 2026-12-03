from base64 import b64encode
from datetime import date
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from conftest import CSRF, TEST_PASSWORD
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from expense_tracker.errors import InvalidData
from expense_tracker.main import app
from expense_tracker.models import GroupMembership
from expense_tracker.services import item_split_shares


def test_item_shares_cover_remainders_discounts_and_single_person_items() -> None:
    assert item_split_shares([100], [[0, 1, 2]], 3, 100) == [34, 33, 33]
    assert item_split_shares([2500], [[1]], 3, 2500) == [0, 2500, 0]
    assert item_split_shares([1, 1, 1], [[0, 1], [0, 1], [0, 1]], 2, 3) == [3, 0]
    # 100 for the first person and 200 shared: item totals 200 and 100.
    # A 50 grosz discount leaves 33 and 17; the extra grosz follows the larger remainder.
    assert item_split_shares([100, 200], [[0], [0, 1]], 2, 250) == [167, 83]
    assert item_split_shares([100, 200], [[0], [1, 0]], 2, 330) == [220, 110]
    assert item_split_shares([1, 1], [[0], [1]], 2, 3) == [2, 1]
    assert item_split_shares([101], [[1, 0]], 2, 101) == [51, 50]
    assert item_split_shares([100], [[0]], 1, 90) == [90]
    # Three people, 50 grosz discount. The tied remainder goes to the earlier person.
    assert item_split_shares([100, 200, 100], [[0], [0, 1], [2]], 3, 350) == [
        175,
        87,
        88,
    ]
    # A person with no items receives none of the discount.
    assert item_split_shares([100], [[0]], 2, 90) == [90, 0]
    # A discount larger than one person's items still stays non-negative.
    assert item_split_shares([1, 100], [[0], [1]], 2, 1) == [0, 1]
    shares = item_split_shares([10, 10], [[0], [1, 2]], 3, 20)
    assert shares == [10, 5, 5]
    assert sum(shares) == 20


@pytest.mark.parametrize(
    ("amounts", "assignees", "count", "total"),
    [
        ([], [], 1, 100),
        ([100], [[]], 1, 100),
        ([100], [[0, 0]], 1, 100),
        ([100], [[2]], 2, 100),
        ([0], [[0]], 1, 100),
        ([-1], [[0]], 1, 100),
        ([100, 50], [[0]], 1, 150),
    ],
)
def test_item_shares_reject_incomplete_assignments(
    amounts: list[int], assignees: list[list[int]], count: int, total: int
) -> None:
    with pytest.raises(InvalidData):
        item_split_shares(amounts, assignees, count, total)


def _png() -> str:
    output = BytesIO()
    Image.new("RGB", (8, 8)).save(output, format="PNG")
    return b64encode(output.getvalue()).decode()


def _items() -> list[dict[str, object]]:
    return [
        {"name": "Chleb", "amount_minor": 100, "category": "Zakupy spożywcze"},
        {"name": "Mleko", "amount_minor": 200, "category": "Zakupy spożywcze"},
    ]


def test_item_split_is_stored_edited_and_used_by_balances(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    ala = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()["id"]
    expense = {
        "title": "Zakupy",
        "total_minor": 250,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": payer,
        "split_mode": "items",
        "participant_ids": [payer, ala],
        "item_assignments": [
            {"participant_ids": [payer]},
            {"participant_ids": [ala, payer]},
        ],
    }
    items = _items()
    items[1]["category"] = "Przyjemności"
    created = client.post(
        f"{root}/expenses/with-receipt",
        json={"expense": expense, "image_base64": _png(), "items": items},
    )
    assert created.status_code == 201, created.text
    saved = created.json()
    assert saved["split_mode"] == "items"
    assert saved["item_assignments"] == [
        {"position": 0, "participant_ids": [payer]},
        {"position": 1, "participant_ids": [payer, ala]},
    ]
    assert saved["equal_shares"] == [
        {"participant_id": payer, "amount_minor": 167},
        {"participant_id": ala, "amount_minor": 83},
    ]
    assert sum(row["amount_minor"] for row in saved["equal_shares"]) == 250
    summary = client.get(
        f"{root}/expenses/summary", params={"month": expense["purchase_date"][:7]}
    )
    assert summary.status_code == 200
    assert summary.json() == {
        "count": 1,
        "total_minor": "250",
        "paid_by_me_minor": "250",
        "category_totals": {"Zakupy spożywcze": "83", "Przyjemności": "167"},
    }
    url = f"{root}/expenses/{saved['id']}"
    assert client.get(url).json()["item_assignments"] == saved["item_assignments"]

    balances = client.get(f"{root}/balances").json()
    assert {
        row["participant_id"]: row["balance_minor"] for row in balances["balances"]
    }[payer] == "83"
    assert {
        row["participant_id"]: row["balance_minor"] for row in balances["balances"]
    }[ala] == "-83"

    same_items = client.put(
        url,
        json={**expense, "version": saved["version"], "title": "Zakupy poprawione"},
    )
    assert same_items.status_code == 200, same_items.text
    assert same_items.json()["equal_shares"] == saved["equal_shares"]
    assert same_items.json()["item_assignments"] == saved["item_assignments"]

    moved = client.put(
        url,
        json={
            **expense,
            "version": same_items.json()["version"],
            "total_minor": 300,
            "item_assignments": [
                {"participant_ids": [ala]},
                {"participant_ids": [ala]},
            ],
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["equal_shares"] == [
        {"participant_id": payer, "amount_minor": 0},
        {"participant_id": ala, "amount_minor": 300},
    ]
    assert moved.json()["item_assignments"] == [
        {"position": 0, "participant_ids": [ala]},
        {"position": 1, "participant_ids": [ala]},
    ]
    after_move = {
        row["participant_id"]: row["balance_minor"]
        for row in client.get(f"{root}/balances").json()["balances"]
    }
    assert after_move[payer] == "300"
    assert after_move[ala] == "-300"

    blocked = client.put(
        url,
        json={
            **expense,
            "version": moved.json()["version"],
            "split_mode": "equal",
            "total_minor": 250,
            "item_assignments": None,
        },
    )
    assert blocked.status_code == 422
    assert client.get(url).json()["split_mode"] == "items"

    equal = {
        key: value
        for key, value in expense.items()
        if key not in {"split_mode", "item_assignments"}
    }
    switched = client.put(
        url,
        json={
            **equal,
            "version": moved.json()["version"],
            "split_mode": "equal",
            "total_minor": 300,
        },
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["split_mode"] == "equal"
    assert switched.json()["item_assignments"] == []
    assert [row["amount_minor"] for row in switched.json()["equal_shares"]] == [
        150,
        150,
    ]

    back = client.put(
        url,
        json={**expense, "version": switched.json()["version"], "total_minor": 250},
    )
    assert back.status_code == 200, back.text
    other = client.post(
        f"{root}/expenses",
        json={
            "title": "Bilet",
            "total_minor": 100,
            "category": "Transport",
            "purchase_date": date.today().isoformat(),
            "payer_participant_id": ala,
            "participant_ids": [payer, ala],
        },
    )
    assert other.status_code == 201, other.text
    combined = {
        row["participant_id"]: row["balance_minor"]
        for row in client.get(f"{root}/balances").json()["balances"]
    }
    # Item shares 167/83 plus an equal 50/50 paid by Ala.
    assert combined[payer] == "33"
    assert combined[ala] == "-33"

    assert client.delete(f"{url}?version={back.json()['version']}").status_code == 204
    voided = client.get(url).json()
    assert voided["status"] == "voided"
    assert voided["item_assignments"] == back.json()["item_assignments"]
    remaining = {
        row["participant_id"]: row["balance_minor"]
        for row in client.get(f"{root}/balances").json()["balances"]
    }
    assert remaining[payer] == "-50"
    assert remaining[ala] == "50"


def test_item_split_validation_keeps_existing_data(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    other = client.post("/api/groups", json={"name": "Wyjazd"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    ala = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()["id"]
    foreign = client.get(f"/api/groups/{other['id']}/participants").json()[0]["id"]
    expense = {
        "title": "Zakupy",
        "total_minor": 300,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": payer,
        "split_mode": "items",
        "participant_ids": [payer, ala],
        "item_assignments": [
            {"participant_ids": [payer, ala]},
            {"participant_ids": [ala]},
        ],
    }
    items = _items()
    upload = {"expense": expense, "image_base64": _png(), "items": items}
    created = client.post(f"{root}/expenses/with-receipt", json=upload)
    assert created.status_code == 201, created.text
    saved = created.json()
    url = f"{root}/expenses/{saved['id']}"
    assert (
        client.post(
            f"{root}/expenses",
            json={**expense, "item_assignments": [{"participant_ids": [payer]}]},
        ).status_code
        == 422
    )
    for invalid_expense, invalid_items in (
        ({**expense, "item_assignments": [{"participant_ids": [payer]}]}, items),
        (
            {
                **expense,
                "item_assignments": [
                    {"participant_ids": [ala]},
                    {"participant_ids": [foreign]},
                ],
            },
            items,
        ),
        (
            {
                **expense,
                "participant_ids": [payer],
                "item_assignments": [
                    {"participant_ids": [payer]},
                    {"participant_ids": [ala]},
                ],
            },
            items,
        ),
        (
            {**expense, "total_minor": 100},
            [
                {"name": "Nic", "amount_minor": 0, "category": "Pozostałe"},
                {"name": "Też nic", "amount_minor": 0, "category": "Pozostałe"},
            ],
        ),
        ({**expense, "participant_ids": [foreign, payer]}, items),
    ):
        assert (
            client.post(
                f"{root}/expenses/with-receipt",
                json={
                    "expense": invalid_expense,
                    "image_base64": _png(),
                    "items": invalid_items,
                },
            ).status_code
            == 422
        )
        assert (
            client.put(
                url,
                json={
                    **invalid_expense,
                    "version": saved["version"],
                    "items": invalid_items,
                },
            ).status_code
            == 422
        )
        assert client.get(url).json() == saved
    assert [row["id"] for row in client.get(f"{root}/expenses").json()] == [saved["id"]]
    plain = expense.copy()
    plain.pop("payer_participant_id")
    assert (
        client.post(
            f"{root}/expenses",
            json={**plain, "payer_name": "Nowy"},
        ).status_code
        == 422
    )
    assert [
        person["display_name"] for person in client.get(f"{root}/participants").json()
    ] == [
        "Ja",
        "Ala",
    ]


def test_item_split_requires_group_membership_and_edit_rights(
    client: TestClient, engine: Engine
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    ala = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()["id"]
    expense = {
        "title": "Zakupy",
        "total_minor": 300,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": payer,
        "split_mode": "items",
        "participant_ids": [payer, ala],
        "item_assignments": [
            {"participant_ids": [payer]},
            {"participant_ids": [ala]},
        ],
    }
    upload = {"expense": expense, "image_base64": _png(), "items": _items()}
    outsider = TestClient(app, base_url="https://testserver", headers=CSRF)
    with outsider:
        login = {"email": "item-split@example.org", "password": TEST_PASSWORD}
        user = outsider.post(
            "/api/auth/register", json={**login, "display_name": "Gość"}
        ).json()
        assert outsider.post("/api/auth/login", json=login).status_code == 200
        assert (
            outsider.post(f"{root}/expenses/with-receipt", json=upload).status_code
            == 404
        )
        created = client.post(f"{root}/expenses/with-receipt", json=upload)
        assert created.status_code == 201, created.text
        saved = created.json()
        url = f"{root}/expenses/{saved['id']}"
        assert outsider.get(url).status_code == 404
        assert outsider.put(url, json={**expense, "version": 1}).status_code == 404
        member = client.post(
            f"{root}/participants", json={"display_name": "Gość"}
        ).json()
        with Session(engine) as db, db.begin():
            db.add(
                GroupMembership(
                    group_id=UUID(group["id"]),
                    user_id=UUID(user["id"]),
                    participant_id=UUID(member["id"]),
                )
            )
        assert outsider.get(url).json()["can_edit"] is False
        assert outsider.put(url, json={**expense, "version": 1}).status_code == 403
        assert client.get(url).json() == saved
        assert client.get(f"/api/groups/{uuid4()}/balances").status_code == 404


def test_payer_outside_item_split_is_credited_in_full(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    ja = client.get(f"{root}/participants").json()[0]["id"]
    ala = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()["id"]
    bartek = client.post(
        f"{root}/participants", json={"display_name": "Bartek"}
    ).json()["id"]
    created = client.post(
        f"{root}/expenses/with-receipt",
        json={
            "expense": {
                "title": "Sklep",
                "total_minor": 250,
                "category": "Pozostałe",
                "purchase_date": date.today().isoformat(),
                "payer_participant_id": bartek,
                "split_mode": "items",
                "participant_ids": [ja, ala],
                "item_assignments": [
                    {"participant_ids": [ja]},
                    {"participant_ids": [ala, ja]},
                ],
            },
            "image_base64": _png(),
            "items": _items(),
        },
    )
    assert created.status_code == 201, created.text
    shares = {
        row["participant_id"]: row["amount_minor"]
        for row in created.json()["equal_shares"]
    }
    assert shares == {ja: 167, ala: 83}
    balances = {
        row["participant_id"]: row["balance_minor"]
        for row in client.get(f"{root}/balances").json()["balances"]
    }
    assert balances == {ja: "-167", ala: "-83", bartek: "250"}


def test_retired_item_split_participant_stays_in_history(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    ja = client.get(f"{root}/participants").json()[0]["id"]
    ala = client.post(f"{root}/participants", json={"display_name": "Ala"}).json()["id"]
    expense = {
        "title": "Sklep",
        "total_minor": 250,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": ja,
        "split_mode": "items",
        "participant_ids": [ja, ala],
        "item_assignments": [
            {"participant_ids": [ja]},
            {"participant_ids": [ala, ja]},
        ],
    }
    created = client.post(
        f"{root}/expenses/with-receipt",
        json={"expense": expense, "image_base64": _png(), "items": _items()},
    )
    assert created.status_code == 201, created.text
    saved = created.json()
    assert client.post(f"{root}/participants/{ala}/retire?version=1").status_code == 200
    balances = {
        row["participant_id"]: row
        for row in client.get(f"{root}/balances").json()["balances"]
    }
    assert balances[ja]["balance_minor"] == "83"
    assert balances[ala]["balance_minor"] == "-83"
    assert balances[ala]["retired"] is True
    edited = client.put(
        f"{root}/expenses/{saved['id']}",
        json={**expense, "version": saved["version"], "title": "Po wycofaniu"},
    )
    assert edited.status_code == 200, edited.text
    assert {
        row["participant_id"]: row["amount_minor"]
        for row in edited.json()["equal_shares"]
    } == {ja: 167, ala: 83}
    rejected = client.post(
        f"{root}/expenses/with-receipt",
        json={
            "expense": expense,
            "image_base64": _png(),
            "items": _items(),
        },
    )
    assert rejected.status_code == 422
    assert client.get(f"{root}/expenses/{saved['id']}").json()["title"] == (
        "Po wycofaniu"
    )


def test_item_split_rejects_non_integer_money(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    expense = {
        "title": "Sklep",
        "total_minor": 300,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": payer,
        "split_mode": "items",
        "participant_ids": [payer],
        "item_assignments": [
            {"participant_ids": [payer]},
            {"participant_ids": [payer]},
        ],
    }
    created = client.post(
        f"{root}/expenses/with-receipt",
        json={"expense": expense, "image_base64": _png(), "items": _items()},
    )
    assert created.status_code == 201, created.text
    saved = created.json()
    url = f"{root}/expenses/{saved['id']}"
    items = _items()
    for body in (
        {**expense, "version": saved["version"], "total_minor": 300.0, "items": items},
        {**expense, "version": saved["version"], "total_minor": 300.5, "items": items},
        {**expense, "version": saved["version"], "total_minor": True, "items": items},
        {**expense, "version": saved["version"], "total_minor": "300", "items": items},
        {
            **expense,
            "version": saved["version"],
            "items": [{**items[0], "amount_minor": 100.5}, items[1]],
        },
        {
            **expense,
            "version": saved["version"],
            "items": [{**items[0], "amount_minor": "100"}, items[1]],
        },
    ):
        assert client.put(url, json=body).status_code == 422
        assert client.get(url).json() == saved
