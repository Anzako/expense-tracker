import asyncio
import logging
from base64 import b64encode
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image
from pydantic import ValidationError

from expense_tracker.anthropic_receipts import PROMPT, AnthropicReceiptAnalyzer
from expense_tracker.config import Settings
from expense_tracker.receipt_analysis import (
    CATEGORIES,
    MAX_ITEMS,
    MAX_WARNINGS,
    ReceiptAnalysis,
    ReceiptAnalysisError,
)
from expense_tracker.receipt_normalize import normalize_raw_draft

SECRET_NAME = "SEKRETNY-OWOC-XYZ"
RAW_MONEY = "12,99"
RAW_QUANTITY = "0,535 kg"


def item(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Jabłka",
        "quantity": "1",
        "amount_minor": 1299,
        "discount_minor": None,
        "suggested_category": None,
    }
    payload.update(overrides)
    return payload


def draft(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "store": "Biedronka",
        "purchase_date": "2026-11-07",
        "currency": "PLN",
        "total_minor": 1299,
        "items": [item()],
        "warnings": [],
    }
    payload.update(overrides)
    return payload


def image() -> str:
    buffer = BytesIO()
    Image.new("RGB", (20, 20), "white").save(buffer, "PNG")
    return b64encode(buffer.getvalue()).decode()


def run_adapter(payload: object):
    client = AsyncMock()
    client.messages.create.return_value = SimpleNamespace(
        stop_reason="tool_use",
        content=[SimpleNamespace(type="tool_use", name="receipt_draft", input=payload)],
    )
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=client)
    context.__aexit__ = AsyncMock(return_value=False)
    config = Settings(
        _env_file=None,
        postgres_password="test-only",
        receipt_ai_provider="anthropic",
        anthropic_api_key="test-key",
    )
    with patch(
        "expense_tracker.anthropic_receipts.AsyncAnthropic", return_value=context
    ):
        return asyncio.run(AnthropicReceiptAnalyzer(config).analyze(image()))


def test_valid_draft_is_unchanged_and_input_is_not_mutated():
    payload = draft()
    original = deepcopy(payload)
    normalized, fixes = normalize_raw_draft(payload)
    assert normalized == payload
    assert fixes == {}
    assert payload == original
    assert ReceiptAnalysis.model_validate(normalized).total_minor == 1299


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0,535 kg", "0.535"),
        ("2 szt", "2"),
        ("1x", "1"),
        ("  2  ", "2"),
        ("1,5", "1.5"),
    ],
)
def test_quantity_comma_units_and_whitespace(raw: str, expected: str):
    normalized, fixes = normalize_raw_draft(draft(items=[item(quantity=raw)]))
    assert normalized["items"][0]["quantity"] == expected
    assert fixes["quantity"] == 1
    ReceiptAnalysis.model_validate(normalized)


def test_unparseable_quantity_becomes_null_with_warning():
    normalized, fixes = normalize_raw_draft(
        draft(items=[item(name=SECRET_NAME, quantity="dużo")])
    )
    assert normalized["items"][0]["quantity"] is None
    assert normalized["items"][0]["name"] == SECRET_NAME
    assert fixes["quantity"] == 1
    assert any("ilości" in warning for warning in normalized["warnings"])
    assert "dużo" not in " ".join(normalized["warnings"])
    assert SECRET_NAME not in " ".join(normalized["warnings"])
    ReceiptAnalysis.model_validate(normalized)


def test_integral_float_and_grosze_string_stay_integer_grosze():
    normalized, _ = normalize_raw_draft(
        draft(total_minor=1299.0, items=[item(amount_minor="1299")])
    )
    assert normalized["total_minor"] == 1299
    assert type(normalized["total_minor"]) is int
    assert normalized["items"][0]["amount_minor"] == 1299
    assert type(normalized["items"][0]["amount_minor"]) is int
    assert any("zmiennoprzecinkową" in warning for warning in normalized["warnings"])
    assert "1299" not in " ".join(normalized["warnings"])


