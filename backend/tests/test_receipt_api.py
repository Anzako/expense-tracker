from base64 import b64encode
from datetime import date
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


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
