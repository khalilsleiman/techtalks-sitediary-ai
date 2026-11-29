import hashlib
import os
import secrets
from typing import Annotated
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import Connection, text

from app.core.db import get_engine
from app.core.errors import Problem
from app.schemas.projects import Account, Login, Project, Result

router = APIRouter()
hasher = PasswordHasher()
_dummy_hash = hasher.hash(secrets.token_urlsafe(32))
COOKIE = "site_project_session"
CSRF_COOKIE = "site_project_csrf"


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def trusted_origin() -> str:
    return os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").rstrip("/")


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    allowed = {trusted_origin()}
    if api_origin := os.getenv("API_ORIGIN"):
        allowed.add(api_origin.rstrip("/"))
    if origin is not None and origin not in allowed:
        raise Problem(403, "FORBIDDEN", "Request origin is not allowed.")


def account(
    request: Request,
    csrf: Annotated[
        str | None,
        Header(
            alias="X-CSRF-Token", description="Required for writes. Use the site_project_csrf cookie value."
        ),
    ] = None,
) -> Account:
    token = request.cookies.get(COOKIE, "")
    if not token:
        raise Problem(401, "UNAUTHENTICATED", "Sign in to continue.")
    with get_engine().begin() as conn:
        session = (
            conn.execute(
                text("""
            SELECT s.id AS session_id, s.csrf_token_hash, u.id, u.full_name, u.can_create_projects
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = :token AND s.revoked_at IS NULL AND u.is_active
              AND s.expires_at > now() AND s.last_seen_at > now() - interval '30 minutes'
        """),
                {"token": digest(token)},
            )
            .mappings()
            .one_or_none()
        )
        if session is None:
            raise Problem(401, "UNAUTHENTICATED", "Sign in to continue.")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            check_origin(request)
            if not csrf or not secrets.compare_digest(digest(csrf), session["csrf_token_hash"]):
                raise Problem(403, "FORBIDDEN", "The request is missing a valid CSRF token.")
        conn.execute(
            text("""
            UPDATE sessions SET last_seen_at = now() WHERE id = :id
            AND last_seen_at < now() - interval '1 minute'
        """),
            {"id": session["session_id"]},
        )
        return Account.model_validate(session)


Actor = Annotated[Account, Depends(account)]


def membership(conn: Connection, project_id: UUID, user_id: UUID, *, lock: bool = False) -> Project:
    query = """
        SELECT p.id, p.name, p.status, p.created_at, p.created_by, m.role
        FROM project_members m JOIN projects p ON p.id=m.project_id JOIN users u ON u.id=m.user_id
        WHERE m.project_id=:project AND m.user_id=:actor AND m.active AND m.removed_at IS NULL AND u.is_active
    """
    if lock:
        query += " FOR SHARE OF m, p, u"
    row = conn.execute(text(query), {"project": project_id, "actor": user_id}).mappings().one_or_none()
    if row is None:
        raise Problem(404, "NOT_FOUND", "Record unavailable.")
    return Project.model_validate(row)


@router.post("/auth/login", response_model=Result[Account])
def login(body: Login, request: Request, response: Response) -> dict:
    check_origin(request)
    with get_engine().begin() as conn:
        user = (
            conn.execute(
                text("""
            SELECT id, full_name, can_create_projects, password_hash, is_active FROM users WHERE lower(email)=:email
        """),
                {"email": body.email.strip().lower()},
            )
            .mappings()
            .one_or_none()
        )
        try:
            hasher.verify(user["password_hash"] if user else _dummy_hash, body.password)
        except VerificationError:
            raise Problem(401, "UNAUTHENTICATED", "Email or password is incorrect.") from None
        if not user or not user["is_active"]:
            raise Problem(401, "UNAUTHENTICATED", "Email or password is incorrect.")
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        conn.execute(
            text("""
            INSERT INTO sessions(user_id, token_hash, csrf_token_hash, expires_at)
            VALUES (:actor, :token, :csrf, now()+interval '8 hours')
        """),
            {"actor": user["id"], "token": digest(token), "csrf": digest(csrf)},
        )
    secure = os.getenv("COOKIE_SECURE", "true").lower() == "true"
    for name, value, http_only in [(COOKIE, token, True), (CSRF_COOKIE, csrf, False)]:
        response.set_cookie(
            name, value, max_age=28800, httponly=http_only, secure=secure, samesite="lax", path="/"
        )
    return {"data": Account.model_validate(user)}


@router.get("/auth/session", response_model=Result[Account])
def current(actor: Actor) -> dict:
    return {"data": actor}


@router.post("/auth/logout", status_code=204)
def logout(actor: Actor, request: Request) -> Response:
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE sessions SET revoked_at=now() WHERE token_hash=:token"),
            {"token": digest(request.cookies[COOKIE])},
        )
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response
