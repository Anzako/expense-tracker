import asyncio
from base64 import b64encode
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from anthropic import APIConnectionError
from PIL import Image
from pydantic import ValidationError

from expense_tracker.anthropic_receipts import AnthropicReceiptAnalyzer
from expense_tracker.config import Settings
from expense_tracker.errors import InvalidData
from expense_tracker.receipt_analysis import ReceiptAnalysis, ReceiptAnalysisError


def settings(**kwargs):
    return Settings(
        _env_file=None,
        postgres_password="test-only",
        receipt_ai_provider="anthropic",
        anthropic_api_key="test-key",
        **kwargs,
    )


def draft():
    return {
        "store": None,
        "purchase_date": "2026-11-07",
        "currency": "PLN",
        "total_minor": 1234,
        "items": [
            {
                "name": "Chleb",
                "quantity": "1",
                "amount_minor": 1234,
                "discount_minor": None,
                "suggested_category": None,
            }
        ],
        "warnings": [],
    }


def image():
    buffer = BytesIO()
    Image.new("RGB", (20, 20), "white").save(buffer, "PNG")
    return b64encode(buffer.getvalue()).decode()


def run_adapter(payload=None, stop_reason="tool_use", error=None):
    client = AsyncMock()
    client.messages.create.return_value = SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="tool_use", name="receipt_draft", input=payload)],
    )
    client.messages.create.side_effect = error
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=client)
    context.__aexit__ = AsyncMock(return_value=False)
    with patch(
        "expense_tracker.anthropic_receipts.AsyncAnthropic", return_value=context
    ) as sdk:
        result = asyncio.run(AnthropicReceiptAnalyzer(settings()).analyze(image()))
    return result, client.messages.create.call_args.kwargs, sdk.call_args.kwargs


def test_synthetic_image_and_structured_draft():
    result, request, options = run_adapter(draft())
    assert result.total_minor == 1234
    assert result.store is None
    assert result.warnings == []
    assert request["messages"][0]["content"][0]["source"]["media_type"] == "image/png"
    assert request["tool_choice"] == {"type": "tool", "name": "receipt_draft"}
    assert options["max_retries"] == 0
    assert options["timeout"] == 30
    assert request["max_tokens"] == 4096


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (12.34, None),
        ("1234", 1234),
        (True, None),
        (-1, None),
        (1_000_000_000, None),
    ],
)
def test_money_is_coerced_or_blanked_before_strict_validation(amount, expected):
    payload = draft()
    payload["total_minor"] = amount
    result, _, _ = run_adapter(payload)
    assert result.total_minor == expected
    assert result.total_minor is None or type(result.total_minor) is int


def test_inconsistent_sum_is_visible_and_not_corrected():
    payload = draft()
    payload["total_minor"] = 2000
    result, _, _ = run_adapter(payload)
    assert result.total_minor == 2000
    assert result.items[0].amount_minor == 1234
    assert any("Suma pozycji" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    ("total", "warning_fragment"),
    [
        (1000, "Suma pozycji"),
        (1234, "brakujących danych"),
        (2000, "brakujących danych"),
    ],
)
def test_partial_item_sum_warns_without_filling_missing_amount(total, warning_fragment):
    payload = draft()
    payload["total_minor"] = total
    payload["items"].append(payload["items"][0] | {"amount_minor": None})
    result, _, _ = run_adapter(payload)
    assert result.total_minor == total
    assert [item.amount_minor for item in result.items] == [1234, None]
    assert len(result.warnings) == 1
    assert warning_fragment in result.warnings[0]
    result.check_totals()
    assert len(result.warnings) == 1


def test_discount_not_subtracted_twice():
    payload = draft()
    payload["items"][0]["discount_minor"] = 100
    result, _, _ = run_adapter(payload)
    assert result.warnings == []


@pytest.mark.parametrize("reason", ["max_tokens", "end_turn", "refusal"])
def test_incomplete_response_rejected(reason):
    with pytest.raises(ReceiptAnalysisError, match="kompletnego"):
        run_adapter(draft(), stop_reason=reason)


def test_api_error_is_safe():
    error = APIConnectionError(
        request=httpx.Request("POST", "https://api.anthropic.com")
    )
    with pytest.raises(ReceiptAnalysisError, match="niedostępna") as exc:
        run_adapter(error=error)
    assert exc.value.__cause__ is None


def test_disabled_never_constructs_client():
    config = Settings(_env_file=None, postgres_password="test-only")
    with patch("expense_tracker.anthropic_receipts.AsyncAnthropic") as sdk:
        with pytest.raises(ReceiptAnalysisError, match="wyłączona"):
            asyncio.run(AnthropicReceiptAnalyzer(config).analyze(image()))
        sdk.assert_not_called()


def test_invalid_image_never_constructs_client():
    with patch("expense_tracker.anthropic_receipts.AsyncAnthropic") as sdk:
        with pytest.raises(InvalidData):
            asyncio.run(AnthropicReceiptAnalyzer(settings()).analyze("not-base64"))
        sdk.assert_not_called()


def test_missing_fields_stay_null():
    payload = dict.fromkeys(
        ["store", "purchase_date", "currency", "total_minor", "items"]
    )
    payload["warnings"] = ["Nieczytelny paragon"]
    result, _, _ = run_adapter(payload)
    assert result.total_minor is None
    assert result.items is None


def test_date_and_unknown_fields_validated():
    payload = draft()
    payload["purchase_date"] = "2026-02-30"
    with pytest.raises(ValidationError):
        ReceiptAnalysis.model_validate(payload)
    payload = draft() | {"confirmed": True}
    with pytest.raises(ValidationError):
        ReceiptAnalysis.model_validate(payload)


def test_provider_requires_key_and_secret_hidden():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None, postgres_password="test", receipt_ai_provider="anthropic"
        )
    assert "test-key" not in repr(settings())


@pytest.mark.parametrize(
    "field,value",
    [
        ("receipt_ai_timeout_seconds", 0),
        ("receipt_ai_max_tokens", 9000),
        ("anthropic_model", ""),
    ],
)
def test_config_bounds(field, value):
    with pytest.raises(ValidationError):
        settings(**{field: value})


def test_real_sdk_serializes_request_with_mock_http_transport():
    import json

    from anthropic import AsyncAnthropic

    calls = []

    def respond(request):
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-5-5",
                "stop_reason": "tool_use",
                "stop_sequence": None,
                "content": [
                    {
                        "type": "tool_use",
                        "id": "tool_test",
                        "name": "receipt_draft",
                        "input": draft(),
                    }
                ],
                "usage": {"input_tokens": 100, "output_tokens": 100},
            },
        )

    async def run():
        client = AsyncAnthropic(
            api_key="test-key",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond)),
        )
        with patch(
            "expense_tracker.anthropic_receipts.AsyncAnthropic", return_value=client
        ):
            return await AnthropicReceiptAnalyzer(settings()).analyze(image())

    result = asyncio.run(run())
    assert result.total_minor == 1234
    assert len(calls) == 1
    assert calls[0]["tools"][0]["input_schema"]["additionalProperties"] is False
