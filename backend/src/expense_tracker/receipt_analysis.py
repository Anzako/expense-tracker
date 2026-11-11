"""Provider-independent, unconfirmed receipt drafts; never persists expenses."""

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


class ReceiptAnalysisError(Exception):
    """Safe public error: never contains provider response or receipt contents."""

    def __init__(self, message: str, *, code: str = "receipt_analysis_error") -> None:
        super().__init__(message)
        self.code = code
