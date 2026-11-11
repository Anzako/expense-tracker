from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "expense_tracker"
    postgres_user: str = "expense_tracker"
    postgres_password: SecretStr | None = Field(default=None, min_length=1)
    database_url: SecretStr | None = Field(default=None, min_length=1, repr=False)
    database_url_unpooled: SecretStr | None = Field(
        default=None, min_length=1, repr=False
    )

    session_cookie_secure: bool = True
    session_lifetime_hours: int = Field(default=24, ge=1, le=168)
    auth_allowed_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ]

    receipt_ai_provider: Literal["disabled", "anthropic"] = "disabled"
    anthropic_api_key: SecretStr | None = Field(default=None, repr=False)
    anthropic_model: str = Field(default="claude-haiku-5-5", min_length=1)
    receipt_ai_timeout_seconds: int = Field(default=30, ge=1, le=120)
    receipt_ai_max_tokens: int = Field(default=4096, ge=256, le=8192)

    @model_validator(mode="after")
    def validate_database_credentials(self) -> "Settings":
        if self.database_url is None and self.postgres_password is None:
            raise ValueError("Ustaw DATABASE_URL lub POSTGRES_PASSWORD.")
        if self.database_url_unpooled is not None and self.database_url is None:
            raise ValueError("DATABASE_URL_UNPOOLED wymaga ustawienia DATABASE_URL.")
        return self

    @model_validator(mode="after")
    def validate_receipt_ai(self) -> "Settings":
        if self.receipt_ai_provider == "anthropic" and (
            self.anthropic_api_key is None
            or not self.anthropic_api_key.get_secret_value().strip()
        ):
            raise ValueError("Anthropic wymaga ustawienia ANTHROPIC_API_KEY.")
        return self
