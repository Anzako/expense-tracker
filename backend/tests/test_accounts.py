from datetime import UTC, date, datetime
from uuid import UUID

from conftest import CSRF, TEST_EMAIL, TEST_PASSWORD, TEST_USER_ID
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from expense_tracker.main import app
from expense_tracker.models import (
    AuthSession,
    Group,
    GroupMembership,
    GroupParticipant,
    User,
)
from expense_tracker.services import claim_legacy_group


def test_registration_sessions_and_csrf(clean_database: None, engine: Engine) -> None:
    with TestClient(app, base_url="https://testserver") as anonymous:
        assert anonymous.get("/api/groups").status_code == 401
        assert anonymous.get(f"/api/groups/{TEST_USER_ID}/balances").status_code == 401
        assert anonymous.post("/api/groups", json={}).status_code == 401
        login = {"email": "Second@EXAMPLE.ORG", "password": TEST_PASSWORD}
        register = {**login, "display_name": "Ja"}
        assert anonymous.post("/api/auth/register", json=register).status_code == 403
        assert (
            anonymous.post(
                "/api/auth/register",
                json=register,
                headers={**CSRF, "Origin": "https://other.example.org"},
            ).status_code
            == 403
        )
        created = anonymous.post("/api/auth/register", json=register, headers=CSRF)
        assert created.status_code == 201
        assert created.json()["email"] == "second@example.org"
        assert (
            anonymous.post(
                "/api/auth/register",
                json={**register, "email": "SECOND@example.org"},
                headers=CSRF,
            ).status_code
            == 409
        )
        bad = anonymous.post(
            "/api/auth/login", json={**login, "password": "bad-password"}, headers=CSRF
        )
        assert bad.status_code == 401
        signed_in = anonymous.post("/api/auth/login", json=login, headers=CSRF)
        assert signed_in.status_code == 200
        cookie = signed_in.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("httponly", "secure", "samesite=strict"))
        assert anonymous.get("/api/auth/me").json()["id"] == created.json()["id"]
        assert anonymous.post("/api/groups", json={"name": "Dom"}).status_code == 403
        token = anonymous.cookies.get("expense_session")
        with Session(engine) as db:
            user = db.get(User, UUID(created.json()["id"]))
            assert user.password_hash.startswith("$argon2id$")
            record = db.scalar(
                select(AuthSession).where(AuthSession.user_id == user.id)
            )
            assert record.token_hash != token
        assert anonymous.post("/api/auth/logout", headers=CSRF).status_code == 204
        assert (
            anonymous.get(
                "/api/groups", headers={"Cookie": f"expense_session={token}"}
            ).status_code
            == 401
        )
        assert (
            anonymous.post("/api/auth/login", json=login, headers=CSRF).status_code
            == 200
        )
        with Session(engine) as db, db.begin():
            active = db.scalar(
                select(AuthSession).where(AuthSession.revoked_at.is_(None))
            )
            active.created_at = datetime(2020, 1, 1, tzinfo=UTC)
            active.expires_at = datetime(2020, 1, 2, tzinfo=UTC)
        assert anonymous.get("/api/groups").status_code == 401


def test_membership_versions_and_void_history(
    client: TestClient, engine: Engine
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    guest = client.post(f"{root}/participants", json={"display_name": "Ola"}).json()
    payload = {
        "title": "Zakupy",
        "category": "Pozostałe",
        "total_minor": 101,
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": guest["id"],
    }
    created = client.post(f"{root}/expenses", json=payload).json()
    url = f"{root}/expenses/{created['id']}"
    with TestClient(app, base_url="https://testserver", headers=CSRF) as other:
        login = {"email": "other@example.org", "password": TEST_PASSWORD}
        user = other.post(
            "/api/auth/register", json={**login, "display_name": "Ola"}
        ).json()
        assert other.post("/api/auth/login", json=login).status_code == 200
        assert other.get("/api/groups").json() == []
        assert other.get(f"{root}/participants").status_code == 404
        assert other.get(f"{root}/balances").status_code == 404
        assert other.get(url).status_code == 404
        assert other.put(url, json={**payload, "version": 1}).status_code == 404
        assert other.delete(url, params={"version": 1}).status_code == 404

        # Add membership explicitly, using a different participant than the guest.
        member = client.post(
            f"{root}/participants", json={"display_name": "Druga Ola"}
        ).json()
        with Session(engine) as db, db.begin():
            db.add(
                GroupMembership(
                    group_id=UUID(group["id"]),
                    user_id=UUID(user["id"]),
                    participant_id=UUID(member["id"]),
                )
            )
        assert other.get("/api/groups").json()[0]["id"] == group["id"]
        assert other.get(url).json()["can_edit"] is False
        assert other.put(url, json={**payload, "version": 1}).status_code == 403
        assert other.delete(url, params={"version": 1}).status_code == 403
        own = other.post(f"{root}/expenses", json=payload).json()
        own_url = f"{root}/expenses/{own['id']}"
        assert other.put(own_url, json={**payload, "version": 1}).status_code == 200
        assert client.delete(own_url, params={"version": 2}).status_code == 204

    assert client.put(url, json=payload).status_code == 422
    assert client.put(url, json={**payload, "version": 1}).status_code == 200
    assert client.put(url, json={**payload, "version": 1}).status_code == 409
    assert client.delete(url, params={"version": 1}).status_code == 409
    assert client.delete(url, params={"version": 2}).status_code == 204
    assert client.get(f"{root}/expenses").json() == []
    history = client.get(url).json()
    assert history["status"] == "voided"
    assert history["voided_by_user_id"] == str(TEST_USER_ID)
    assert history["version"] == 3
    assert history["equal_shares"] == created["equal_shares"]
    assert client.put(url, json={**payload, "version": 3}).status_code == 409


def test_legacy_claim_does_not_link_names(client: TestClient, engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        group = Group(name="Stara grupa")
        db.add(group)
        db.flush()
        group_id = group.id
        guest = GroupParticipant(group_id=group_id, display_name="Ja", name_key="ja")
        db.add(guest)
        db.flush()
        guest_id = guest.id
    assert client.get("/api/groups").json() == []
    with Session(engine) as db, db.begin():
        claim_legacy_group(db, group_id, TEST_EMAIL.upper())
        member = db.scalar(
            select(GroupMembership).where(GroupMembership.group_id == group_id)
        )
        assert member.user_id == TEST_USER_ID
        assert member.participant_id != guest_id
    assert client.get("/api/groups").json()[0]["id"] == str(group_id)
