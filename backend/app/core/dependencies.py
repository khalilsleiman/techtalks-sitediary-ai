import secrets
from typing import Annotated

from fastapi import (
    Cookie,
    Depends,
    Header,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.session import UserSession
from app.models.user import User
from app.services.auth_service import (
    get_active_session,
    hash_token,
    refresh_session_activity,
)


def _require_session(
    sitediary_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),  # noqa: B008
) -> UserSession:
    """Validate the session once per request, without refreshing activity."""

    if not sitediary_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    session = get_active_session(db, sitediary_session)

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    return session


ActiveSession = Annotated[UserSession, Depends(_require_session)]


def get_current_user(
    session: ActiveSession,
    db: Session = Depends(get_db),  # noqa: B008
) -> User:
    """Authenticate the current user and record activity before business writes."""
    user = db.get(User, session.user_id)

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user account",
        )

    refresh_session_activity(db, session)
    db.commit()

    return user


def require_csrf(
    session: ActiveSession,
    csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    """Reject invalid writes before get_current_user refreshes the session."""
    if not csrf_token or not secrets.compare_digest(
        hash_token(csrf_token),
        session.csrf_token_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid CSRF token",
        )


def get_current_user_for_write(
    # Dependency order matters. Invalid CSRF must not extend the idle timeout.
    _csrf: None = Depends(require_csrf),
    user: User = Depends(get_current_user),  # noqa: B008
) -> User:
    """Authenticate the current user and validate CSRF protection.

    Use this dependency for authenticated state-changing endpoints
    to ensure that both session authentication and CSRF validation
    are enforced consistently.
    """

    return user
