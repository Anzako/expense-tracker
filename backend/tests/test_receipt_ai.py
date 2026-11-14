import asyncio
import logging
from base64 import b64decode, b64encode
from collections.abc import Iterator
from io import BytesIO

import pytest
from conftest import CSRF
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from expense_tracker.anthropic_receipts import (
    AUTH_ERROR,
    IMAGE_TOO_LARGE,
    INVALID_RESPONSE,
    MAX_ANTHROPIC_BASE64_BYTES,
    STATUS_ERRORS,
    UNAVAILABLE,
)
from expense_tracker.api import ANALYZE_BODY_LIMIT, FORM_REJECTED
from expense_tracker.models import Expense, Receipt, ReceiptItem
from expense_tracker.receipt_ai import (
    RECEIPT_AI_PER_MINUTE,
    fit_image_for_analysis,
    receipt_ai_enabled,
)
from expense_tracker.receipt_analysis import (
    ReceiptAnalysis,
    ReceiptAnalysisError,
    without_receipt_headers,
)
from expense_tracker.receipts import MAX_IMAGE_BYTES, decode_image
from expense_tracker.schemas import ReceiptDraftRead

SECRET = "test-key-should-not-leak"


class FakeAnalyzer:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.result = sample_analysis()
        self.error: Exception | None = None

    async def analyze(self, image_base64: str) -> ReceiptAnalysis:
        self.calls.append(image_base64)
        if self.error:
            raise self.error
        return self.result


def sample_analysis(**overrides: object) -> ReceiptAnalysis:
    payload: dict[str, object] = {
        "store": "Biedronka",
        "purchase_date": "2026-11-07",
        "currency": "PLN",
        "total_minor": 1500,
        "items": [
            {
                "name": "Chleb",
                "quantity": "1",
                "amount_minor": 1500,
                "discount_minor": None,
                "suggested_category": "zakupy spożywcze",
            }
        ],
        "warnings": [],
    }
    payload.update(overrides)
    return ReceiptAnalysis.model_validate(payload)


def png_bytes(width: int = 20, height: int = 20) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, "PNG")
    return buffer.getvalue()


def upload(content: bytes = b"", name: str = "paragon.png", mime: str = "image/png"):
    if content == b"" and name == "paragon.png":
        content = png_bytes()
    return {"image": (name, content, mime)}


def row_counts(engine) -> tuple[int, int, int]:
    with Session(engine) as session:
        totals = []
        for model in (Expense, Receipt, ReceiptItem):
            value = session.scalar(select(func.count()).select_from(model))
            totals.append(int(value or 0))
    return totals[0], totals[1], totals[2]


@pytest.fixture
def fake_analyzer(client: TestClient) -> Iterator[FakeAnalyzer]:
    fake = FakeAnalyzer()
    client.app.state.receipt_analyzer = fake
    yield fake
    del client.app.state.receipt_analyzer


def test_receipt_headers_are_removed_and_product_names_stay() -> None:
    draft = sample_analysis(
        items=[
            {
                "name": "PARAGON FISKALNY",
                "quantity": None,
                "amount_minor": 0,
                "discount_minor": None,
                "suggested_category": None,
            },
            {
                "name": "PARAGON FISKALNY Mleko 3,2%",
                "quantity": "1",
                "amount_minor": 500,
                "discount_minor": None,
                "suggested_category": None,
            },
            {
                "name": "NIP 526-10-40-829",
                "quantity": None,
                "amount_minor": None,
                "discount_minor": None,
                "suggested_category": None,
            },
            {
                "name": "Biedronka",
                "quantity": None,
                "amount_minor": None,
                "discount_minor": None,
                "suggested_category": None,
            },
            {
                "name": "Chleb",
                "quantity": "1",
                "amount_minor": 1000,
                "discount_minor": None,
                "suggested_category": "Zakupy spożywcze",
            },
        ],
        total_minor=1500,
    )
    cleaned = without_receipt_headers(draft)
    assert [item.name for item in cleaned.items or []] == [
        "Mleko 3,2%",
        "Chleb",
    ]
    assert cleaned.warnings == []


def test_footer_amounts_are_not_items_and_products_stay() -> None:
    names = [
        "Mleko 3,2%",
        "Chleb razowy",
        "Karta podarunkowa",
        "Nivea",
        "SUMA 24,00",
        "RAZEM 24,00",
        "PTU A 23%",
        "VAT 8%",
        "Karta",
        "Gotówka",
        "Reszta 1,50",
    ]
    cleaned = without_receipt_headers(
        sample_analysis(
            total_minor=400,
            items=[
                {
                    "name": name,
                    "quantity": None,
                    "amount_minor": 100,
                    "discount_minor": None,
                    "suggested_category": None,
                }
                for name in names
            ],
        )
    )
    assert [item.name for item in cleaned.items or []] == [
        "Mleko 3,2%",
        "Chleb razowy",
        "Karta podarunkowa",
        "Nivea",
    ]


