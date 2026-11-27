from contextlib import contextmanager
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from conftest import CSRF, TEST_PASSWORD
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from expense_tracker.errors import UnbalancedBalances
from expense_tracker.main import app
from expense_tracker.models import GroupMembership


class Member:
    def __init__(self, client: TestClient, user_id: str, participant_id: str) -> None:
        self.client = client
        self.user_id = user_id
        self.participant_id = participant_id


class Household:
    def __init__(
        self,
        group_id: str,
        owner_participant: str,
        ala: Member,
        bartek: Member,
        ola: Member,
        outsider: TestClient,
    ) -> None:
        self.group_id = group_id
        self.root = f"/api/groups/{group_id}"
        self.owner_participant = owner_participant
        self.ala = ala
        self.bartek = bartek
        self.ola = ola
        self.outsider = outsider


def _join(
    engine: Engine,
    owner: TestClient,
    group_id: str,
    email: str,
    name: str,
) -> Member:
    client = TestClient(app, base_url="https://testserver", headers=CSRF)
    client.__enter__()
    login = {"email": email, "password": TEST_PASSWORD}
    created = client.post(
        "/api/auth/register",
        json={**login, "display_name": name},
    )
    assert created.status_code == 201, created.text
    assert client.post("/api/auth/login", json=login).status_code == 200
    participant = owner.post(
        f"/api/groups/{group_id}/participants",
        json={"display_name": name},
    )
    assert participant.status_code == 201, participant.text
    with Session(engine) as db, db.begin():
        db.add(
            GroupMembership(
                group_id=UUID(group_id),
                user_id=UUID(created.json()["id"]),
                participant_id=UUID(participant.json()["id"]),
            )
        )
    return Member(client, created.json()["id"], participant.json()["id"])


@contextmanager
def open_household(engine: Engine, owner: TestClient):
    group = owner.post("/api/groups", json={"name": "Dom"}).json()
    group_id = group["id"]
    owner_participant = owner.get(f"/api/groups/{group_id}/participants").json()[0][
        "id"
    ]
    ala = _join(engine, owner, group_id, "ala@example.org", "Ala")
    bartek = _join(engine, owner, group_id, "bartek@example.org", "Bartek")
    ola = _join(engine, owner, group_id, "ola@example.org", "Ola")
    outsider = TestClient(app, base_url="https://testserver", headers=CSRF)
    outsider.__enter__()
    login = {"email": "outsider@example.org", "password": TEST_PASSWORD}
    assert (
        outsider.post(
            "/api/auth/register",
            json={**login, "display_name": "Obcy"},
        ).status_code
        == 201
    )
    assert outsider.post("/api/auth/login", json=login).status_code == 200
    home = Household(group_id, owner_participant, ala, bartek, ola, outsider)
    try:
        yield home
    finally:
        ala.client.__exit__(None, None, None)
        bartek.client.__exit__(None, None, None)
        ola.client.__exit__(None, None, None)
        outsider.__exit__(None, None, None)


def _expense(owner: TestClient, root: str, payer: str, people: list[str], total: int):
    created = owner.post(
        f"{root}/expenses",
        json={
            "title": "Zakupy",
            "category": "Pozostałe",
            "total_minor": total,
            "purchase_date": date.today().isoformat(),
            "payer_participant_id": payer,
            "participant_ids": people,
        },
    )
    assert created.status_code == 201, created.text


def _balances(client: TestClient, root: str) -> dict[str, str]:
    response = client.get(f"{root}/balances")
    assert response.status_code == 200, response.text
    return {
        row["participant_id"]: row["balance_minor"]
        for row in response.json()["balances"]
    }


def _pay(
    client: TestClient, root: str, payer: str, receiver: str, amount: int, **extra
):
    body = {
        "payer_user_id": payer,
        "receiver_user_id": receiver,
        "amount_minor": amount,
        "settled_on": date.today().isoformat(),
        **extra,
    }
    return client.post(f"{root}/settlements", json=body)


