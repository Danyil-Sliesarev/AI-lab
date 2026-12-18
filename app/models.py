from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Category = Literal["wifi", "account", "printer", "classroom", "unknown"]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class Ticket(StrictModel):
    text: str = Field(min_length=3, max_length=800)
    bypass_cache: bool = False

class ProviderInput(StrictModel):
    text: str
    template: str

class Prediction(StrictModel):
    category: Category

class Card(StrictModel):
    id: str
    title: str
    note: str

class Result(StrictModel):
    request_id: str
    category: Category
    status: Literal["suggested", "needs_review"]
    card: Card | None = None
    mode: str
    cached: bool = False

class Issue(StrictModel):
    kind: str
    message: str
    retryable: bool
    request_id: str

class ErrorBody(StrictModel):
    error: Issue

class ServiceError(Exception):
    def __init__(self, kind: str):
        self.kind = kind

ERRORS = {
    "unauthorized": (401, "Потрібен код доступу.", False),
    "invalid_input": (422, "Введіть від 3 до 800 символів.", False),
    "request_too_large": (413, "Завеликий запит.", False),
    "user_limit": (429, "Забагато запитів. Спробуйте за хвилину.", True),
    "budget": (429, "Денний бюджет викликів вичерпано.", True),
    "busy": (503, "Модель зайнята. Спробуйте пізніше.", True),
    "timeout": (504, "Час очікування минув.", True),
    "unavailable": (503, "Провайдер недоступний.", True),
    "invalid_output": (503, "Результат не пройшов перевірку.", False),
    "storage": (503, "Сховище недоступне.", True),
    "internal": (500, "Внутрішня помилка.", False),
}
