import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.database import Base

# Import models so Alembic can discover their tables.
from app.models.ai_suggestion import AISuggestion  # noqa: F401
from app.models.defect import Defect  # noqa: F401
from app.models.defect_assignment import DefectAssignment  # noqa: F401
from app.models.defect_status_history import DefectStatusHistory  # noqa: F401
from app.models.membership_event import MembershipEvent  # noqa: F401
from app.models.photo import Photo  # noqa: F401
from app.models.project import Project  # noqa: F401
from app.models.project_member import ProjectMember  # noqa: F401
from app.models.repair_submission import RepairSubmission  # noqa: F401
from app.models.request_receipt import RequestReceipt  # noqa: F401
from app.models.session import UserSession  # noqa: F401
from app.models.site_area import SiteArea  # noqa: F401
from app.models.user import User  # noqa: F401

load_dotenv()

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()

# Select the migration environment.
migration_args = context.get_x_argument(as_dictionary=True)

environment = migration_args.get("env", "development")

if environment == "test":
    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        raise RuntimeError("TEST_DATABASE_URL is not configured.")

    url = make_url(database_url)

    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Tests require PostgreSQL.")

    if url.database != "sitediary_test":
        raise RuntimeError("Unsafe testing database configuration.")

elif environment == "development":
    database_url = settings.database_url

else:
    raise RuntimeError(f"Unknown migration environment: {environment}")

config.set_main_option(
    "sqlalchemy.url",
    database_url.replace("%", "%%"),
)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    try:
        with connectable.connect() as connection:
            # Verify the actual database before test migrations.
            if environment == "test":
                database_name = connection.execute(
                    text("SELECT current_database()")
                ).scalar_one()

                if database_name != "sitediary_test":
                    raise RuntimeError("Unsafe testing database connection.")

                connection.rollback()

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
