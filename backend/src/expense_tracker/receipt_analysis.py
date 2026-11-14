"""Provider-independent, unconfirmed receipt drafts; never persists expenses."""

import re
import unicodedata
from datetime import date
from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field, StrictInt

Minor = Annotated[StrictInt, Field(ge=0, le=999_999_999)]
Text = Annotated[str, Field(min_length=1, max_length=200)]
MAX_WARNINGS = 50


class ReceiptAnalysisItem(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: Text | None
    quantity: Annotated[str, Field(pattern=r"^\d{1,6}(\.\d{1,6})?$")] | None
    amount_minor: Minor | None
    discount_minor: Minor | None
    suggested_category: Text | None


class ReceiptAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    store: Text | None
    purchase_date: date | None
    currency: Annotated[str, Field(pattern="^PLN$")] | None
    total_minor: Minor | None
    items: Annotated[list[ReceiptAnalysisItem], Field(max_length=200)] | None
    warnings: Annotated[list[Text], Field(max_length=MAX_WARNINGS)]

    def check_totals(self) -> None:
        """Keep inconsistent drafts editable, with an explicit warning."""
        items = self.items or []
        amounts = [item.amount_minor for item in items if item.amount_minor is not None]
        complete = bool(items) and len(amounts) == len(items)
        known_sum = sum(amounts)
        if self.total_minor is not None and (
            known_sum > self.total_minor or (complete and known_sum != self.total_minor)
        ):
            warning = "Suma pozycji nie odpowiada sumie paragonu. Sprawdź kwoty."
        elif self.total_minor is None or not complete:
            warning = "Nie można sprawdzić sumy paragonu z powodu brakujących danych."
        else:
            return
        if warning not in self.warnings:
            if len(self.warnings) == MAX_WARNINGS:
                self.warnings.pop()
            self.warnings.append(warning)


class ReceiptAnalyzer(Protocol):
    async def analyze(self, image_base64: str) -> ReceiptAnalysis: ...


def fold_label(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = "".join(
        character for character in text if not unicodedata.combining(character)
    )
    text = text.replace("ł", "l").replace("Ł", "L")
    text = text.lower()
    text = re.sub(r"\s+", " ", text).strip(" \t:.-")
    return text


_EXACT_HEADERS = {
    "paragon",
    "paragon fiskalny",
    "paragon niefiskalny",
    "fiskalny",
    "niefiskalny",
    "oryginal",
    "nip",
    "bdo",
    "regon",
    "kasa",
    "kasjer",
    "data sprzedazy",
    "godzina",
    "suma",
    "suma pln",
    "suma ptu",
    "razem",
    "razem pln",
    "do zaplaty",
    "gotowka",
    "karta",
    "karta platnicza",
    "reszta",
    "platnosc",
    "ptu",
    "vat",
    "podatek",
    "podatek vat",
    "sprzedaz opodatkowana",
    "zapraszamy",
    "zapraszamy ponownie",
    "dziekujemy",
    "dziekujemy za zakupy",
}
_HEADER_PREFIX = re.compile(
    r"^(?:nip|bdo|regon|nr transakcji|numer transakcji|nr kasy|numer kasy|"
    r"data sprzedazy|sprzedaz opodatkowana|do zaplaty|paragon fiskalny|"
    r"paragon niefiskalny|suma|razem|ptu|vat|podatek|gotowka|reszta|platnosc)\b"
)
_LEADING_PARAGON = re.compile(
    r"^(?:paragon\s+fiskalny|paragon\s+niefiskalny)\b[\s:.\-]*",
    re.IGNORECASE,
)
_NIP_NUMBER = re.compile(r"^(?:\d{10}|\d{3}[-\s]?\d{3}[-\s]?\d{2}[-\s]?\d{2})$")


def _header_line(folded: str, store: str | None) -> bool:
    if not folded or folded in _EXACT_HEADERS or _HEADER_PREFIX.match(folded):
        return True
    if _NIP_NUMBER.fullmatch(folded):
        return True
    return store is not None and folded == fold_label(store)


def _product_name(name: str | None, store: str | None) -> str | None:
    if name is None:
        return None
    cleaned = _LEADING_PARAGON.sub("", re.sub(r"\s+", " ", name).strip()).strip()
    if _header_line(fold_label(cleaned), store):
        return None
    return cleaned


def without_receipt_headers(draft: ReceiptAnalysis) -> ReceiptAnalysis:
    """Drop fiscal chrome from item names. Missing product data stays empty."""
    store = (
        None
        if draft.store is None or _header_line(fold_label(draft.store), None)
        else draft.store
    )
    if draft.items is None:
        items = None
    else:
        items = []
        for item in draft.items:
            name = _product_name(item.name, draft.store)
            if item.name is not None and name is None:
                continue
            items.append(item.model_copy(update={"name": name}))
    cleaned = draft.model_copy(
        update={"store": store, "items": items, "warnings": list(draft.warnings)}
    )
    cleaned.check_totals()
    return cleaned


class ReceiptAnalysisError(Exception):
    """Safe public error: never contains provider response or receipt contents."""

    def __init__(self, message: str, *, code: str = "receipt_analysis_error") -> None:
        super().__init__(message)
        self.code = code
