from base64 import b64encode
from datetime import date
from io import BytesIO
from uuid import UUID

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from expense_tracker.models import GroupMembership, GroupParticipant, User


def test_receipt_is_saved_with_expense_and_can_be_read(client: TestClient) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    root = f"/api/groups/{group['id']}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    payload = {
        "title": "Zakupy",
        "total_minor": 123,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": payer,
    }
    output = BytesIO()
    Image.new("RGB", (30, 60)).save(output, format="PNG")
    picture = output.getvalue()
    assert (
        client.post(
            f"{root}/expenses/with-receipt",
            json={"expense": payload, "image_base64": "PHN2Zy8+"},
        ).status_code
        == 422
    )
    assert client.get(f"{root}/expenses").json() == []
    created = client.post(
        f"{root}/expenses/with-receipt",
        json={"expense": payload, "image_base64": b64encode(picture).decode()},
    )
    assert created.status_code == 201
    assert created.json()["has_receipt"] is True
    assert client.get(f"{root}/expenses").json()[0]["has_receipt"] is True
    expense_id = created.json()["id"]
    receipt = client.get(f"{root}/expenses/{expense_id}/receipt")
    assert receipt.status_code == 200
    assert receipt.content == picture
    assert receipt.headers["content-type"] == "image/png"
    assert receipt.headers["cache-control"] == "no-store"
    other = client.post("/api/groups", json={"name": "Druga grupa"}).json()
    assert (
        client.get(
            f"/api/groups/{other['id']}/expenses/{expense_id}/receipt"
        ).status_code
        == 404
    )
    assert client.post(f"{root}/expenses", json=payload).json()["has_receipt"] is False


def test_receipt_categories_respect_settings_membership_and_version(
    client: TestClient, engine: Engine
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    group_id = group["id"]
    root = f"/api/groups/{group_id}"
    payer = client.get(f"{root}/participants").json()[0]["id"]
    expense = {
        "title": "Zakupy",
        "total_minor": 4500,
        "category": "Pozostałe",
        "purchase_date": date.today().isoformat(),
        "payer_participant_id": payer,
    }
    items = [
        {"name": "Mięso mielone", "amount_minor": 2500, "category": "Zakupy spożywcze"},
        {
            "name": "Antyperspirant",
            "amount_minor": 2000,
            "category": "Higiena i kosmetyki",
        },
    ]
    output = BytesIO()
    Image.new("RGB", (30, 60)).save(output, format="PNG")
    upload = {
        "expense": expense,
        "image_base64": b64encode(output.getvalue()).decode(),
        "items": items,
    }
    assert group["receipt_item_categories_enabled"] is True
    assert (
        client.post(
            f"{root}/expenses/with-receipt",
            json={
                **upload,
                "expense": {**expense, "total_minor": 4501},
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{root}/expenses/with-receipt",
            json={
                **upload,
                "items": [{**items[0], "amount_minor": 4500, "category": "Nieznana"}],
            },
        ).status_code
        == 422
    )
    assert client.get(f"{root}/expenses").json() == []

    created = client.post(f"{root}/expenses/with-receipt", json=upload)
    assert created.status_code == 201, created.text
    saved = created.json()
    assert saved["items"] == items
    assert sum(share["amount_minor"] for share in saved["equal_shares"]) == 4500
    url = f"{root}/expenses/{saved['id']}"
    settings = {
        "name": group["name"],
        "kind": group["kind"],
        "monthly_budget_minor": None,
        "receipt_item_categories_enabled": False,
        "version": group["version"],
    }
    assert client.patch(root, json=settings).status_code == 200
    assert client.post(f"{root}/expenses/with-receipt", json=upload).status_code == 422
    fallback = client.post(
        f"{root}/expenses/with-receipt", json={**upload, "items": []}
    )
    assert fallback.status_code == 201
    assert fallback.json()["items"] == []

    assert client.get(url).json()["items"] == items
    version = saved["version"]
    assert (
        client.put(
            url, json={**expense, "version": version, "total_minor": 4501}
        ).status_code
        == 422
    )
    corrected = [{**items[0], "name": "Mięso mielone wołowe"}, items[1]]
    edited = client.put(url, json={**expense, "version": version, "items": corrected})
    assert edited.status_code == 200, edited.text
    assert edited.json()["items"] == corrected
    assert (
        client.put(url, json={**expense, "version": version, "items": []}).status_code
        == 409
    )
    assert client.delete(f"{url}?version={edited.json()['version']}").status_code == 204
    assert [row["id"] for row in client.get(f"{root}/expenses").json()] == [
        fallback.json()["id"]
    ]

    outsider = TestClient(
        client.app, base_url="https://testserver", headers={"X-CSRF-Protection": "1"}
    )
    with outsider:
        email = "receipt-member@example.org"
        assert (
            outsider.post(
                "/api/auth/register",
                json={
                    "email": email,
                    "password": "test-only-password",
                    "display_name": "Gość",
                },
            ).status_code
            == 201
        )
        assert (
            outsider.post(
                "/api/auth/login",
                json={"email": email, "password": "test-only-password"},
            ).status_code
            == 200
        )
        assert outsider.get(f"{root}/expenses").status_code == 404
        assert (
            outsider.post(f"{root}/expenses/with-receipt", json=upload).status_code
            == 404
        )
        with Session(engine) as session, session.begin():
            user = session.scalar(select(User).where(User.email == email))
            participant = GroupParticipant(
                group_id=UUID(group_id), display_name="Gość", name_key="gość"
            )
            session.add(participant)
            session.flush()
            session.add(
                GroupMembership(
                    group_id=UUID(group_id),
                    user_id=user.id,
                    participant_id=participant.id,
                )
            )
        assert outsider.get(f"{root}/expenses").status_code == 200
        assert (
            outsider.patch(
                root, json={**settings, "version": group["version"] + 1}
            ).status_code
            == 403
        )
