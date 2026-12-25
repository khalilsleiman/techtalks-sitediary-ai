from functools import lru_cache

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    session_secret: str

    frontend_origin: str = "http://localhost:3000"

    # Session security
    cookie_secure: bool = True

    # Cloudflare R2
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, value: str) -> str:
        # Hosted Postgres URLs may omit the SQLAlchemy driver.
        if value.startswith(("postgres://", "postgresql://")):
            return "postgresql+psycopg://" + value.split("://", 1)[1]
        return value

    @field_validator("frontend_origin")
    @classmethod
    def browser_origin(cls, value: str) -> str:
        url = AnyHttpUrl(value)
        if (
            url.path != "/"
            or url.query is not None
            or url.fragment is not None
            or url.username
            or url.password
            or "*" in (url.host or "")
        ):
            raise ValueError(
                "Set one HTTP(S) frontend origin without credentials or a path"
            )
        return str(url).removesuffix("/")

    @field_validator("session_secret")
    @classmethod
    def require_configured_secret(cls, value: str) -> str:
        if value.strip() in {
            "",
            "replace-with-long-random-value",
            "REPLACE_WITH_RANDOM_SECRET",
        }:
            raise ValueError("Configure a unique random SESSION_SECRET")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
