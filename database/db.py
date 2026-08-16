"""
database/db.py
--------------
SQLAlchemy engine + session factory for the MySQL "patient_care_db"
database, and a small bootstrap routine that:

  1. Creates any tables that don't already exist (safe no-op if your
     DBA already ran the SQL script you provided), and
  2. Ensures exactly one Administrator account exists, so there is
     always a way to log in on a fresh database.

Streamlit reruns the whole script on every interaction, so the engine
is cached with st.cache_resource -- this means we open the MySQL
connection pool once per server process, not once per click.
"""

from __future__ import annotations

import logging

import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from config.settings import APP_CONFIG, DB_CONFIG
from database.models import Base, Role, User
from authentication.security import hash_password

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


@st.cache_resource(show_spinner=False)
def get_engine():
    """Creates (once per process) the SQLAlchemy engine for MySQL."""
    engine = create_engine(
        DB_CONFIG.sqlalchemy_url,
        pool_pre_ping=True,   # avoids "MySQL server has gone away" errors
        pool_recycle=280,
        echo=False,
    )
    return engine


@st.cache_resource(show_spinner=False)
def get_session_factory():
    engine = get_engine()
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_session() -> Session:
    """Returns a brand-new SQLAlchemy session. Caller is responsible
    for closing it (use it as a context manager)."""
    factory = get_session_factory()
    return factory()


def init_database() -> None:
    """Creates tables if missing and seeds the default Administrator.

    Safe to call on every app startup -- all operations are idempotent.
    """
    engine = get_engine()

    try:
        Base.metadata.create_all(engine)
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        logger.error("Could not create/verify tables: %s", exc)
        raise

    # `create_all()` above only creates tables that don't exist yet -- it
    # never ALTERs an existing table. If you're upgrading an existing
    # `medicines` table from before Milestone 3, brand_name/expiry_date
    # won't be there yet, which crashes every prescription/pharmacy query
    # with "Unknown column". This makes that upgrade automatic and safe:
    # it only ever ADDS the two missing columns, never touches existing
    # rows, and is a no-op (skipped entirely) once they already exist.
    try:
        _ensure_milestone3_columns(engine)
    except Exception as exc:  # pragma: no cover - surfaced to logs, not fatal
        logger.error(
            "Could not auto-migrate medicines table (brand_name/expiry_date). "
            "Run database/migration_milestone3.sql manually. Error: %s", exc,
        )

    try:
        _ensure_milestone4_columns(engine)
    except Exception as exc:  # pragma: no cover - surfaced to logs, not fatal
        logger.error(
            "Could not auto-migrate chat_messages table (attachment_*). "
            "Run database/migration_milestone4.sql manually. Error: %s", exc,
        )

    try:
        _ensure_milestone4b_columns(engine)
    except Exception as exc:  # pragma: no cover - surfaced to logs, not fatal
        logger.error(
            "Could not auto-migrate doctors table (contact_email). "
            "Run database/migration_milestone4b.sql manually. Error: %s", exc,
        )

    with get_session() as session:
        _ensure_default_admin(session)

    # Feature 2: populate the 500+ medicine catalogue the first time
    # (no-op on every subsequent startup once the table has rows).
    try:
        from services.medicine_service import seed_medicines_if_empty

        seed_medicines_if_empty()
    except Exception as exc:  # pragma: no cover - surfaced to logs, not fatal
        logger.warning("Medicine catalogue seed skipped: %s", exc)


def _ensure_milestone3_columns(engine) -> None:
    """Idempotent auto-migration: adds `medicines.brand_name` and
    `medicines.expiry_date` if an existing (pre-Milestone-3) `medicines`
    table doesn't have them yet. Uses SQLAlchemy's Inspector rather than
    `ADD COLUMN IF NOT EXISTS` because that syntax isn't reliably
    supported across MySQL/MariaDB versions -- checking
    information_schema (via the Inspector) first works everywhere."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "medicines" not in inspector.get_table_names():
        return  # create_all() above will have just created it fresh, with both columns

    existing_columns = {col["name"] for col in inspector.get_columns("medicines")}
    missing = []
    if "brand_name" not in existing_columns:
        missing.append("ADD COLUMN brand_name VARCHAR(160) NULL")
    if "expiry_date" not in existing_columns:
        missing.append("ADD COLUMN expiry_date DATE NULL")

    if not missing:
        return

    with engine.begin() as conn:
        for clause in missing:
            conn.execute(text(f"ALTER TABLE medicines {clause}"))
    logger.info("Auto-migrated medicines table: %s", ", ".join(missing))


def _ensure_milestone4_columns(engine) -> None:
    """Idempotent auto-migration: adds the three `chat_messages.attachment_*`
    columns (Milestone 4, Part 3 -- chat upload persistence) if an existing
    (pre-Milestone-4) `chat_messages` table doesn't have them yet. Same
    Inspector-based pattern as `_ensure_milestone3_columns` above."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "chat_messages" not in inspector.get_table_names():
        return  # create_all() above will have just created it fresh, with all columns

    existing_columns = {col["name"] for col in inspector.get_columns("chat_messages")}
    missing = []
    if "attachment_name" not in existing_columns:
        missing.append("ADD COLUMN attachment_name VARCHAR(255) NULL")
    if "attachment_path" not in existing_columns:
        missing.append("ADD COLUMN attachment_path VARCHAR(500) NULL")
    if "attachment_type" not in existing_columns:
        missing.append("ADD COLUMN attachment_type VARCHAR(20) NULL")

    if not missing:
        return

    with engine.begin() as conn:
        for clause in missing:
            conn.execute(text(f"ALTER TABLE chat_messages {clause}"))
    logger.info("Auto-migrated chat_messages table: %s", ", ".join(missing))


def _ensure_milestone4b_columns(engine) -> None:
    """Idempotent auto-migration: adds `doctors.contact_email` (Milestone 4
    follow-up -- separate personal/contact email from the account/login
    email on `users.email`) if an existing table doesn't have it yet."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "doctors" not in inspector.get_table_names():
        return  # create_all() above will have just created it fresh

    existing_columns = {col["name"] for col in inspector.get_columns("doctors")}
    if "contact_email" in existing_columns:
        return

    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE doctors ADD COLUMN contact_email VARCHAR(255) NULL"))
    logger.info("Auto-migrated doctors table: ADD COLUMN contact_email")


def _ensure_default_admin(session: Session) -> None:
    """Guarantees at least one Admin account exists so the system is
    never locked out on a fresh database."""
    existing = (
        session.query(User)
        .filter(User.role == Role.ADMIN.value)
        .first()
    )
    if existing:
        return

    admin = User(
        full_name=APP_CONFIG.default_admin_name,
        email=APP_CONFIG.default_admin_email.lower().strip(),
        password_hash=hash_password(APP_CONFIG.default_admin_password),
        role=Role.ADMIN.value,
        is_active=True,
    )
    session.add(admin)
    session.commit()
    logger.info("Seeded default administrator account: %s", admin.email)
