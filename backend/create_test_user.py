"""Create a development engineer account for SiteDiary AI."""

from getpass import getpass

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User

TEST_EMAIL = "engineer@example.com"
TEST_FULL_NAME = "Test Engineer"


def main() -> None:
    """Create a test engineer in the local development database."""

    try:
        with SessionLocal() as db:
            # Prevent accidental execution against other databases.
            database_name = db.execute(text("SELECT current_database()")).scalar_one()

            if database_name != "sitediary":
                raise SystemExit(
                    "This script requires the sitediary development database."
                )

            # Check whether the account already exists.
            existing = db.scalar(select(User).where(User.email == TEST_EMAIL))

            if existing is not None:
                print("Test engineer already exists.")
                print(f"Email: {TEST_EMAIL}")
                return

            # Collect the password securely.
            password = getpass("Enter test engineer password: ")

            if len(password) < 12:
                raise SystemExit("Password must contain at least 12 characters.")

            confirmation = getpass("Confirm test engineer password: ")

            if password != confirmation:
                raise SystemExit("Passwords do not match.")

            # Create the development engineer account.
            user = User(
                email=TEST_EMAIL,
                full_name=TEST_FULL_NAME,
                password_hash=hash_password(password),
                is_active=True,
                can_create_projects=True,
            )

            db.add(user)
            db.commit()

            print("Test engineer created successfully.")
            print(f"Email: {TEST_EMAIL}")

    except SQLAlchemyError:
        raise SystemExit(
            "Database operation failed. "
            "Check the database configuration and migrations."
        ) from None


if __name__ == "__main__":
    main()
