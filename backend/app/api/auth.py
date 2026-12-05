import logging
import secrets
from datetime import UTC, datetime

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_csrf
from app.core.rate_limiter import login_rate_limiter
from app.core.security import verify_login_password
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    UserResponse,
)
from app.services.auth_service import (
    create_login_session,
    derive_csrf_token,
    get_active_session,
    hash_token,
)

settings = get_settings()
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post("/login", response_model=LoginResponse)
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),  # noqa: B008
):
    # Identify the source IP address.
    ip_address = request.client.host if request.client else "unknown"

    # Apply account-based and IP-based rate limits.
    login_rate_limiter.check(
        email=str(credentials.email),
        ip_address=ip_address,
    )

    # Retrieve the user account.
    user = db.scalar(select(User).where(User.email == credentials.email))

    # Verify the password even if the account does not exist.
    password_valid = verify_login_password(
        password=credentials.password,
        password_hash=(user.password_hash if user is not None else None),
    )

    # Validate account status and credentials.
    if user is None or not user.is_active or not password_valid:
        logger.warning(
            "Authentication failed | endpoint=/auth/login "
            "| user_id=%s | status_code=401",
            str(user.id) if user is not None else "unknown",
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Create an authenticated session.
    session_token, csrf_token = create_login_session(
        db=db,
        user_id=user.id,
    )

    # Set the session cookie.
    response.set_cookie(
        key="sitediary_session",
        value=session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=8 * 60 * 60,
        path="/",
    )

    response.headers["X-CSRF-Token"] = csrf_token
    response.headers["Cache-Control"] = "no-store"

    return LoginResponse(
        user=UserResponse(
            id=str(user.id),
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            can_create_projects=user.can_create_projects,
        )
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def logout(
    response: Response,
    sitediary_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),  # noqa: B008
):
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

    # Revoke the server-side session.
    session.revoked_at = datetime.now(UTC)
    db.commit()

    # Remove the session cookie.
    response.delete_cookie(
        key="sitediary_session",
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )

    response.headers["Cache-Control"] = "no-store"


@router.get("/me", response_model=UserResponse)
def get_me(
    response: Response,
    sitediary_session: str | None = Cookie(default=None),
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    # Verify that the session cookie is available.
    if not sitediary_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    # Retrieve the authenticated session.
    session = get_active_session(db, sitediary_session)

    if session is None or session.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    # Recover the CSRF token without exposing the session token.
    csrf_token = derive_csrf_token(sitediary_session)

    # Verify the recovered token against its stored hash.
    if not secrets.compare_digest(
        hash_token(csrf_token),
        session.csrf_token_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session requires reauthentication",
            headers={"Cache-Control": "no-store"},
        )

    response.headers["X-CSRF-Token"] = csrf_token
    response.headers["Cache-Control"] = "no-store"

    return UserResponse(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        can_create_projects=user.can_create_projects,
    )
