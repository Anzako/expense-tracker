"""Provider-independent, unconfirmed receipt drafts; never persists expenses."""

import re
import unicodedata
from datetime import date
from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field, StrictInt

Minor = Annotated[StrictInt, Field(ge=0, le=999_999_999)]
Text = Annotated[str, Field(min_length=1, max_length=200)]
MAX_ITEMS = 200
MAX_WARNINGS = 50
QUANTITY_PATTERN = r"^\d{1,6}(\.\d{1,6})?$"
CATEGORIES = (
    "Zakupy spożywcze",
    "Dom i rachunki",
    "Higiena i kosmetyki",
    "Transport",
    "Przyjemności",
    "Pozostałe",
)


class ReceiptAnalysisItem(BaseModel):
    """One purchased product. Discount lines are not separate items."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: Text | None = Field(
        description=(
            "Nazwa kupionego produktu, do 200 znaków. null, gdy nieczytelna. "
            "Bez nagłówka paragonu, NIP, adresu i sumy."
        )
    )
    quantity: Annotated[str, Field(pattern=QUANTITY_PATTERN)] | None = Field(
        description=(
            "Ilość cyframi z kropką, bez jednostek, np. '1' albo '0.535'. "
            "null, gdy nieczytelna."
        )
    )
    amount_minor: Minor | None = Field(
        description=(
            "Końcowa cena pozycji po rabacie, całkowite grosze >= 0. "
            "12,99 zł to 1299. null, gdy nieczytelna. Nie odejmuj rabatu drugi raz."
        )
    )
    discount_minor: Minor | None = Field(
        description=(
            "Rabat pozycji w całkowitych groszach >= 0 albo null. "
            "Zawsze liczba dodatnia, nawet gdy paragon pokazuje minus."
        )
    )
    suggested_category: Text | None = Field(
        description=("Jedna z: " + ", ".join(CATEGORIES) + ". null, gdy niepewna.")
    )


class ReceiptAnalysis(BaseModel):
    """Unconfirmed receipt draft. Money is integer grosze."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    store: Text | None = Field(
        description=("Nazwa sprzedawcy, do 200 znaków, albo null. Nie słowo PARAGON.")
    )
    purchase_date: date | None = Field(
        description="Data zakupu jako YYYY-MM-DD albo null."
    )
    currency: Annotated[str, Field(pattern="^PLN$")] | None = Field(
        description="Dokładnie PLN albo null, gdy waluta nie jest PLN."
    )
    total_minor: Minor | None = Field(
        description=(
            "Suma paragonu w całkowitych groszach >= 0. 12,99 zł to 1299. "
            "null, gdy nieczytelna."
        )
    )
    items: Annotated[list[ReceiptAnalysisItem], Field(max_length=MAX_ITEMS)] | None = (
        Field(
            description=(
                "Kupione produkty, najwyżej 200. Każdy obiekt ma wszystkie klucze. "
                "Bez nagłówków, sum i osobnych linii rabatu. null, gdy listy nie odczytano."
            )
        )
    )
    warnings: Annotated[list[Text], Field(max_length=MAX_WARNINGS)] = Field(
        description=(
            "Krótkie polskie ostrzeżenia, od 0 do 50. Każde ma od 1 do 200 znaków. "
            "Pusta lista, gdy nie ma uwag."
        )
    )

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