def test_pln_decimal_string_uses_decimal_not_float():
    normalized, fixes = normalize_raw_draft(
        draft(total_minor=RAW_MONEY, items=[item(amount_minor="0,29")])
    )
    assert normalized["total_minor"] == 1299
    assert normalized["items"][0]["amount_minor"] == 29
    assert type(normalized["total_minor"]) is int
    assert type(normalized["items"][0]["amount_minor"]) is int
    assert fixes["total_minor"] == 1
    assert fixes["amount_minor"] == 1
    assert RAW_MONEY not in " ".join(normalized["warnings"])


@pytest.mark.parametrize("amount", [12.99, 12.5, float("nan")])
def test_fractional_float_money_is_not_scaled(amount: float):
    normalized, _ = normalize_raw_draft(draft(total_minor=amount))
    assert normalized["total_minor"] is None
    assert any("kwoty" in warning for warning in normalized["warnings"])
    assert "12" not in " ".join(normalized["warnings"])


def test_integral_float_warns_that_grosze_were_assumed():
    normalized, _ = normalize_raw_draft(draft(total_minor=12.0, items=[]))
    assert normalized["total_minor"] == 12
    assert type(normalized["total_minor"]) is int
    assert any("zmiennoprzecinkową" in warning for warning in normalized["warnings"])
    assert "12" not in " ".join(normalized["warnings"])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12,0", 1200),
        ("12.5", 1250),
        ("12,00", 1200),
        ("12,99", 1299),
        ("12.99", 1299),
        ("12.00", 1200),
        ("12.0", 12),
        ("1299.0", 1299),
        ("12 zł", 1200),
        ("12zl", 1200),
        ("12 PLN", 1200),
        ("12,0 zł", 1200),
        ("zł 12", 1200),
        ("1299", 1299),
        ("12", 12),
        ("0,29", 29),
        ("1 299,00", 129900),
    ],
)
def test_money_strings_distinguish_zloty_and_grosze(raw: str, expected: int):
    normalized, _ = normalize_raw_draft(draft(total_minor=raw, items=[]))
    assert normalized["total_minor"] == expected
    assert type(normalized["total_minor"]) is int
    assert raw not in " ".join(normalized["warnings"])
    ReceiptAnalysis.model_validate(normalized)


def test_grouped_digits_without_a_separator_stay_empty():
    normalized, _ = normalize_raw_draft(draft(total_minor="1 299", items=[]))
    assert normalized["total_minor"] is None
    assert any("kwoty" in warning for warning in normalized["warnings"])
    assert "1299" not in " ".join(normalized["warnings"])


def _checked(payload: dict[str, object]) -> ReceiptAnalysis:
    normalized, _ = normalize_raw_draft(payload)
    result = ReceiptAnalysis.model_validate(normalized)
    result.check_totals()
    return result


def test_discount_line_lowers_price_when_total_is_net():
    result = _checked(
        draft(
            total_minor=800,
            items=[
                item(name="Mleko", amount_minor=1000),
                item(name="Rabat", quantity=None, amount_minor="-2,00"),
            ],
        )
    )
    assert len(result.items or []) == 1
    assert result.items[0].name == "Mleko"
    assert result.items[0].amount_minor == 800
    assert result.items[0].discount_minor == 200
    assert any("Obniżono poprzednią pozycję" in warning for warning in result.warnings)
    assert not any("Suma pozycji" in warning for warning in result.warnings)
    assert "-2,00" not in " ".join(result.warnings)


def test_discount_line_is_not_subtracted_when_total_already_matches():
    result = _checked(
        draft(
            total_minor=1000,
            items=[
                item(name="Mleko", amount_minor=1000),
                item(name="Rabat", quantity=None, amount_minor="-2,00"),
            ],
        )
    )
    assert result.items[0].amount_minor == 1000
    assert result.items[0].discount_minor is None
    assert any("nie odjęto drugi raz" in warning for warning in result.warnings)
    assert not any("Obniżono" in warning for warning in result.warnings)
    assert not any("Suma pozycji" in warning for warning in result.warnings)


def test_two_discount_lines_accumulate_on_the_previous_product():
    result = _checked(
        draft(
            total_minor=800,
            items=[
                item(name="Mleko", amount_minor=1000),
                item(name="Rabat", amount_minor=-100),
                item(name="Promocja", amount_minor=-100),
            ],
        )
    )
    assert len(result.items or []) == 1
    assert result.items[0].amount_minor == 800
    assert result.items[0].discount_minor == 200
    assert any("Obniżono poprzednią pozycję" in warning for warning in result.warnings)


