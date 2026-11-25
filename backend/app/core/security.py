import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

password_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    """Hash a password securely using Argon2id."""
    return password_hasher.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    """Verify a password against a stored hash."""
    try:
        return password_hasher.verify(
            password_hash,
            password,
        )
    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
    ):
        return False


# Generate a dummy hash once at application startup.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def verify_login_password(
    password: str,
    password_hash: str | None,
) -> bool:
    """Reduce account-enumeration timing differences."""

    selected_hash = password_hash if password_hash is not None else DUMMY_PASSWORD_HASH

    is_valid = verify_password(
        password,
        selected_hash,
    )

    return password_hash is not None and is_valid
