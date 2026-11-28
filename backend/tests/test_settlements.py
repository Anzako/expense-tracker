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


def _balance_sum(client: TestClient, root: str) -> int:
    return sum(int(amount) for amount in _balances(client, root).values())


def _pay(
    client: TestClient, root: str, payer: str, receiver: str, amount: int, **extra
):
    body = {
        "kind": "settlement",
        "from_participant_id": payer,
        "to_participant_id": receiver,
        "amount_minor": amount,
        "settled_on": date.today().isoformat(),
        **extra,
    }
    return client.post(f"{root}/balance-entries", json=body)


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

        assert home.outsider.get(f"{home.root}/balance-entries").status_code == 404
        assert (
            home.outsider.post(
                f"{home.root}/balance-entries",
                json={
                    "kind": "settlement",
                    "from_participant_id": home.ala.participant_id,
                    "to_participant_id": home.bartek.participant_id,
                    "amount_minor": 20,
                    "settled_on": date.today().isoformat(),
                },
            ).status_code
            == 404
        )
        rejected = _pay(
            home.ola.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            20,
        )
        assert rejected.status_code == 403
        assert "właściciel" in rejected.json()["detail"]

        partial = _pay(
            home.bartek.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            20,
            note="część",
        )
        assert partial.status_code == 201, partial.text
        saved = partial.json()
        assert saved["amount_minor"] == "20"
        assert saved["note"] == "część"
        assert saved["kind"] == "settlement"
        assert saved["from_display_name"] == "Ala"
        assert saved["to_display_name"] == "Bartek"
        assert saved["created_by_user_id"] == home.bartek.user_id
        assert saved["can_cancel"] is True
        assert _balances(home.ala.client, home.root)[home.ala.participant_id] == "-30"
        assert _balances(client, home.root)[home.bartek.participant_id] == "30"

        over = _pay(
            home.ala.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            31,
        )
        assert over.status_code == 422
        assert "0,30 zł" in over.json()["detail"]
        assert _balances(client, home.root)[home.ala.participant_id] == "-30"

        blank = _pay(
            client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            10,
            note="   ",
        )
        assert blank.status_code == 201, blank.text
        assert blank.json()["note"] is None
        assert _balances(client, home.root)[home.ala.participant_id] == "-20"

        listed = home.ola.client.get(f"{home.root}/balance-entries")
        assert listed.status_code == 200
        body = listed.json()
        assert body["actor_is_owner"] is False
        assert body["actor_user_id"] == home.ola.user_id
        assert [row["id"] for row in body["entries"]] == [
            blank.json()["id"],
            saved["id"],
        ]
        assert all(row["can_cancel"] is False for row in body["entries"])
        owner_list = client.get(f"{home.root}/balance-entries").json()
        assert owner_list["actor_is_owner"] is True
        assert all(row["can_cancel"] is True for row in owner_list["entries"])

        same = _pay(
            client, home.root, home.ala.participant_id, home.ala.participant_id, 10
        )
        assert same.status_code == 422
        floated = _pay(
            client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            10.5,
        )
        assert floated.status_code == 422
        outsider_id = home.outsider.get("/api/auth/me").json()["id"]
        assert (
            _pay(
                client, home.root, outsider_id, home.bartek.participant_id, 10
            ).status_code
            == 422
        )
        extra = client.post(
            f"{home.root}/balance-entries",
            json={
                "kind": "settlement",
                "group_id": str(uuid4()),
                "from_participant_id": home.ala.participant_id,
                "to_participant_id": home.bartek.participant_id,
                "amount_minor": 10,
                "settled_on": date.today().isoformat(),
            },
        )
        assert extra.status_code == 422
        missing_csrf = client.post(
            f"{home.root}/balance-entries",
            headers={"X-CSRF-Protection": "0"},
            json={
                "kind": "settlement",
                "from_participant_id": home.ala.participant_id,
                "to_participant_id": home.bartek.participant_id,
                "amount_minor": 10,
                "settled_on": date.today().isoformat(),
            },
        )
        assert missing_csrf.status_code == 403
        assert _balances(client, home.root)[home.ala.participant_id] == "-20"

        rest = _pay(
            home.ala.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            20,
        )
        assert rest.status_code == 201, rest.text
        assert _balances(client, home.root) == {
            home.owner_participant: "0",
            home.ala.participant_id: "0",
            home.bartek.participant_id: "0",
            home.ola.participant_id: "0",
        }
        assert client.get(f"{home.root}/balances").json()["transfers"] == []
        another = _pay(
            client, home.root, home.ala.participant_id, home.bartek.participant_id, 1
        )
        assert another.status_code == 422
        assert "nie jest teraz winien" in another.json()["detail"]

        denied = home.ola.client.post(
            f"{home.root}/balance-entries/{rest.json()['id']}/cancel"
        )
        assert denied.status_code == 403
        hidden = home.outsider.post(
            f"{home.root}/balance-entries/{rest.json()['id']}/cancel"
        )
        assert hidden.status_code == 404
        assert hidden.json()["detail"] == "Nie znaleziono grupy."
        other_group = client.post("/api/groups", json={"name": "Wyjazd"}).json()
        wrong_group = client.post(
            f"/api/groups/{other_group['id']}/balance-entries/{rest.json()['id']}/cancel"
        )
        assert wrong_group.status_code == 404
        assert wrong_group.json()["detail"] == "Nie znaleziono wpisu."

        canceled = home.ala.client.post(
            f"{home.root}/balance-entries/{rest.json()['id']}/cancel"
        )
        assert canceled.status_code == 200, canceled.text
        assert canceled.json()["canceled_at"] is not None
        assert canceled.json()["can_cancel"] is False
        assert _balances(client, home.root)[home.ala.participant_id] == "-20"
        assert _balances(client, home.root)[home.bartek.participant_id] == "20"
        again = client.post(f"{home.root}/balance-entries/{rest.json()['id']}/cancel")
        assert again.status_code == 409
        by_receiver = home.bartek.client.post(
            f"{home.root}/balance-entries/{saved['id']}/cancel"
        )
        assert by_receiver.status_code == 200, by_receiver.text
        by_owner = client.post(
            f"{home.root}/balance-entries/{blank.json()['id']}/cancel"
        )
        assert by_owner.status_code == 200, by_owner.text
        assert _balances(client, home.root)[home.ala.participant_id] == "-50"
        assert _balances(client, home.root)[home.bartek.participant_id] == "50"
        history = client.get(f"{home.root}/balance-entries").json()["entries"]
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
            home.ala.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            50,
        )
        assert direct.status_code == 422
        assert "nie jest teraz winien" in direct.json()["detail"]
        assert _balances(client, home.root)[home.bartek.participant_id] == "0"
        paid = _pay(
            client, home.root, home.ala.participant_id, home.owner_participant, 50
        )
        assert paid.status_code == 201, paid.text
        assert _balances(client, home.root) == {
            home.owner_participant: "0",
            home.ala.participant_id: "0",
            home.bartek.participant_id: "0",
            home.ola.participant_id: "0",
        }


