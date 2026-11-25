"""Coerce a model tool payload toward ReceiptAnalysis. Never persists a draft.

Money leaves this module only as int grosze or null. Decimal parses text;
binary floats are never scaled into grosze.
"""

import math
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from expense_tracker.receipt_analysis import (
    MAX_ITEMS,
    MAX_WARNINGS,
    QUANTITY_PATTERN,
    fold_label,
)

_MAX_MINOR = 999_999_999
_ABSENT = "absent"
_BLANK = "blank"
_OK = "ok"
_COERCED = "coerced"
_INVALID = "invalid"
_NEGATIVE = "negative"
_TRUNCATED = "truncated"
_TOP_FIELDS = (
    "store",
    "purchase_date",
    "currency",
    "total_minor",
    "items",
    "warnings",
)
_ITEM_FIELDS = (
    "name",
    "quantity",
    "amount_minor",
    "discount_minor",
    "suggested_category",
)
_ACCEPTED_CURRENCY = {"pln", "zl"}
_QUANTITY_CANON = re.compile(QUANTITY_PATTERN)
_QUANTITY_TEXT = re.compile(
    r"""
    ^\s*
    (?P<num>\d{1,6}(?:[.,]\d{1,6})?)
    (?:\s*(?P<unit>sztuki|sztuka|sztuk|szt|dag|kg|ml|g|l|x|×)\.?)?
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)
_MONEY_TEXT = re.compile(
    r"""
    ^\s*
    (?:(?P<prefix>zł|zl|pln)\.?\s*)?
    (?P<sign>[+-])?\s*
    (?P<whole>\d{1,3}(?:[ \u00a0]\d{3})+|\d{1,12})
    (?P<frac>[.,]\d{1,4})?
    \s*
    (?:(?P<suffix>zł|zl|pln)\.?)?
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)
_DATE_FORMATS = (
    re.compile(r"^(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})$"),
    re.compile(r"^(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?P<y>\d{4})$"),
    re.compile(r"^(?P<d>\d{1,2})-(?P<m>\d{1,2})-(?P<y>\d{4})$"),
)

_WARN_QUANTITY = "Nie udało się odczytać ilości. Pole pozostawiono puste."
_WARN_MONEY = "Nie udało się odczytać kwoty. Pole pozostawiono puste."
_WARN_CURRENCY = "Waluta inna niż PLN. Pole pozostawiono puste."
_WARN_DATE = "Nie udało się odczytać daty. Pole pozostawiono puste."
_WARN_NEGATIVE_TOTAL = "Ujemną sumę pozostawiono pustą."
_WARN_NEGATIVE_DISCOUNT = "Ujemny rabat zapisano jako kwotę dodatnią."
_WARN_DISCOUNT_APPLIED = (
    "Obniżono poprzednią pozycję o rabat z osobnej linii. Sprawdź kwotę."
)
_WARN_DISCOUNT_ALREADY_NET = (
    "Osobnej linii rabatu nie odjęto drugi raz, bo suma pozycji "
    "już równa się sumie paragonu."
)
_WARN_DISCOUNT_DROPPED = "Pominięto ujemną pozycję rabatu."
_WARN_DISCOUNT_NO_PRICE = (
    "Pominięto ujemną pozycję rabatu, bo poprzednia cena jest pusta."
)
_WARN_DISCOUNT_CLAMPED = (
    "Rabat był większy niż cena pozycji. Kwotę ustawiono na zero. Sprawdź kwotę."
)
_WARN_FLOAT_GROSZE = "Liczbę zmiennoprzecinkową przyjęto jako grosze. Sprawdź kwotę."
_WARN_TRUNCATED = "Skrócono zbyt długą nazwę."
_WARN_CATEGORY = "Nie udało się odczytać kategorii."
_WARN_CATEGORY_TRUNCATED = "Skrócono zbyt długą kategorię."
_WARN_STORE = "Nie udało się odczytać nazwy sprzedawcy."
_WARN_NAME = "Nie udało się odczytać nazwy pozycji."
_WARN_ITEMS = "Pominięto nadmiarowe pozycje paragonu."
_WARN_WARNINGS = "Pominięto nadmiarowe ostrzeżenia."
_WARN_ITEMS_UNREADABLE = "Nie udało się odczytać listy pozycji."
_WARN_ITEM_DROPPED = "Pominięto nieczytelną pozycję."


