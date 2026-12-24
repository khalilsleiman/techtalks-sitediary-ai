"""Create a local development account for SiteDiary AI."""

from argparse import ArgumentParser
from getpass import getpass

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--contractor",
        action="store_true",
        help="Create the contractor account instead of the project creator.",
    )
    args = parser.parse_args()
    role = "contractor" if args.contractor else "engineer"
    email = f"{role}@example.com"

    try:
        with SessionLocal() as db:
            # Prevent accidental execution against other databases.
            database_name = db.execute(text("SELECT current_database()")).scalar_one()

            if database_name != "sitediary":
                raise SystemExit(
                    "This script requires the sitediary development database."
                )

            # Check whether the account already exists.
            existing = db.scalar(select(User).where(User.email == email))

            if existing is not None:
                print(f"Test {role} already exists.")
                print(f"Email: {email}")
                return

            # Collect the password securely.
            password = getpass(f"Enter test {role} password: ")

            if len(password) < 12:
                raise SystemExit("Password must contain at least 12 characters.")

            confirmation = getpass(f"Confirm test {role} password: ")

            if password != confirmation:
                raise SystemExit("Passwords do not match.")

            # Only project membership grants the contractor role.
            user = User(
                email=email,
                full_name=f"Test {role.title()}",
                password_hash=hash_password(password),
                is_active=True,
                can_create_projects=not args.contractor,
            )

            db.add(user)
            db.commit()

            print(f"Test {role} created successfully.")
            print(f"Email: {email}")

    except SQLAlchemyError:
        raise SystemExit(
            "Database operation failed. "
            "Check the database configuration and migrations."
        ) from None


if __name__ == "__main__":
    main()