def test_settlement_validation_messages_are_polish(client: TestClient) -> None:
    url = f"/api/groups/{uuid4()}/balance-entries"
    payer = str(uuid4())
    body = {
        "kind": "settlement",
        "from_participant_id": payer,
        "to_participant_id": str(uuid4()),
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
    same = client.post(url, json={**body, "to_participant_id": payer})
    assert same.status_code == 422
    assert "różnymi osobami" in same.text
    assert "właściciel" not in same.text
    wrong_kind = client.post(url, json={**body, "kind": "loan"})
    assert wrong_kind.status_code == 422
    assert "dług albo spłata" in wrong_kind.text
    assert "Input should" not in wrong_kind.text
    huge_debt = client.post(
        url, json={**body, "kind": "debt", "amount_minor": 100_000_000_000}
    )
    assert huge_debt.status_code == 422
    assert "dodatnią całkowitą liczbą groszy" in huge_debt.text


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
            client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            20,
            note="starsza",
        )
        second = _pay(
            client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            10,
            note="nowsza",
        )
        assert first.status_code == 201 and second.status_code == 201
        listed = client.get(f"{home.root}/balance-entries", params={"limit": 1})
        assert listed.status_code == 200, listed.text
        payload = listed.json()
        assert payload["limit"] == 1
        assert [row["id"] for row in payload["entries"]] == [second.json()["id"]]
        assert client.get(f"{home.root}/balance-entries").json()["limit"] == 50
        for bad in (0, 101):
            rejected = client.get(f"{home.root}/balance-entries", params={"limit": bad})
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
        too_much = _pay(
            client, home.root, home.ala.participant_id, home.bartek.participant_id, 52
        )
        assert too_much.status_code == 422
        assert "0,51 zł" in too_much.json()["detail"]
        paid = _pay(
            home.ala.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            51,
        )
        assert paid.status_code == 201, paid.text
        assert paid.json()["amount_minor"] == "51"
        assert _balances(client, home.root)[home.ala.participant_id] == "0"
        assert _balances(client, home.root)[home.bartek.participant_id] == "0"


