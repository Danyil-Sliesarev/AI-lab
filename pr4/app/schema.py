from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class SupportReply(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    reply: str=Field(min_length=1,max_length=2500)
    category: Literal["delivery","payment","return","order","other"]
    status: Literal["answered","clarify","escalate"]
    used_context: bool
    next_question: str | None

def output_schema():
    return SupportReply.model_json_schema()

def validate(raw):
    return SupportReply.model_validate_json(raw).model_dump()
