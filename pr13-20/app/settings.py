from pathlib import Path
from pydantic import Field, SecretStr, model_validator
import os
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict
from typing import Literal

class Settings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    def __init__(self, **overrides):
        local = dotenv_values(".env")
        values = {name: os.environ.get(name.upper(), local.get(name.upper()))
                  for name in type(self).model_fields}
        super().__init__(**({name:value for name,value in values.items() if value is not None} | overrides))
    provider: Literal["mock", "e5", "recorded"] = "mock"
    model: str = "intfloat/multilingual-e5-small"
    model_revision: str = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    mode: Literal["dev", "prod"] = "dev"
    access_token: SecretStr = SecretStr("demo-local")
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    app_version: str = "dev"
    cors_origin: str = ""
    db_path: Path = Path("state/triage.sqlite")
    log_file: Path = Path("state/events.jsonl")
    ai_enabled: bool = True
    mock_failure: Literal["none", "timeout", "unavailable", "invalid_output"] = "none"
    mock_delay: float = Field(default=0, ge=0, le=30)
    daily_limit: int = Field(default=100, ge=1)
    per_minute: int = Field(default=12, ge=1)
    attempt_timeout: float = Field(default=3, gt=0)
    total_timeout: float = Field(default=8, gt=0)
    cache_ttl: int = Field(default=3600, ge=0)
    card_failure: bool = False

    @model_validator(mode="after")
    def check_deploy(self):
        if self.attempt_timeout > self.total_timeout:
            raise ValueError("ATTEMPT_TIMEOUT must be <= TOTAL_TIMEOUT")
        if self.mode == "prod" and len(self.access_token.get_secret_value()) < 24:
            raise ValueError("ACCESS_TOKEN must contain at least 24 characters in production")
        if self.cors_origin and not self.cors_origin.startswith(("https://", "http://")):
            raise ValueError("CORS_ORIGIN must be an explicit HTTP origin")
        return self