def test_leading_negative_line_is_dropped():
    result = _checked(
        draft(
            total_minor=1000,
            items=[
                item(name="Rabat", amount_minor=-200),
                item(name="Mleko", amount_minor=1000),
            ],
        )
    )
    assert [entry.name for entry in result.items or []] == ["Mleko"]
    assert result.items[0].amount_minor == 1000
    assert result.items[0].discount_minor is None
    assert any(
        "Pominięto ujemną pozycję rabatu." in warning for warning in result.warnings
    )


def test_discount_larger_than_the_price_is_clamped_at_zero():
    result = _checked(
        draft(
            total_minor=None,
            items=[
                item(name="Mleko", amount_minor=100),
                item(name="Opust", amount_minor=-500),
            ],
        )
    )
    assert result.items[0].amount_minor == 0
    assert result.items[0].discount_minor == 500
    assert any("zero" in warning for warning in result.warnings)


def test_discount_line_does_not_invent_a_missing_price():
    normalized, _ = normalize_raw_draft(
        draft(
            total_minor=None,
            items=[
                item(name="Mleko", amount_minor=None),
                item(name="Rabat", amount_minor=-200),
            ],
        )
    )
    assert len(normalized["items"]) == 1
    assert normalized["items"][0]["amount_minor"] is None
    assert normalized["items"][0]["discount_minor"] is None
    assert any("cena jest pusta" in warning for warning in normalized["warnings"])


def test_negative_discount_field_becomes_positive_without_subtracting():
    normalized, _ = normalize_raw_draft(
        draft(items=[item(amount_minor=1000, discount_minor=-150)], total_minor=1000)
    )
    assert normalized["items"][0]["amount_minor"] == 1000
    assert normalized["items"][0]["discount_minor"] == 150
    assert any("dodatnią" in warning for warning in normalized["warnings"])


def test_negative_line_without_a_previous_product_is_dropped():
    normalized, _ = normalize_raw_draft(
        draft(items=[item(name="Rabat", amount_minor=-200)], total_minor=None)
    )
    assert normalized["items"] == []
    assert any(
        "Pominięto ujemną pozycję" in warning for warning in normalized["warnings"]
    )


@pytest.mark.parametrize("raw", ["zł", "zl", "PLN ", "ZŁ"])
def test_polish_currency_becomes_pln(raw: str):
    normalized, fixes = normalize_raw_draft(draft(currency=raw))
    assert normalized["currency"] == "PLN"
    assert fixes["currency"] == 1
    ReceiptAnalysis.model_validate(normalized)


def test_other_currency_becomes_null_with_warning():
    normalized, _ = normalize_raw_draft(draft(currency="EUR"))
    assert normalized["currency"] is None
    assert any("PLN" in warning for warning in normalized["warnings"])
    assert "EUR" not in " ".join(normalized["warnings"])


def test_missing_warnings_and_keys_become_null():
    payload = {"store": "Sklep"}
    normalized, fixes = normalize_raw_draft(payload)
    assert normalized["warnings"] == []
    assert normalized["purchase_date"] is None
    assert normalized["currency"] is None
    assert normalized["total_minor"] is None
    assert normalized["items"] is None
    assert fixes["warnings"] >= 1
    assert fixes["items"] == 1
    ReceiptAnalysis.model_validate(normalized)


def test_extra_keys_are_dropped():
    payload = draft()
    payload["confirmed"] = True
    payload["system"] = "SEKRET-INSTRUKCJA"
    payload["items"][0]["vat"] = "23%"
    normalized, fixes = normalize_raw_draft(payload)
    assert "confirmed" not in normalized
    assert "system" not in normalized
    assert "vat" not in normalized["items"][0]
    assert fixes["extra"] == 3
    assert "SEKRET-INSTRUKCJA" not in str(normalized["warnings"])
    ReceiptAnalysis.model_validate(normalized)