def test_participant_from_another_group_is_not_saved(
    client: TestClient, engine: Engine
) -> None:
    with open_household(engine, client) as home:
        other = client.post("/api/groups", json={"name": "Wyjazd"}).json()
        foreign = client.post(
            f"/api/groups/{other['id']}/participants",
            json={"display_name": "Hania"},
        )
        assert foreign.status_code == 201, foreign.text
        foreign_id = foreign.json()["id"]
        before = _balances(client, home.root)
        listed = client.get(f"{home.root}/balance-entries")
        assert listed.status_code == 200, listed.text
        before_ids = [row["id"] for row in listed.json()["entries"]]
        rejected = _pay(
            client,
            home.root,
            foreign_id,
            home.bartek.participant_id,
            10,
            kind="debt",
        )
        assert rejected.status_code == 422, rejected.text
        assert "aktywnymi osobami" in rejected.json()["detail"]
        assert _balances(client, home.root) == before
        after = client.get(f"{home.root}/balance-entries")
        assert [row["id"] for row in after.json()["entries"]] == before_ids


def test_balances_sum_to_zero_after_three_people_and_a_debt(
    client: TestClient, engine: Engine
) -> None:
    with open_household(engine, client) as home:
        _expense(
            client,
            home.root,
            home.bartek.participant_id,
            [
                home.ala.participant_id,
                home.bartek.participant_id,
                home.ola.participant_id,
            ],
            100,
        )
        assert _balance_sum(client, home.root) == 0
        debt = _pay(
            home.ala.client,
            home.root,
            home.ala.participant_id,
            home.ola.participant_id,
            20,
            kind="debt",
        )
        assert debt.status_code == 201, debt.text
        assert _balance_sum(client, home.root) == 0