def normalize_raw_draft(raw: object) -> tuple[object, dict[str, int]]:
    """Return a ReceiptAnalysis-shaped dict and fix counts by field name.

    Counts are safe to log. The dict's warnings explain blanked or shortened
    fields and do not repeat the model's raw values. A non-dict is returned
    unchanged so the strict model still rejects it.
    """
    if not isinstance(raw, dict):
        return raw, {}
    fixes: dict[str, int] = {}
    notes: list[str] = []
    total_minor = _optional_total(raw, fixes, notes)
    payload = {
        "store": _optional_text(
            raw,
            "store",
            fixes,
            notes,
            invalid_note=_WARN_STORE,
            truncate_note=_WARN_TRUNCATED,
        ),
        "purchase_date": _optional_date(raw, fixes, notes),
        "currency": _optional_currency(raw, fixes, notes),
        "total_minor": total_minor,
        "items": _optional_items(raw, fixes, notes, total_minor),
        "warnings": _optional_warnings(raw, fixes, notes),
    }
    extra = sum(1 for key in raw if key not in _TOP_FIELDS)
    if extra:
        _bump(fixes, "extra", extra)
    return payload, fixes


def _optional_text(
    raw: dict[str, object],
    key: str,
    fixes: dict[str, int],
    notes: list[str],
    *,
    invalid_note: str,
    truncate_note: str,
) -> str | None:
    if key not in raw:
        _bump(fixes, key)
        return None
    text, status = _text(raw[key])
    _record_text(key, status, fixes, notes, invalid_note, truncate_note)
    return text


def _record_text(
    key: str,
    status: str,
    fixes: dict[str, int],
    notes: list[str],
    invalid_note: str,
    truncate_note: str,
) -> None:
    if status in {_OK, _ABSENT}:
        return
    _bump(fixes, key)
    if status == _TRUNCATED:
        _note(notes, truncate_note)
    elif status == _INVALID:
        _note(notes, invalid_note)


