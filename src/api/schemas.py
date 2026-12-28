from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SessionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    origin_iata: str | None = None
    destination_iata: str | None = None
    travel_date: date | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must contain at least one non-space character")
        return value


class TicketFields(BaseModel):
    airline_name: str | None = None
    airline_code: str | None = None
    flight_number: str | None = None
    origin_iata: str | None = None
    destination_iata: str | None = None
    departure_local: str | None = None
    arrival_local: str | None = None
    cabin_class: Literal["economy", "premium_economy", "business", "first"] | None = None
    fare_type: str | None = None
    baggage_allowance: str | None = None
    seat: str | None = None
    booking_reference: str | None = None


class TicketSave(BaseModel):
    fields: TicketFields
    segments: list[TicketFields] = Field(default_factory=list)
    route_confirmation: Literal["search", "ticket"] | None = None


class FlightSearchRequest(BaseModel):
    origin_iata: str
    destination_iata: str
    travel_date: date
    cabin_class: Literal["economy", "premium_economy", "business", "first"] = "economy"
    no_cache: bool = False


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=500)
    airlines: list[str] | None = Field(default=None, max_length=4)


class FeedbackCreate(BaseModel):
    helpful: bool
    chunk_ids: list[str] = Field(default_factory=list)