def _guest(owner: TestClient, root: str, name: str) -> str:
    created = owner.post(f"{root}/participants", json={"display_name": name})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_balance_is_expenses_plus_debts_minus_settlements(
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
        assert _balances(client, home.root)[home.ala.participant_id] == "-50"
        assert _balances(client, home.root)[home.bartek.participant_id] == "50"
        debt = _pay(
            home.ala.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            20,
            kind="debt",
        )
        assert debt.status_code == 201, debt.text
        assert debt.json()["kind"] == "debt"
        assert _balances(client, home.root)[home.ala.participant_id] == "-70"
        assert _balances(client, home.root)[home.bartek.participant_id] == "70"
        transfers = client.get(f"{home.root}/balances").json()["transfers"]
        assert transfers == [
            {
                "from_participant_id": home.ala.participant_id,
                "to_participant_id": home.bartek.participant_id,
                "amount_minor": "70",
            }
        ]
        over = _pay(
            client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            71,
        )
        assert over.status_code == 422
        assert "0,70 zł" in over.json()["detail"]
        assert _balances(client, home.root)[home.ala.participant_id] == "-70"
        paid = _pay(
            home.bartek.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            70,
        )
        assert paid.status_code == 201, paid.text
        assert _balances(client, home.root)[home.ala.participant_id] == "0"
        assert _balances(client, home.root)[home.bartek.participant_id] == "0"

        blocked = _pay(
            client, home.root, home.ala.participant_id, home.bartek.participant_id, 1
        )
        assert blocked.status_code == 422
        open_debt = _pay(
            home.bartek.client,
            home.root,
            home.ala.participant_id,
            home.bartek.participant_id,
            500,
            kind="debt",
        )
        assert open_debt.status_code == 201, open_debt.text
        assert _balances(client, home.root)[home.ala.participant_id] == "-500"
        assert _balances(client, home.root)[home.bartek.participant_id] == "500"
        canceled = home.ala.client.post(
            f"{home.root}/balance-entries/{open_debt.json()['id']}/cancel"
        )
        assert canceled.status_code == 200, canceled.text
        assert _balances(client, home.root)[home.ala.participant_id] == "0"
        assert _balances(client, home.root)[home.bartek.participant_id] == "0"
        kinds = [
            row["kind"]
            for row in client.get(f"{home.root}/balance-entries").json()["entries"]
        ]
        assert "debt" in kinds
        assert "settlement" in kinds


def test_person_without_account_can_be_a_party(
    client: TestClient, engine: Engine
) -> None:
    with open_household(engine, client) as home:
        gabi = _guest(client, home.root, "Gabi")
        ewa = _guest(client, home.root, "Ewa")
        listed = client.get(f"{home.root}/balance-entries")
        assert listed.status_code == 200, listed.text
        by_id = {row["participant_id"]: row for row in listed.json()["participants"]}
        assert by_id[gabi]["user_id"] is None
        assert by_id[gabi]["display_name"] == "Gabi"
        assert by_id[home.ala.participant_id]["user_id"] == home.ala.user_id

        denied = _pay(
            home.ola.client,
            home.root,
            gabi,
            home.ala.participant_id,
            25,
            kind="debt",
        )
        assert denied.status_code == 403
        assert "bez konta" in denied.json()["detail"]
        assert (
            home.outsider.post(
                f"{home.root}/balance-entries",
                json={
                    "kind": "debt",
                    "from_participant_id": gabi,
                    "to_participant_id": home.ala.participant_id,
                    "amount_minor": 25,
                    "settled_on": date.today().isoformat(),
                },
            ).status_code
            == 404
        )

        debt = _pay(
            home.ala.client,
            home.root,
            gabi,
            home.ala.participant_id,
            25,
            kind="debt",
        )
        assert debt.status_code == 201, debt.text
        assert debt.json()["can_cancel"] is True
        assert _balances(client, home.root)[gabi] == "-25"
        assert _balances(client, home.root)[home.ala.participant_id] == "25"
        assert (
            home.bartek.client.post(
                f"{home.root}/balance-entries/{debt.json()['id']}/cancel"
            ).status_code
            == 403
        )
        hidden = home.outsider.post(
            f"{home.root}/balance-entries/{debt.json()['id']}/cancel"
        )
        assert hidden.status_code == 404
        assert hidden.json()["detail"] == "Nie znaleziono grupy."
        paid = _pay(client, home.root, gabi, home.ala.participant_id, 25)
        assert paid.status_code == 201, paid.text
        assert _balances(client, home.root)[gabi] == "0"
        assert _balances(client, home.root)[home.ala.participant_id] == "0"

        both = _pay(home.ala.client, home.root, gabi, ewa, 15, kind="debt")
        assert both.status_code == 403
        assert "bez konta" in both.json()["detail"]
        recorded = _pay(client, home.root, gabi, ewa, 15, kind="debt")
        assert recorded.status_code == 201, recorded.text
        assert _balances(client, home.root)[gabi] == "-15"
        assert _balances(client, home.root)[ewa] == "15"
        assert (
            home.ala.client.post(
                f"{home.root}/balance-entries/{recorded.json()['id']}/cancel"
            ).status_code
            == 403
        )
        undone = client.post(
            f"{home.root}/balance-entries/{recorded.json()['id']}/cancel"
        )
        assert undone.status_code == 200, undone.text
        assert _balances(client, home.root)[gabi] == "0"
        assert _balances(client, home.root)[ewa] == "0"

        retired = client.post(f"{home.root}/participants/{gabi}/retire?version=1")
        assert retired.status_code == 200, retired.text
        again = _pay(client, home.root, gabi, home.ala.participant_id, 10, kind="debt")
        assert again.status_code == 422
        assert "aktywnymi osobami" in again.json()["detail"]