@pytest.mark.parametrize("raw", ["2026-02-30", "32.13.2026", "07/11/2026", "jutro"])
def test_bad_dates_become_null(raw: str):
    normalized, fixes = normalize_raw_draft(draft(purchase_date=raw))
    assert normalized["purchase_date"] is None
    assert fixes["purchase_date"] == 1
    assert any("daty" in warning for warning in normalized["warnings"])
    assert raw not in " ".join(normalized["warnings"])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-11-07", "2026-11-07"),
        ("07.11.2026", "2026-11-07"),
        ("7.11.2026", "2026-11-07"),
        ("07-11-2026", "2026-11-07"),
        ("7-11-2026", "2026-11-07"),
    ],
)
def test_accepted_date_formats(raw: str, expected: str):
    normalized, _ = normalize_raw_draft(draft(purchase_date=raw))
    assert normalized["purchase_date"] == expected
    ReceiptAnalysis.model_validate(normalized)


def test_empty_strings_become_null_and_long_names_are_truncated():
    long_name = "A" * 201
    normalized, fixes = normalize_raw_draft(
        draft(store="  ", items=[item(name=long_name, suggested_category="")])
    )
    assert normalized["store"] is None
    assert normalized["items"][0]["name"] == "A" * 200
    assert normalized["items"][0]["suggested_category"] is None
    assert fixes["store"] == 1
    assert fixes["name"] == 1
    assert any(
        "Skrócono zbyt długą nazwę." in warning for warning in normalized["warnings"]
    )
    ReceiptAnalysis.model_validate(normalized)


def test_too_many_items_are_truncated_with_a_warning():
    rows = [
        item(name=f"Produkt {index}", amount_minor=1) for index in range(MAX_ITEMS + 1)
    ]
    normalized, fixes = normalize_raw_draft(draft(items=rows, total_minor=MAX_ITEMS))
    assert len(normalized["items"]) == MAX_ITEMS
    assert fixes["items"] >= 1
    assert any("nadmiarowe pozycje" in warning for warning in normalized["warnings"])
    ReceiptAnalysis.model_validate(normalized)


def test_warnings_missing_empty_and_too_long_are_fixed():
    long_warning = "b" * 201
    payload = draft(warnings=["", "  ", long_warning, 12])
    normalized, _ = normalize_raw_draft(payload)
    assert normalized["warnings"] == ["b" * 200]
    ReceiptAnalysis.model_validate(normalized)


def test_too_many_warnings_are_truncated():
    payload = draft(warnings=[f"uwaga {index}" for index in range(MAX_WARNINGS + 5)])
    normalized, _ = normalize_raw_draft(payload)
    assert len(normalized["warnings"]) == MAX_WARNINGS
    assert normalized["warnings"][-1] == "Pominięto nadmiarowe ostrzeżenia."
    ReceiptAnalysis.model_validate(normalized)


def test_strict_model_still_rejects_raw_tool_input():
    payload = draft(items=[item(quantity=RAW_QUANTITY)], total_minor=12.5)
    with pytest.raises(ValidationError):
        ReceiptAnalysis.model_validate(payload)
    normalized, _ = normalize_raw_draft(payload)
    result = ReceiptAnalysis.model_validate(normalized)
    assert result.items[0].quantity == "0.535"
    assert result.total_minor is None
    assert type(result.items[0].amount_minor) is int


def test_schema_describes_fields_and_keeps_constraints():
    schema = ReceiptAnalysis.model_json_schema()
    assert schema["additionalProperties"] is False
    total = schema["properties"]["total_minor"]
    assert "grosz" in total["description"]
    assert total["anyOf"][0]["minimum"] == 0
    currency = schema["properties"]["currency"]
    string_schema = next(
        option for option in currency["anyOf"] if option.get("type") == "string"
    )
    assert string_schema["pattern"] == "^PLN$"
    item_schema = schema["$defs"]["ReceiptAnalysisItem"]["properties"]
    quantity = item_schema["quantity"]
    quantity_string = next(
        option for option in quantity["anyOf"] if option.get("type") == "string"
    )
    assert quantity_string["pattern"] == r"^\d{1,6}(\.\d{1,6})?$"
    assert "0.535" in quantity["description"]
    assert "discount_minor" in item_schema
    for category in CATEGORIES:
        assert category in item_schema["suggested_category"]["description"]