def test_partial_full_overpayment_and_permissions(
    client: TestClient, engine: Engine
) -> None:
    with open_household(engine, client) as home:
        _expense(
            client,
            home.root,
            home.bartek.participant_id,
            [home.ala.participant_id, home.bartek.participant_id],
            100,
        )
        assert _balances(client, home.root) == {
            home.owner_participant: "0",
            home.ala.participant_id: "-50",
            home.bartek.participant_id: "50",
            home.ola.participant_id: "0",
        }
        transfers = client.get(f"{home.root}/balances").json()["transfers"]
        assert transfers == [
            {
                "from_participant_id": home.ala.participant_id,
                "to_participant_id": home.bartek.participant_id,
                "amount_minor": "50",
            }
        ]

        assert home.outsider.get(f"{home.root}/settlements").status_code == 404
        assert (
            home.outsider.post(
                f"{home.root}/settlements",
                json={
                    "payer_user_id": home.ala.user_id,
                    "receiver_user_id": home.bartek.user_id,
                    "amount_minor": 20,
                    "settled_on": date.today().isoformat(),
                },
            ).status_code
            == 404
        )
        rejected = _pay(
            home.ola.client,
            home.root,
            home.ala.user_id,
            home.bartek.user_id,
            20,
        )
        assert rejected.status_code == 403
        assert "właściciel" in rejected.json()["detail"]

        partial = _pay(
            home.bartek.client,
            home.root,
            home.ala.user_id,
            home.bartek.user_id,
            20,
            note="część",
        )
        assert partial.status_code == 201, partial.text
        saved = partial.json()
        assert saved["amount_minor"] == "20"
        assert saved["note"] == "część"
        assert saved["payer_display_name"] == "Ala"
        assert saved["receiver_display_name"] == "Bartek"
        assert saved["created_by_user_id"] == home.bartek.user_id
        assert saved["can_cancel"] is True
        assert _balances(home.ala.client, home.root)[home.ala.participant_id] == "-30"
        assert _balances(client, home.root)[home.bartek.participant_id] == "30"

        over = _pay(
            home.ala.client, home.root, home.ala.user_id, home.bartek.user_id, 31
        )
        assert over.status_code == 422
        assert "0,30 zł" in over.json()["detail"]
        assert _balances(client, home.root)[home.ala.participant_id] == "-30"

        blank = _pay(
            client,
            home.root,
            home.ala.user_id,
            home.bartek.user_id,
            10,
            note="   ",
        )
        assert blank.status_code == 201, blank.text
        assert blank.json()["note"] is None
        assert _balances(client, home.root)[home.ala.participant_id] == "-20"

        listed = home.ola.client.get(f"{home.root}/settlements")
        assert listed.status_code == 200
        body = listed.json()
        assert body["actor_is_owner"] is False
        assert body["actor_user_id"] == home.ola.user_id
        assert [row["id"] for row in body["settlements"]] == [
            blank.json()["id"],
            saved["id"],
        ]
        assert all(row["can_cancel"] is False for row in body["settlements"])
        owner_list = client.get(f"{home.root}/settlements").json()
        assert owner_list["actor_is_owner"] is True
        assert all(row["can_cancel"] is True for row in owner_list["settlements"])

        same = _pay(client, home.root, home.ala.user_id, home.ala.user_id, 10)
        assert same.status_code == 422
        floated = _pay(client, home.root, home.ala.user_id, home.bartek.user_id, 10.5)
        assert floated.status_code == 422
        outsider_id = home.outsider.get("/api/auth/me").json()["id"]
        assert (
            _pay(client, home.root, outsider_id, home.bartek.user_id, 10).status_code
            == 422
        )
        extra = client.post(
            f"{home.root}/settlements",
            json={
                "group_id": str(uuid4()),
                "payer_user_id": home.ala.user_id,
                "receiver_user_id": home.bartek.user_id,
                "amount_minor": 10,
                "settled_on": date.today().isoformat(),
            },
        )
        assert extra.status_code == 422
        missing_csrf = client.post(
            f"{home.root}/settlements",
            headers={"X-CSRF-Protection": "0"},
            json={
                "payer_user_id": home.ala.user_id,
                "receiver_user_id": home.bartek.user_id,
                "amount_minor": 10,
                "settled_on": date.today().isoformat(),
            },
        )
        assert missing_csrf.status_code == 403
        assert _balances(client, home.root)[home.ala.participant_id] == "-20"

        rest = _pay(
            home.ala.client, home.root, home.ala.user_id, home.bartek.user_id, 20
        )
        assert rest.status_code == 201, rest.text
        assert _balances(client, home.root) == {
            home.owner_participant: "0",
            home.ala.participant_id: "0",
            home.bartek.participant_id: "0",
            home.ola.participant_id: "0",
        }
        assert client.get(f"{home.root}/balances").json()["transfers"] == []
        another = _pay(client, home.root, home.ala.user_id, home.bartek.user_id, 1)
        assert another.status_code == 422
        assert "nie jest teraz winien" in another.json()["detail"]

        denied = home.ola.client.post(
            f"{home.root}/settlements/{rest.json()['id']}/cancel"
        )
        assert denied.status_code == 403
        hidden = home.outsider.post(
            f"{home.root}/settlements/{rest.json()['id']}/cancel"
        )
        assert hidden.status_code == 404
        assert hidden.json()["detail"] == "Nie znaleziono grupy."
        other_group = client.post("/api/groups", json={"name": "Wyjazd"}).json()
        wrong_group = client.post(
            f"/api/groups/{other_group['id']}/settlements/{rest.json()['id']}/cancel"
        )
        assert wrong_group.status_code == 404
        assert wrong_group.json()["detail"] == "Nie znaleziono spłaty."

        canceled = home.ala.client.post(
            f"{home.root}/settlements/{rest.json()['id']}/cancel"
        )
        assert canceled.status_code == 200, canceled.text
        assert canceled.json()["canceled_at"] is not None
        assert canceled.json()["can_cancel"] is False
        assert _balances(client, home.root)[home.ala.participant_id] == "-20"
        assert _balances(client, home.root)[home.bartek.participant_id] == "20"
        again = client.post(f"{home.root}/settlements/{rest.json()['id']}/cancel")
        assert again.status_code == 409
        by_receiver = home.bartek.client.post(
            f"{home.root}/settlements/{saved['id']}/cancel"
        )
        assert by_receiver.status_code == 200, by_receiver.text
        by_owner = client.post(f"{home.root}/settlements/{blank.json()['id']}/cancel")
        assert by_owner.status_code == 200, by_owner.text
        assert _balances(client, home.root)[home.ala.participant_id] == "-50"
        assert _balances(client, home.root)[home.bartek.participant_id] == "50"
        history = client.get(f"{home.root}/settlements").json()["settlements"]
        assert len(history) == 3
        assert all(row["canceled_at"] is not None for row in history)


