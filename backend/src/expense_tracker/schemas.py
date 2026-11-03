from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

MAX_MINOR = 99_999_999_999


class GroupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    kind: Literal["home", "trip", "other"] = "home"


class GroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    kind: str
    currency: str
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


class ExpenseWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1)
    total_minor: StrictInt = Field(gt=0, le=MAX_MINOR)
    purchase_date: date
    category: str = Field(min_length=1, max_length=100)
    payer_participant_id: UUID

    @field_validator("title")
    @classmethod
    def title_length(cls, value: str) -> str:
        if len(value) > 200:
            raise ValueError("Tytuł może mieć najwyżej 200 znaków.")
        return value


class ExpenseRead(BaseModel):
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
