from pydantic import BaseModel, ConfigDict, Field

class AnswerSchema(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    reply: str=Field(min_length=1,max_length=2500)
    found: bool
    citations: list[int]=Field(max_length=8)

def output_schema():
    return AnswerSchema.model_json_schema()

def validate(raw):
    return AnswerSchema.model_validate_json(raw).model_dump()
