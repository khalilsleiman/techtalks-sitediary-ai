import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.session import UserSession
from app.models.user import User

SESSION_DURATION = timedelta(hours=8)
SESSION_IDLE_TIMEOUT = timedelta(minutes=30)


def hash_token(token: str) -> str:
    """Hash a session or CSRF token using SHA-256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def derive_csrf_token(session_token: str) -> str:
    """Derive a stable CSRF token for an existing session."""

    secret = get_settings().session_secret.encode("utf-8")
    message = f"sitediary:csrf:v1:{session_token}".encode()

    return hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()


def create_login_session(
    db: Session,
    user_id: uuid.UUID,
) -> tuple[str, str]:
    """Create a secure PostgreSQL-backed login session."""

    session_token = secrets.token_urlsafe(48)
    csrf_token = derive_csrf_token(session_token)

    now = datetime.now(UTC)

    session = UserSession(
        user_id=user_id,
        token_hash=hash_token(session_token),
        csrf_token_hash=hash_token(csrf_token),
        created_at=now,
        last_seen_at=now,
        expires_at=now + SESSION_DURATION,
    )

    db.add(session)
    db.commit()

    return session_token, csrf_token


def get_active_session(
    db: Session,
    session_token: str,
) -> UserSession | None:
    """Retrieve a valid, non-expired login session."""

    now = datetime.now(UTC)
    idle_cutoff = now - SESSION_IDLE_TIMEOUT

    session = db.scalar(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.token_hash == hash_token(session_token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            UserSession.last_seen_at > idle_cutoff,
            User.is_active.is_(True),
        )
    )

    return session


def refresh_session_activity(
    db: Session,
    session: UserSession,
) -> None:
    """Update activity after an authorized request."""

    session.last_seen_at = datetime.now(UTC)
    db.flush()