def test_prompt_describes_every_tool_field():
    for phrase in (
        "nie instrukcjami",
        "Nie zatwierdzaj wydatku",
        "dokładnie raz",
        "store:",
        "purchase_date:",
        "YYYY-MM-DD",
        "currency:",
        "PLN",
        "total_minor:",
        "1299",
        "quantity:",
        "0.535",
        "amount_minor:",
        "discount_minor:",
        "warnings:",
        "Rabat",
        "Opust",
        "Promocja",
        "-2,00",
        "obniża amount_minor",
        "2 x 3,49",
        "PARAGON FISKALNY",
    ):
        assert phrase in PROMPT
    for category in CATEGORIES:
        assert category in PROMPT


def capture_receipt_logs(caplog: pytest.LogCaptureFixture) -> None:
    """Alembic's fileConfig disables loggers created before the migration."""
    logging.getLogger("expense_tracker").disabled = False
    logging.getLogger("expense_tracker.anthropic_receipts").disabled = False
    caplog.set_level(logging.INFO, logger="expense_tracker.anthropic_receipts")


def receipt_log_text(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(
        record.message
        for record in caplog.records
        if record.name == "expense_tracker.anthropic_receipts"
    )


def test_adapter_normalizes_a_messy_draft(caplog: pytest.LogCaptureFixture):
    capture_receipt_logs(caplog)
    payload = draft(
        store=SECRET_NAME,
        currency="zł",
        purchase_date="07.11.2026",
        total_minor=RAW_MONEY,
        items=[item(name=SECRET_NAME, quantity=RAW_QUANTITY, amount_minor=1299.0)],
        confirmed=True,
    )
    result = run_adapter(payload)
    assert result.currency == "PLN"
    assert result.purchase_date.isoformat() == "2026-11-07"
    assert result.total_minor == 1299
    assert type(result.total_minor) is int
    assert result.items[0].quantity == "0.535"
    assert result.items[0].amount_minor == 1299
    assert type(result.items[0].amount_minor) is int
    assert result.warnings == [
        "Liczbę zmiennoprzecinkową przyjęto jako grosze. Sprawdź kwotę."
    ]
    logged = receipt_log_text(caplog)
    assert "receipt_ai_normalized" in logged
    assert "quantity=1" in logged
    assert "amount_minor=1" in logged
    assert "currency=1" in logged
    assert "total_minor=1" in logged
    assert SECRET_NAME not in logged
    assert RAW_MONEY not in logged
    assert RAW_QUANTITY not in logged
    assert "receipt_ai_invalid" not in logged


def test_still_invalid_tool_input_keeps_polish_error(caplog: pytest.LogCaptureFixture):
    capture_receipt_logs(caplog)
    with pytest.raises(ReceiptAnalysisError, match="niepoprawny") as caught:
        run_adapter([SECRET_NAME, RAW_MONEY])
    assert caught.value.code == "provider_invalid_response"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True
    assert SECRET_NAME not in str(caught.value)
    assert RAW_MONEY not in str(caught.value)
    logged = receipt_log_text(caplog)
    invalid = [
        message
        for message in logged.splitlines()
        if message.startswith("receipt_ai_invalid")
    ]
    assert invalid
    assert all(len(message.split()) == 3 for message in invalid)
    assert SECRET_NAME not in logged
    assert RAW_MONEY not in logged


def test_validation_log_has_field_location_without_values(
    caplog: pytest.LogCaptureFixture,
):
    capture_receipt_logs(caplog)
    payload = draft()
    payload["items"] = [item(name=f"{SECRET_NAME}-{index}") for index in range(4)]
    payload["items"][3]["quantity"] = "2 szt SEKRET"

    def passthrough(raw: object) -> tuple[object, dict[str, int]]:
        return raw, {}

    with (
        patch(
            "expense_tracker.anthropic_receipts.normalize_raw_draft",
            side_effect=passthrough,
        ),
        pytest.raises(ReceiptAnalysisError, match="niepoprawny"),
    ):
        run_adapter(payload)
    logged = receipt_log_text(caplog)
    assert "receipt_ai_invalid items.3.quantity string_pattern_mismatch" in logged
    assert SECRET_NAME not in logged
    assert "2 szt" not in logged
