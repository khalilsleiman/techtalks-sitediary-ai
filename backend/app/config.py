"""Application settings read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "postgresql+psycopg://localhost/sitediary")
    session_cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "sitediary_session")
    csrf_header_name: str = os.getenv("CSRF_HEADER_NAME", "X-CSRF-Token")
    frontend_origin: str = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
    r2_endpoint_url: str = os.getenv("R2_ENDPOINT_URL", "")
    r2_access_key_id: str = os.getenv("R2_ACCESS_KEY_ID", "")
    r2_secret_access_key: str = os.getenv("R2_SECRET_ACCESS_KEY", "")
    r2_bucket: str = os.getenv("R2_BUCKET", "")
    photo_url_ttl_seconds: int = int(os.getenv("PHOTO_URL_TTL_SECONDS", "60"))


settings = Settings()