def test_simplified_transfer_settlement_clears_net_balances(
    client: TestClient, engine: Engine
) -> None:
    with open_household(engine, client) as home:
        _expense(
            client,
            home.root,
            home.bartek.participant_id,
            [home.ala.participant_id, home.bartek.participant_id],
            100,
        )
        _expense(
            client,
            home.root,
            home.owner_participant,
            [home.owner_participant, home.bartek.participant_id],
            100,
        )
        assert _balances(client, home.root) == {
            home.owner_participant: "50",
            home.ala.participant_id: "-50",
            home.bartek.participant_id: "0",
            home.ola.participant_id: "0",
        }
        direct = _pay(
            home.ala.client, home.root, home.ala.user_id, home.bartek.user_id, 50
        )
        assert direct.status_code == 422
        assert "nie jest teraz winien" in direct.json()["detail"]
        assert _balances(client, home.root)[home.bartek.participant_id] == "0"
        owner_user = client.get("/api/auth/me").json()["id"]
        paid = _pay(client, home.root, home.ala.user_id, owner_user, 50)
        assert paid.status_code == 201, paid.text
        assert _balances(client, home.root) == {
            home.owner_participant: "0",
            home.ala.participant_id: "0",
            home.bartek.participant_id: "0",
            home.ola.participant_id: "0",
        }


