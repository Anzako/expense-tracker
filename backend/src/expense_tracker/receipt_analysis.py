"""Provider-independent, unconfirmed receipt drafts; never persists expenses."""

from datetime import date
from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field, StrictInt

Minor = Annotated[StrictInt, Field(ge=0, le=999_999_999)]
Text = Annotated[str, Field(min_length=1, max_length=200)]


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
    warnings: Annotated[list[Text], Field(max_length=50)]

    def check_totals(self) -> None:
        """Keep inconsistent drafts editable, with an explicit warning."""
        if self.items and self.total_minor is not None:
            amounts = [item.amount_minor for item in self.items]
            if (
                all(amount is not None for amount in amounts)
                and sum(amounts) != self.total_minor
            ):
                warning = "Suma pozycji nie odpowiada sumie paragonu. Sprawdź kwoty."
                if warning not in self.warnings:
                    self.warnings.append(warning)


class ReceiptAnalyzer(Protocol):
    async def analyze(self, image_base64: str) -> ReceiptAnalysis: ...


class ReceiptAnalysisError(Exception):
    """Safe public error: never contains provider response or receipt contents."""
