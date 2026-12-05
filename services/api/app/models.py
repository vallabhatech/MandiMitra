from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Unit = Literal["kg", "quintal"]
Locale = Literal["en", "te", "hi"]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=3)]
Money = Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)]
Cost = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]
Label = Annotated[str, Field(min_length=1, max_length=120)]
Note = Annotated[str, Field(max_length=2000)]


class Profile(Model):
    display_name: Label
    district: Label


class Language(Model):
    language: Locale


class Listing(Model):
    commodity_id: UUID
    variety_id: UUID | None = None
    market_id: UUID | None = None
    quantity: Quantity
    quantity_unit: Unit
    public_location_label: Label
    availability_from: date
    quality_notes: Note = ""


class EditListing(Listing):
    version: int = Field(ge=1)


class Bid(Model):
    offered_price: Money
    currency: Literal["INR"]
    price_unit: Unit
    quantity: Quantity
    quantity_unit: Unit
    validity_until: AwareDatetime
    terms: Label
    transport_cost: Cost | None = None
    handling_cost: Cost | None = None


class Message(Model):
    body: str = Field(min_length=1, max_length=2000)


class Report(Model):
    target_type: Literal["listing", "bid", "message", "account"]
    target_id: UUID
    category: Label
    description: Note = ""


class Resolution(Model):
    resolution: Label


class Enrollment(Model):
    role: Literal["farmer", "buyer"]