def _optional_date(
    raw: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> str | None:
    if "purchase_date" not in raw:
        _bump(fixes, "purchase_date")
        return None
    text, status = _date_text(raw["purchase_date"])
    if status not in {_OK, _ABSENT}:
        _bump(fixes, "purchase_date")
    if status == _INVALID:
        _note(notes, _WARN_DATE)
    return text


def _optional_currency(
    raw: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> str | None:
    if "currency" not in raw:
        _bump(fixes, "currency")
        return None
    text, status = _currency(raw["currency"])
    if status not in {_OK, _ABSENT}:
        _bump(fixes, "currency")
    if status == _INVALID:
        _note(notes, _WARN_CURRENCY)
    return text


def _optional_total(
    raw: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> int | None:
    if "total_minor" not in raw:
        _bump(fixes, "total_minor")
        return None
    minor, status = _money(raw["total_minor"])
    _warn_if_float(raw["total_minor"], status, notes)
    if status not in {_OK, _ABSENT}:
        _bump(fixes, "total_minor")
    if status == _NEGATIVE:
        _note(notes, _WARN_NEGATIVE_TOTAL)
        return None
    if status == _INVALID:
        _note(notes, _WARN_MONEY)
        return None
    return minor


def _optional_items(
    raw: dict[str, object],
    fixes: dict[str, int],
    notes: list[str],
    total_minor: int | None,
) -> list[dict[str, object]] | None:
    if "items" not in raw:
        _bump(fixes, "items")
        return None
    value = raw["items"]
    if value is None:
        return None
    if not isinstance(value, list):
        _bump(fixes, "items")
        _note(notes, _WARN_ITEMS_UNREADABLE)
        return None
    kept: list[dict[str, object]] = []
    for entry in value:
        if not isinstance(entry, dict):
            _bump(fixes, "items")
            _note(notes, _WARN_ITEM_DROPPED)
            continue
        extra = sum(1 for key in entry if key not in _ITEM_FIELDS)
        if extra:
            _bump(fixes, "extra", extra)
        negative = _negative_line_amount(entry, fixes, notes)
        if negative is not None:
            _bump(fixes, "items")
            _apply_discount_line(kept, negative, total_minor, fixes, notes)
            continue
        for field in _ITEM_FIELDS:
            if field not in entry:
                _bump(fixes, field)
        kept.append(_item(entry, fixes, notes))
    if len(kept) > MAX_ITEMS:
        del kept[MAX_ITEMS:]
        _bump(fixes, "items")
        _note(notes, _WARN_ITEMS)
    return kept


def _negative_line_amount(
    entry: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> int | None:
    if "amount_minor" not in entry:
        return None
    raw_amount = entry["amount_minor"]
    minor, status = _money(raw_amount)
    _warn_if_float(raw_amount, status, notes)
    if status != _NEGATIVE or minor is None:
        return None
    _bump(fixes, "amount_minor")
    return minor


def _apply_discount_line(
    kept: list[dict[str, object]],
    rabat: int,
    total_minor: int | None,
    fixes: dict[str, int],
    notes: list[str],
) -> None:
    """Fold one negative line into the previous product's final price."""
    if not kept:
        _note(notes, _WARN_DISCOUNT_DROPPED)
        return
    previous = kept[-1]
    amount = previous["amount_minor"]
    if type(amount) is not int:
        _note(notes, _WARN_DISCOUNT_NO_PRICE)
        return
    priced = _priced_sum(kept)
    if total_minor is not None and priced is not None and priced == total_minor:
        _note(notes, _WARN_DISCOUNT_ALREADY_NET)
        return
    reduced = amount - rabat
    if reduced < 0:
        reduced = 0
        _note(notes, _WARN_DISCOUNT_CLAMPED)
    previous["amount_minor"] = reduced
    _bump(fixes, "amount_minor")
    current = previous["discount_minor"]
    combined = rabat if type(current) is not int else current + rabat
    previous["discount_minor"] = min(combined, _MAX_MINOR)
    _bump(fixes, "discount_minor")
    _note(notes, _WARN_DISCOUNT_APPLIED)


def _priced_sum(kept: list[dict[str, object]]) -> int | None:
    total = 0
    for entry in kept:
        amount = entry["amount_minor"]
        if type(amount) is not int:
            return None
        total += amount
    return total


def _item(
    entry: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> dict[str, object]:
    return {
        "name": _item_text(
            entry,
            "name",
            fixes,
            notes,
            invalid_note=_WARN_NAME,
            truncate_note=_WARN_TRUNCATED,
        ),
        "quantity": _item_quantity(entry, fixes, notes),
        "amount_minor": _item_amount(entry, fixes, notes),
        "discount_minor": _item_discount(entry, fixes, notes),
        "suggested_category": _item_text(
            entry,
            "suggested_category",
            fixes,
            notes,
            invalid_note=_WARN_CATEGORY,
            truncate_note=_WARN_CATEGORY_TRUNCATED,
        ),
    }


def _item_text(
    entry: dict[str, object],
    key: str,
    fixes: dict[str, int],
    notes: list[str],
    *,
    invalid_note: str,
    truncate_note: str,
) -> str | None:
    if key not in entry:
        return None
    text, status = _text(entry[key])
    _record_text(key, status, fixes, notes, invalid_note, truncate_note)
    return text


def _item_quantity(
    entry: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> str | None:
    if "quantity" not in entry:
        return None
    text, status = _quantity(entry["quantity"])
    if status not in {_OK, _ABSENT}:
        _bump(fixes, "quantity")
    if status == _INVALID:
        _note(notes, _WARN_QUANTITY)
    return text


def _item_amount(
    entry: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> int | None:
    return _non_negative_money(entry, "amount_minor", fixes, notes)


def _item_discount(
    entry: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> int | None:
    if "discount_minor" not in entry:
        return None
    minor, status = _money(entry["discount_minor"])
    _warn_if_float(entry["discount_minor"], status, notes)
    if status not in {_OK, _ABSENT}:
        _bump(fixes, "discount_minor")
    if status == _INVALID:
        _note(notes, _WARN_MONEY)
        return None
    if status == _NEGATIVE:
        _note(notes, _WARN_NEGATIVE_DISCOUNT)
    return minor


def _non_negative_money(
    entry: dict[str, object],
    key: str,
    fixes: dict[str, int],
    notes: list[str],
) -> int | None:
    if key not in entry:
        return None
    minor, status = _money(entry[key])
    _warn_if_float(entry[key], status, notes)
    if status not in {_OK, _ABSENT}:
        _bump(fixes, key)
    if status == _INVALID or status == _NEGATIVE:
        _note(notes, _WARN_MONEY)
        return None
    return minor


def _optional_warnings(
    raw: dict[str, object], fixes: dict[str, int], notes: list[str]
) -> list[str]:
    present = "warnings" in raw
    source = raw["warnings"] if present else []
    if isinstance(source, list):
        cleaned, changes = _clean_warnings(source)
    else:
        cleaned, changes = [], 1
    if not present:
        changes += 1
    merged, truncated = _merge_warnings(notes, cleaned)
    if notes:
        changes += 1
    if truncated:
        changes += 1
    if changes:
        _bump(fixes, "warnings", changes)
    return merged


def _clean_warnings(source: list[object]) -> tuple[list[str], int]:
    cleaned: list[str] = []
    changes = 0
    for item in source:
        if not isinstance(item, str):
            changes += 1
            continue
        text = item.strip()
        if not text:
            changes += 1
            continue
        if len(text) > 200:
            text = text[:200].rstrip()
            changes += 1
            if not text:
                continue
        elif text != item:
            changes += 1
        cleaned.append(text)
    return cleaned, changes


def _merge_warnings(notes: list[str], model: list[str]) -> tuple[list[str], bool]:
    ordered: list[str] = []
    for text in notes + model:
        if text and text not in ordered:
            ordered.append(text)
    if len(ordered) <= MAX_WARNINGS:
        return ordered, False
    kept = [text for text in ordered if text != _WARN_WARNINGS]
    return kept[: MAX_WARNINGS - 1] + [_WARN_WARNINGS], True


def _text(value: object) -> tuple[str | None, str]:
    if value is None:
        return None, _ABSENT
    if not isinstance(value, str):
        return None, _INVALID
    text = value.strip()
    if not text:
        return None, _BLANK
    if len(text) > 200:
        shortened = text[:200].rstrip()
        if not shortened:
            return None, _BLANK
        return shortened, _TRUNCATED
    if text != value:
        return text, _COERCED
    return text, _OK


def _date_text(value: object) -> tuple[str | None, str]:
    if value is None:
        return None, _ABSENT
    if type(value) is date:
        return value.isoformat(), _OK
    if not isinstance(value, str):
        return None, _INVALID
    text = value.strip()
    if not text:
        return None, _BLANK
    for pattern in _DATE_FORMATS:
        match = pattern.fullmatch(text)
        if match is None:
            continue
        try:
            parsed = date(int(match["y"]), int(match["m"]), int(match["d"]))
        except ValueError:
            return None, _INVALID
        iso = parsed.isoformat()
        return iso, _OK if value == iso else _COERCED
    return None, _INVALID


def _currency(value: object) -> tuple[str | None, str]:
    if value is None:
        return None, _ABSENT
    if not isinstance(value, str):
        return None, _INVALID
    if not value.strip():
        return None, _BLANK
    if fold_label(value) in _ACCEPTED_CURRENCY:
        return "PLN", _OK if value == "PLN" else _COERCED
    return None, _INVALID


def _quantity(value: object) -> tuple[str | None, str]:
    if value is None:
        return None, _ABSENT
    if isinstance(value, bool):
        return None, _INVALID
    if isinstance(value, int):
        rendered = str(value)
        if _QUANTITY_CANON.fullmatch(rendered):
            return rendered, _COERCED
        return None, _INVALID
    if isinstance(value, float):
        return _quantity_float(value)
    if not isinstance(value, str):
        return None, _INVALID
    text = value.strip()
    if not text:
        return None, _BLANK
    if _QUANTITY_CANON.fullmatch(text):
        return text, _OK if value == text else _COERCED
    match = _QUANTITY_TEXT.fullmatch(text)
    if match is None:
        return None, _INVALID
    number = match.group("num").replace(",", ".")
    if _QUANTITY_CANON.fullmatch(number):
        return number, _COERCED
    return None, _INVALID


def _quantity_float(value: float) -> tuple[str | None, str]:
    if not math.isfinite(value):
        return None, _INVALID
    rendered = str(value)
    if "e" in rendered or "E" in rendered:
        return None, _INVALID
    try:
        parsed = Decimal(rendered)
    except InvalidOperation:
        return None, _INVALID
    if parsed == parsed.to_integral_value():
        rendered = str(int(parsed))
    else:
        rendered = format(parsed, "f").rstrip("0").rstrip(".")
    if _QUANTITY_CANON.fullmatch(rendered):
        return rendered, _COERCED
    return None, _INVALID


def _money(value: object) -> tuple[int | None, str]:
    if value is None:
        return None, _ABSENT
    if isinstance(value, bool):
        return None, _INVALID
    if isinstance(value, int):
        return _money_int(value)
    if isinstance(value, float):
        return _money_float(value)
    if isinstance(value, str):
        return _money_str(value)
    return None, _INVALID


def _money_int(value: int) -> tuple[int | None, str]:
    if value < 0:
        magnitude = -value
        if magnitude > _MAX_MINOR:
            return None, _INVALID
        return magnitude, _NEGATIVE
    if value > _MAX_MINOR:
        return None, _INVALID
    return value, _OK


def _money_float(value: float) -> tuple[int | None, str]:
    """Accept only integral floats. Fractional floats are not converted."""
    if not math.isfinite(value):
        return None, _INVALID
    rendered = str(value)
    if "e" in rendered or "E" in rendered:
        return None, _INVALID
    try:
        parsed = Decimal(rendered)
    except InvalidOperation:
        return None, _INVALID
    if parsed != parsed.to_integral_value():
        return None, _INVALID
    minor = int(parsed)
    if minor < 0:
        return _money_int(minor)
    return _bound(minor, coerced=True)


def _money_str(value: str) -> tuple[int | None, str]:
    text = value.strip()
    if not text:
        return None, _BLANK
    match = _MONEY_TEXT.fullmatch(text)
    if match is None:
        return None, _INVALID
    whole_raw = match.group("whole")
    grouped = any(character.isspace() for character in whole_raw)
    whole = "".join(character for character in whole_raw if not character.isspace())
    frac = match.group("frac") or ""
    digits = frac[1:] if frac else ""
    separator = frac[:1]
    has_currency = bool(match.group("prefix") or match.group("suffix"))
    if grouped and not digits and not has_currency:
        return None, _INVALID
    if len(digits) > 2:
        return None, _INVALID
    try:
        parsed = Decimal(f"{whole}.{digits}" if digits else whole)
    except InvalidOperation:
        return None, _INVALID
    # A comma, a currency word, or a real fractional part is zloty. "1299.0"
    # is the text form of an integral float and stays grosze.
    as_zloty = has_currency or separator == "," or digits not in {"", "0"}
    if as_zloty:
        minor = int((parsed * 100).to_integral_value(rounding=ROUND_HALF_UP))
    else:
        minor = int(parsed)
    coerced = text != str(minor)
    negative = match.group("sign") == "-"
    if negative:
        if minor == 0:
            return 0, _COERCED if coerced else _OK
        if minor > _MAX_MINOR:
            return None, _INVALID
        return minor, _NEGATIVE
    return _bound(minor, coerced=coerced)


def _bound(minor: int, *, coerced: bool) -> tuple[int | None, str]:
    if minor < 0 or minor > _MAX_MINOR:
        return None, _INVALID
    return minor, _COERCED if coerced else _OK


def _warn_if_float(value: object, status: str, notes: list[str]) -> None:
    if isinstance(value, float) and status != _INVALID:
        _note(notes, _WARN_FLOAT_GROSZE)


def _note(notes: list[str], text: str) -> None:
    if text not in notes:
        notes.append(text)


def _bump(fixes: dict[str, int], field: str, count: int = 1) -> None:
    fixes[field] = fixes.get(field, 0) + count
