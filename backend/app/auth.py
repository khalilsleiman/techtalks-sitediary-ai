"""Session and permission helpers.

If the team's login code already provides a `get_current_user`
dependency, use that one instead and keep the membership helpers below.
Sessions store only SHA-256 hashes of the cookie and CSRF tokens (TDD 4.1).
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.errors import ApiError
from app.models import DefectAssignment, ProjectMember, User, UserSession
from app.workflow import ProjectRole


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    # SQLite (used in tests) returns naive datetimes; PostgreSQL returns aware ones.
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def get_current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    unauthenticated = ApiError(401, "UNAUTHENTICATED", "Sign in to continue.")
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise unauthenticated

    user_session = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if (
        user_session is None
        or user_session.revoked_at is not None
        or _as_utc(user_session.expires_at) <= now
    ):
        raise unauthenticated

    user = db.get(User, user_session.user_id)
    if user is None or not user.is_active:
        raise unauthenticated

    request.state.user_session = user_session
    return user


def require_csrf(request: Request, user: Annotated[User, Depends(get_current_user)]) -> User:
    """Use on every endpoint that changes data."""
    user_session: UserSession = request.state.user_session
    sent = request.headers.get(settings.csrf_header_name, "")
    if not sent or not hmac.compare_digest(hash_token(sent), user_session.csrf_token_hash):
        raise ApiError(403, "CSRF_FAILED", "Your session could not be verified. Refresh and try again.")
    return user


def get_active_membership(db: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember | None:
    return db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
            ProjectMember.active.is_(True),
            ProjectMember.removed_at.is_(None),
        )
    ).scalar_one_or_none()


def get_current_assignment(db: Session, defect_id: uuid.UUID) -> DefectAssignment | None:
    return db.execute(
        select(DefectAssignment).where(
            DefectAssignment.defect_id == defect_id,
            DefectAssignment.ended_at.is_(None),
        )
    ).scalar_one_or_none()


def can_view_defect(db: Session, user_id: uuid.UUID, project_id: uuid.UUID, defect_id: uuid.UUID) -> bool:
    """Engineers see every defect in their project; contractors only their current assignments."""
    membership = get_active_membership(db, project_id, user_id)
    if membership is None:
        return False
    if membership.role == ProjectRole.ENGINEER.value:
        return True
    if membership.role == ProjectRole.CONTRACTOR.value:
        current = get_current_assignment(db, defect_id)
        return current is not None and current.contractor_id == user_id
    return False
