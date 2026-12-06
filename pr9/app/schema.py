from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class RequestFields(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    route: Literal["return","cancel","status","other","декілька"]
    order_id: str | None=Field(pattern=r"^\d{5}$")
    product: str | None=Field(max_length=100)
    reason: Literal["not_suitable","defect"]
    quantity: int=Field(ge=1,le=25)

def request_schema():
    return RequestFields.model_json_schema()

def validate(raw):
    return RequestFields.model_validate_json(raw).model_dump()