def test_settlement_validation_messages_are_polish(client: TestClient) -> None:
    url = f"/api/groups/{uuid4()}/settlements"
    payer = str(uuid4())
    body = {
        "payer_user_id": payer,
        "receiver_user_id": str(uuid4()),
        "amount_minor": 10,
        "settled_on": date.today().isoformat(),
    }
    for amount in (0, -1, 1.5, True, "20"):
        response = client.post(url, json={**body, "amount_minor": amount})
        assert response.status_code == 422, response.text
        assert "dodatnią całkowitą liczbą groszy" in response.text
        assert "Input should" not in response.text
    too_old = client.post(url, json={**body, "settled_on": "1999-12-31"})
    assert too_old.status_code == 422
    assert "2000-01-01" in too_old.text
    too_far = client.post(
        url,
        json={**body, "settled_on": (date.today() + timedelta(days=400)).isoformat()},
    )
    assert too_far.status_code == 422
    assert "rokiem od dzisiaj" in too_far.text
    same = client.post(url, json={**body, "receiver_user_id": payer})
    assert same.status_code == 422
    assert "różnymi osobami" in same.text
    assert "właściciel" not in same.text


def test_settlement_list_is_limited(client: TestClient, engine: Engine) -> None:
    with open_household(engine, client) as home:
        _expense(
            client,
            home.root,
            home.bartek.participant_id,
            [home.ala.participant_id, home.bartek.participant_id],
            100,
        )
        first = _pay(
            client, home.root, home.ala.user_id, home.bartek.user_id, 20, note="starsza"
        )
        second = _pay(
            client, home.root, home.ala.user_id, home.bartek.user_id, 10, note="nowsza"
        )
        assert first.status_code == 201 and second.status_code == 201
        listed = client.get(f"{home.root}/settlements", params={"limit": 1})
        assert listed.status_code == 200, listed.text
        payload = listed.json()
        assert payload["limit"] == 1
        assert [row["id"] for row in payload["settlements"]] == [second.json()["id"]]
        assert client.get(f"{home.root}/settlements").json()["limit"] == 50
        for bad in (0, 101):
            rejected = client.get(f"{home.root}/settlements", params={"limit": bad})
            assert rejected.status_code == 422
            assert "od 1 do 100" in rejected.text


def test_unbalanced_balances_are_a_polish_server_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()

    def raise_unbalanced(_rows: object) -> None:
        raise UnbalancedBalances("Salda grupy nie sumują się do zera.")

    monkeypatch.setattr("expense_tracker.balances.suggest_transfers", raise_unbalanced)
    response = client.get(f"/api/groups/{group['id']}/balances")
    assert response.status_code == 500
    assert response.json()["detail"] == "Salda grupy nie sumują się do zera."


def test_odd_grosz_settlement_uses_exact_minor_units(
    client: TestClient, engine: Engine
) -> None:
    with open_household(engine, client) as home:
        _expense(
            client,
            home.root,
            home.bartek.participant_id,
            [home.ala.participant_id, home.bartek.participant_id],
            101,
        )
        assert _balances(client, home.root)[home.ala.participant_id] == "-51"
        assert _balances(client, home.root)[home.bartek.participant_id] == "51"
        too_much = _pay(client, home.root, home.ala.user_id, home.bartek.user_id, 52)
        assert too_much.status_code == 422
        assert "0,51 zł" in too_much.json()["detail"]
        paid = _pay(
            home.ala.client, home.root, home.ala.user_id, home.bartek.user_id, 51
        )
        assert paid.status_code == 201, paid.text
        assert paid.json()["amount_minor"] == "51"
        assert _balances(client, home.root)[home.ala.participant_id] == "0"
        assert _balances(client, home.root)[home.bartek.participant_id] == "0"