def test_orientation_is_applied_before_downscaling() -> None:
    photo = Image.new("RGB", (2000, 1000), "white")
    exif = photo.getexif()
    exif[274] = 6
    buffer = BytesIO()
    photo.save(buffer, format="JPEG", exif=exif)
    raw = buffer.getvalue()
    with Image.open(BytesIO(raw)) as original:
        assert original.size == (2000, 1000)
        assert original.getexif().get(274) == 6
    encoded = fit_image_for_analysis(raw)
    content, mime = decode_image(encoded)
    assert mime == "image/jpeg"
    with Image.open(BytesIO(content)) as upright:
        assert upright.size == (800, 1600)
        assert upright.getexif().get(274, 1) != 6


def test_dropping_a_header_amount_keeps_the_sum_warning() -> None:
    draft = sample_analysis(
        store="PARAGON FISKALNY",
        total_minor=1000,
        items=[
            {
                "name": "PARAGON FISKALNY",
                "quantity": None,
                "amount_minor": 200,
                "discount_minor": None,
                "suggested_category": None,
            },
            {
                "name": "Chleb",
                "quantity": "1",
                "amount_minor": 800,
                "discount_minor": None,
                "suggested_category": None,
            },
        ],
    )
    cleaned = without_receipt_headers(draft)
    assert cleaned.store is None
    assert [item.name for item in cleaned.items or []] == ["Chleb"]
    assert cleaned.items[0].amount_minor == 800
    assert any("Suma pozycji" in warning for warning in cleaned.warnings)


def test_small_image_is_unchanged_and_large_png_is_compressed() -> None:
    small = png_bytes()
    assert b64decode(fit_image_for_analysis(small)) == small
    image = Image.new("RGB", (2500, 1000), "white")
    buffer = BytesIO()
    image.save(buffer, "PNG", compress_level=0)
    raw = buffer.getvalue()
    assert len(raw) <= MAX_IMAGE_BYTES
    assert len(b64encode(raw)) > MAX_ANTHROPIC_BASE64_BYTES
    encoded = fit_image_for_analysis(raw)
    assert len(encoded) <= MAX_ANTHROPIC_BASE64_BYTES
    content, mime = decode_image(encoded)
    assert mime == "image/jpeg"
    assert len(content) < len(raw)


def test_draft_schema_rejects_float_money() -> None:
    with pytest.raises(ValidationError):
        ReceiptDraftRead(
            title=None,
            merchant=None,
            purchase_date=None,
            total_minor=12.5,
            items=[],
            warnings=[],
        )


def test_capabilities_follow_provider_and_hide_the_key(client: TestClient) -> None:
    assert client.get("/api/capabilities").json() == {"receipt_ai_enabled": False}
    original = client.app.state.settings
    client.app.state.settings = original.model_copy(
        update={
            "receipt_ai_provider": "anthropic",
            "anthropic_api_key": SecretStr(SECRET),
        }
    )
    try:
        enabled = client.get("/api/capabilities")
        assert enabled.status_code == 200
        assert enabled.json() == {"receipt_ai_enabled": True}
        assert SECRET not in enabled.text
        assert receipt_ai_enabled(client.app.state.settings) is True
    finally:
        client.app.state.settings = original
    assert receipt_ai_enabled(original) is False


