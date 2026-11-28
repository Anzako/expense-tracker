from datetime import date, datetime, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StrictInt,
    field_serializer,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

MAX_MINOR = 99_999_999_999
EARLIEST_ENTRY_ON = date(2000, 1, 1)
ENTRY_DATE_SPAN_DAYS = 366
ENTRY_AMOUNT_INVALID = "Kwota musi być dodatnią całkowitą liczbą groszy."
ENTRY_SAME_PERSON = "Strony wpisu muszą być różnymi osobami."
ENTRY_DATE_FORMAT = "Podaj datę jako RRRR-MM-DD."
ENTRY_DATE_RANGE = "Data musi być między 2000-01-01 a rokiem od dzisiaj."
ENTRY_KIND_INVALID = "Rodzaj wpisu to dług albo spłata."


def entry_kind(value: object) -> str:
    """Accept only the two stored kinds. Reject every other type."""
    if value == "debt" or value == "settlement":
        return value
    raise PydanticCustomError("entry_kind", ENTRY_KIND_INVALID)


def entry_amount(value: object) -> int:
    """Accept a positive grosze int. Reject bools, floats and other types."""
    if type(value) is int and 0 < value <= MAX_MINOR:
        return value
    raise PydanticCustomError("entry_amount", ENTRY_AMOUNT_INVALID)


def entry_day_problem(value: date) -> str | None:
    latest = date.today() + timedelta(days=ENTRY_DATE_SPAN_DAYS)
    if value < EARLIEST_ENTRY_ON or value > latest:
        return ENTRY_DATE_RANGE
    return None


def entry_day(value: object) -> date:
    """Accept a calendar day inside the supported entry window."""
    parsed: date | None
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            parsed = None
    else:
        parsed = None
    if parsed is None:
        raise PydanticCustomError("entry_date", ENTRY_DATE_FORMAT)
    problem = entry_day_problem(parsed)
    if problem is not None:
        raise PydanticCustomError("entry_date_range", problem)
    return parsed


GroupKind = Literal["home", "personal", "trip", "other"]
BUDGET_OUT_OF_RANGE = (
    "Budżet miesięczny musi być większy od zera i nie większy niż dopuszczalna kwota."
)


def _optional_budget(value: int | None) -> int | None:
    if value is None:
        return None
    if value <= 0 or value > MAX_MINOR:
        raise ValueError(BUDGET_OUT_OF_RANGE)
    return value


class GroupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    kind: GroupKind = "home"
    monthly_budget_minor: StrictInt | None = None

    @field_validator("monthly_budget_minor")
    @classmethod
    def budget_limit(cls, value: int | None) -> int | None:
        return _optional_budget(value)


class GroupUpdate(BaseModel):
    """Replace the name, kind and budget. ``version`` is the client's copy."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    kind: GroupKind
    monthly_budget_minor: StrictInt | None
    version: StrictInt = Field(ge=1)
    receipt_item_categories_enabled: bool | None = None

    @field_validator("monthly_budget_minor")
    @classmethod
    def budget_limit(cls, value: int | None) -> int | None:
        return _optional_budget(value)


class GroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    kind: str
    currency: str
    monthly_budget_minor: int | None
    receipt_item_categories_enabled: bool
    version: int
    created_at: datetime
    updated_at: datetime


class ParticipantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    display_name: str = Field(min_length=1, max_length=100)


class ParticipantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    group_id: UUID
    display_name: str
    created_at: datetime
    retired_at: datetime | None = None
    version: int


class ParticipantRename(BaseModel):
    version: StrictInt = Field(ge=1)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    display_name: str = Field(min_length=1, max_length=100)


class ItemAssignmentWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_ids: list[UUID] = Field(min_length=1, max_length=200)

    @field_validator("participant_ids")
    @classmethod
    def distinct_people(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Każda osoba może wystąpić tylko raz przy pozycji.")
        return value


class ItemAssignmentRead(BaseModel):
    position: int
    participant_ids: list[UUID]


class ExpenseWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1)
    total_minor: StrictInt = Field(gt=0, le=MAX_MINOR)
    purchase_date: date
    category: str = Field(min_length=1, max_length=100)
    payer_participant_id: UUID | None = None
    payer_name: str | None = Field(default=None, min_length=1, max_length=100)
    split_mode: Literal["equal", "items"] = "equal"
    participant_ids: list[UUID] | None = Field(default=None, min_length=1)
    item_assignments: list[ItemAssignmentWrite] | None = Field(
        default=None, max_length=200
    )

    @field_validator("participant_ids")
    @classmethod
    def distinct_participants(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("Każda osoba może wystąpić tylko raz.")
        return value

    @field_validator("title")
    @classmethod
    def title_length(cls, value: str) -> str:
        if len(value) > 200:
            raise ValueError("Tytuł może mieć najwyżej 200 znaków.")
        return value

    @model_validator(mode="after")
    def one_payer(self) -> Self:
        has_id = self.payer_participant_id is not None
        has_name = self.payer_name is not None
        if has_id == has_name:
            raise ValueError("Wskaż płatnika: istniejącą osobę albo nowe imię.")
        if self.split_mode == "equal" and self.item_assignments is not None:
            raise ValueError(
                "Przypisania pozycji dotyczą tylko podziału według pozycji."
            )
        if self.split_mode == "items" and not self.item_assignments:
            raise ValueError("Wskaż osoby dla każdej pozycji.")
        return self


class ReceiptItemData(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    amount_minor: StrictInt = Field(ge=0, le=MAX_MINOR)
    category: str = Field(min_length=1, max_length=100)


class ExpenseUpdate(ExpenseWrite):
    items: list[ReceiptItemData] | None = Field(default=None, max_length=200)
    version: StrictInt = Field(ge=1)


class ExpenseWithReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expense: ExpenseWrite
    image_base64: str
    items: list[ReceiptItemData] = Field(default_factory=list, max_length=200)


class ReceiptDraftItemRead(BaseModel):
    """Unconfirmed line from receipt analysis. Not a stored receipt item."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    amount_minor: StrictInt | None = Field(default=None, ge=0, le=MAX_MINOR)
    suggested_category: str | None = None


