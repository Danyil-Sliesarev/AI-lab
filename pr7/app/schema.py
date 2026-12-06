from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")

class Party(Strict):
    name: str | None
    code: str | None

class Supplier(Party):
    iban: str | None

class Item(Strict):
    name: str | None
    unit: str | None
    quantity: Decimal | None
    price: Decimal | None
    amount: Decimal | None

class Invoice(Strict):
    document_type: Literal["рахунок","інший"]
    number: str | None
    date: str | None
    valid_until: str | None
    supplier: Supplier | None
    buyer: Party | None
    items: list[Item] | None=Field(max_length=100)
    total_without_vat: Decimal | None
    vat: Decimal | None
    total: Decimal | None
    uncertain: list[str]=Field(default_factory=list,max_length=100)

def output_schema():
    return Invoice.model_json_schema()

def validate(raw):
    return Invoice.model_validate_json(raw).model_dump(mode="json")