def test_analyze_returns_a_draft_and_writes_nothing(
    client: TestClient,
    engine,
    fake_analyzer: FakeAnalyzer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    before = row_counts(engine)
    fake_analyzer.result = sample_analysis(
        total_minor=2000,
        warnings=["Suma pozycji nie odpowiada sumie paragonu. Sprawdź kwoty."],
        items=[
            {
                "name": "PARAGON FISKALNY",
                "quantity": None,
                "amount_minor": None,
                "discount_minor": None,
                "suggested_category": None,
            },
            {
                "name": "SEKRETNY-PRODUKT",
                "quantity": "1",
                "amount_minor": 1500,
                "discount_minor": None,
                "suggested_category": "Zakupy spożywcze",
            },
        ],
    )
    url = f"/api/groups/{group['id']}/receipts/analyze"
    first = client.post(url, files=upload())
    second = client.post(url, files=upload())
    assert first.status_code == 200
    assert second.status_code == 200
    body = first.json()
    assert body["title"] == "Biedronka"
    assert body["merchant"] == "Biedronka"
    assert body["purchase_date"] == "2026-11-07"
    assert body["total_minor"] == 2000
    assert type(body["total_minor"]) is int
    assert body["items"] == [
        {
            "name": "SEKRETNY-PRODUKT",
            "amount_minor": 1500,
            "suggested_category": "Zakupy spożywcze",
        }
    ]
    assert type(body["items"][0]["amount_minor"]) is int
    assert any("Suma pozycji" in warning for warning in body["warnings"])
    assert row_counts(engine) == before == (0, 0, 0)
    assert "SEKRETNY-PRODUKT" not in caplog.text
    assert SECRET not in caplog.text
    assert fake_analyzer.calls[0] not in caplog.text
    assert client.get(f"/api/groups/{group['id']}/expenses").json() == []


@pytest.mark.parametrize(
    ("code", "status", "message"),
    [
        ("provider_disabled", 503, "Analiza AI jest wyłączona."),
        (STATUS_ERRORS[429][0], 429, STATUS_ERRORS[429][1]),
        (IMAGE_TOO_LARGE[0], 413, IMAGE_TOO_LARGE[1]),
        (INVALID_RESPONSE[0], 502, INVALID_RESPONSE[1]),
        (UNAVAILABLE[0], 503, UNAVAILABLE[1]),
        (AUTH_ERROR[0], 503, AUTH_ERROR[1]),
        (STATUS_ERRORS[400][0], 422, STATUS_ERRORS[400][1]),
        ("provider_error", 502, "Usługa analizy AI odrzuciła żądanie."),
    ],
)
def test_provider_errors_use_distinct_statuses(
    client: TestClient,
    engine,
    fake_analyzer: FakeAnalyzer,
    code: str,
    status: int,
    message: str,
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    before = row_counts(engine)
    fake_analyzer.error = ReceiptAnalysisError(message, code=code)
    response = client.post(
        f"/api/groups/{group['id']}/receipts/analyze", files=upload()
    )
    assert response.status_code == status
    assert response.json()["detail"] == message
    if status == 429:
        assert response.headers["retry-after"] == "60"
    assert row_counts(engine) == before
    assert SECRET not in response.text


def test_disabled_provider_does_not_call_anthropic(
    client: TestClient, engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    before = row_counts(engine)

    def unexpected(**_kwargs: object) -> None:
        pytest.fail("Anthropic client was created while analysis is disabled")

    monkeypatch.setattr("expense_tracker.anthropic_receipts.AsyncAnthropic", unexpected)
    response = client.post(
        f"/api/groups/{group['id']}/receipts/analyze", files=upload()
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Analiza AI jest wyłączona."
    assert row_counts(engine) == before


def test_invalid_and_oversized_images_do_not_call_the_analyzer(
    client: TestClient, engine, fake_analyzer: FakeAnalyzer
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    url = f"/api/groups/{group['id']}/receipts/analyze"
    before = row_counts(engine)
    invalid = client.post(url, files=upload(b"not-an-image", "note.txt", "text/plain"))
    empty = client.post(url, files=upload(b"", "empty.png", "image/png"))
    oversized = client.post(
        url, files=upload(b"x" * (MAX_IMAGE_BYTES + 1), "big.jpg", "image/jpeg")
    )
    assert invalid.status_code == 422
    assert "JPG" in invalid.json()["detail"]
    assert empty.status_code == 422
    assert oversized.status_code == 413
    assert oversized.json()["detail"] == "Zdjęcie jest za duże."
    assert fake_analyzer.calls == []
    assert row_counts(engine) == before


def test_user_rate_limit_is_429_and_stops_before_the_analyzer(
    client: TestClient, engine, fake_analyzer: FakeAnalyzer
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    url = f"/api/groups/{group['id']}/receipts/analyze"
    before = row_counts(engine)
    for _ in range(RECEIPT_AI_PER_MINUTE):
        assert client.post(url, files=upload()).status_code == 200
    limited = client.post(url, files=upload())
    assert limited.status_code == 429
    assert limited.json()["detail"] == "Zbyt wiele analiz paragonów. Spróbuj za minutę."
    assert limited.headers["retry-after"] == "60"
    assert len(fake_analyzer.calls) == RECEIPT_AI_PER_MINUTE
    assert row_counts(engine) == before


def test_anonymous_and_non_member_cannot_analyze(
    client: TestClient, engine, fake_analyzer: FakeAnalyzer
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    url = f"/api/groups/{group['id']}/receipts/analyze"
    before = row_counts(engine)
    anonymous = TestClient(client.app, base_url="https://testserver", headers=CSRF)
    with anonymous:
        assert anonymous.post(url, files=upload()).status_code == 401
    denied = client.post(url, headers={"X-CSRF-Protection": "0"}, files=upload())
    assert denied.status_code == 403
    outsider = TestClient(
        client.app, base_url="https://testserver", headers={"X-CSRF-Protection": "1"}
    )
    with outsider:
        email = "analyze-outsider@example.org"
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
        response = outsider.post(url, files=upload())
    assert response.status_code == 404
    assert response.json()["detail"] == "Nie znaleziono grupy."
    assert fake_analyzer.calls == []
    assert row_counts(engine) == before


def _asgi(
    app: object,
    path: str,
    headers: list[tuple[bytes, bytes]],
    chunks: list[bytes],
) -> tuple[int, int]:
    reads = {"count": 0}
    status = {"code": 0}

    async def receive() -> dict[str, object]:
        index = reads["count"]
        reads["count"] += 1
        if index >= len(chunks):
            return {"type": "http.request", "body": b"", "more_body": False}
        return {
            "type": "http.request",
            "body": chunks[index],
            "more_body": index < len(chunks) - 1,
        }

    async def send(message: dict[str, object]) -> None:
        if message["type"] == "http.response.start":
            status["code"] = int(message["status"])  # type: ignore[arg-type]

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 443),
    }

    async def run() -> None:
        await app(scope, receive, send)  # type: ignore[operator]

    asyncio.run(run())
    return status["code"], reads["count"]


def _member_headers(
    client: TestClient, *, length: int | None = None
) -> list[tuple[bytes, bytes]]:
    token = client.cookies.get("expense_session")
    headers = [
        (b"content-type", b"multipart/form-data; boundary=bound"),
        (b"x-csrf-protection", b"1"),
        (b"cookie", f"expense_session={token}".encode()),
    ]
    if length is not None:
        headers.append((b"content-length", str(length).encode()))
    return headers


def test_anonymous_upload_is_rejected_before_the_body_is_read(
    client: TestClient,
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    path = f"/api/groups/{group['id']}/receipts/analyze"
    status, reads = _asgi(
        client.app,
        path,
        [
            (b"content-type", b"multipart/form-data; boundary=bound"),
            (b"content-length", b"2000000"),
            (b"x-csrf-protection", b"1"),
        ],
        [b"x" * 1024],
    )
    assert status == 401
    assert reads == 0


def test_oversized_content_length_is_rejected_before_the_body_is_read(
    client: TestClient,
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    path = f"/api/groups/{group['id']}/receipts/analyze"
    status, reads = _asgi(
        client.app,
        path,
        _member_headers(client, length=ANALYZE_BODY_LIMIT + 1),
        [b"x" * 1024],
    )
    assert status == 413
    assert reads == 0


def test_stream_stops_when_the_body_passes_the_cap(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("expense_tracker.api.ANALYZE_BODY_LIMIT", 50)
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    path = f"/api/groups/{group['id']}/receipts/analyze"
    status, reads = _asgi(
        client.app,
        path,
        _member_headers(client),
        [b"y" * 40, b"y" * 40, b"y" * 40, b"y" * 40],
    )
    assert status == 413
    assert reads == 2


def test_malformed_multipart_is_a_polish_client_error(
    client: TestClient, fake_analyzer: FakeAnalyzer
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    response = client.post(
        f"/api/groups/{group['id']}/receipts/analyze",
        content=b"this is not a form",
        headers={"content-type": "multipart/form-data; boundary=bound"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == FORM_REJECTED
    assert fake_analyzer.calls == []


def test_rejected_files_count_and_the_model_stays_idle(
    client: TestClient, fake_analyzer: FakeAnalyzer
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    url = f"/api/groups/{group['id']}/receipts/analyze"
    for _ in range(RECEIPT_AI_PER_MINUTE):
        rejected = client.post(
            url, files=upload(b"not-an-image", "note.txt", "text/plain")
        )
        assert rejected.status_code == 422
    blocked = client.post(url, files=upload())
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Zbyt wiele analiz paragonów. Spróbuj za minutę."
    assert fake_analyzer.calls == []


def test_database_connection_is_released_before_analysis(
    client: TestClient, fake_analyzer: FakeAnalyzer
) -> None:
    group = client.post("/api/groups", json={"name": "Dom"}).json()
    engine = client.app.state.db_engine
    observed: dict[str, int] = {}

    async def analyze(image_base64: str) -> object:
        observed["checked_out"] = engine.pool.checkedout()
        fake_analyzer.calls.append(image_base64)
        return fake_analyzer.result

    fake_analyzer.analyze = analyze  # type: ignore[method-assign]
    response = client.post(
        f"/api/groups/{group['id']}/receipts/analyze", files=upload()
    )
    assert response.status_code == 200
    assert observed["checked_out"] == 0