class ReceiptDraftRead(BaseModel):
    """Editable draft returned by analysis. Saving it is a separate request."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    merchant: str | None = None
    purchase_date: date | None = None
    total_minor: StrictInt | None = Field(default=None, ge=0, le=MAX_MINOR)
    items: list[ReceiptDraftItemRead] = Field(default_factory=list, max_length=200)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class AppCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_ai_enabled: bool


class ExpenseParticipantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    participant_id: UUID
    allocation_order: int
    name_snapshot: str | None


class EqualShareRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    participant_id: UUID
    amount_minor: int


class ExpenseRead(BaseModel):
    has_receipt: bool
    items: list[ReceiptItemData] = Field(default_factory=list)
    status: Literal["confirmed", "voided"]
    voided_at: datetime | None
    voided_by_user_id: UUID | None
    can_edit: bool
    paid_by_me: bool
    split_mode: Literal["equal", "items"]
    participants: list[ExpenseParticipantRead]
    equal_shares: list[EqualShareRead]
    item_assignments: list[ItemAssignmentRead] = Field(default_factory=list)

    id: UUID
    group_id: UUID
    title: str
    total_minor: int
    purchase_date: date
    category: str
    payer_participant_id: UUID
    payer_display_name: str
    currency: str
    version: int
    created_at: datetime
    updated_at: datetime


class ExpensePeriodSummary(BaseModel):
    count: int
    total_minor: int
    paid_by_me_minor: int
    category_totals: dict[str, int]

    @field_serializer("total_minor", "paid_by_me_minor", return_type=str)
    def serialize_minor(self, value: int) -> str:
        return str(value)

    @field_serializer("category_totals", return_type=dict[str, str])
    def serialize_category_totals(self, value: dict[str, int]) -> dict[str, str]:
        return {name: str(amount) for name, amount in value.items()}


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)


class RegisterRequest(LoginRequest):
    display_name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=15, max_length=128)

    @field_validator("display_name")
    @classmethod
    def trim_display_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Podaj nazwę wyświetlaną.")
        return value.strip()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    display_name: str


class SessionResponse(BaseModel):
    user: UserResponse
    expires_at: datetime


class ParticipantBalance(BaseModel):
    participant_id: UUID
    display_name: str
    retired: bool
    balance_minor: int

    @field_serializer("balance_minor", return_type=str)
    def serialize_balance(self, value: int) -> str:
        return str(value)


class SuggestedTransfer(BaseModel):
    from_participant_id: UUID
    to_participant_id: UUID
    amount_minor: int

    @field_serializer("amount_minor", return_type=str)
    def serialize_amount(self, value: int) -> str:
        return str(value)


class GroupBalances(BaseModel):
    balances: list[ParticipantBalance]
    transfers: list[SuggestedTransfer]


class BalanceEntryCreate(BaseModel):
    """A debt or repayment inside the group from the URL. The group id is not a field."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Annotated[str, BeforeValidator(entry_kind)]
    from_participant_id: UUID
    to_participant_id: UUID
    amount_minor: Annotated[int, BeforeValidator(entry_amount)]
    settled_on: Annotated[date, BeforeValidator(entry_day)]
    note: str | None = Field(default=None, max_length=200)

    @field_validator("note")
    @classmethod
    def blank_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value:
            return None
        if len(value) > 200:
            raise ValueError("Notatka może mieć najwyżej 200 znaków.")
        return value

    @model_validator(mode="after")
    def distinct_people(self) -> Self:
        if self.from_participant_id == self.to_participant_id:
            raise PydanticCustomError("entry_same_person", ENTRY_SAME_PERSON)
        return self


class BalanceEntryParty(BaseModel):
    participant_id: UUID
    display_name: str
    user_id: UUID | None
    is_owner: bool


class BalanceEntryRead(BaseModel):
    id: UUID
    group_id: UUID
    kind: Literal["debt", "settlement"]
    from_participant_id: UUID
    to_participant_id: UUID
    from_display_name: str
    to_display_name: str
    amount_minor: int
    settled_on: date
    note: str | None
    created_by_user_id: UUID
    created_at: datetime
    canceled_at: datetime | None
    canceled_by_user_id: UUID | None
    can_cancel: bool

    @field_serializer("amount_minor", return_type=str)
    def serialize_amount(self, value: int) -> str:
        return str(value)


class BalanceEntryList(BaseModel):
    actor_user_id: UUID
    actor_is_owner: bool
    limit: int
    participants: list[BalanceEntryParty]
    entries: list[BalanceEntryRead]
