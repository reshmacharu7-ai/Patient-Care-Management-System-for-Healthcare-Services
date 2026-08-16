"""
config/settings.py
-------------------
Centralised application configuration.

Every other module reads configuration values from here instead of
calling os.getenv() directly. This keeps environment-variable access
in one place and makes the app easier to test and reason about.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from sqlalchemy.engine import URL

# Load variables from a local ".env" file (created by the developer
# from ".env.example"). If the file doesn't exist, real environment
# variables (e.g. set by the OS or a deployment platform) are used.
load_dotenv()


def _get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class DatabaseConfig:
    host: str = os.getenv("DB_HOST", "localhost")
    port: int = int(os.getenv("DB_PORT", "3306"))
    name: str = os.getenv("DB_NAME", "patient_care_db")
    user: str = os.getenv("DB_USER", "root")
    password: str = os.getenv("DB_PASSWORD", "")

    @property
    def sqlalchemy_url(self) -> URL:
        """Builds a PyMySQL-flavoured SQLAlchemy connection URL.

        IMPORTANT: this uses sqlalchemy.engine.URL.create() instead of an
        f-string. If you build the URL by hand (f"...{user}:{password}@...")
        and your password contains an "@", "/", ":" or "?" character (very
        common in a strong password like "Pass@123"), the URL parser will
        misread part of the password as the hostname -- which is exactly
        the '123@127.0.0.1' host error you saw. URL.create() percent-encodes
        every part automatically so any password is safe to use as-is.
        """
        return URL.create(
            drivername="mysql+pymysql",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query={"charset": "utf8mb4"},
        )


@dataclass(frozen=True)
class AppConfig:
    app_name: str = "PCMS+"
    app_tagline: str = "Patient Care Management System for Healthcare Services"
    secret_key: str = os.getenv("APP_SECRET_KEY", "dev-only-secret-change-me")

    default_admin_name: str = os.getenv("DEFAULT_ADMIN_NAME", "System Administrator")
    default_admin_email: str = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@smartcare.ai")
    default_admin_password: str = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@12345")


@dataclass(frozen=True)
class AIConfig: 
    """Phase 3 AI Assistant, powered by Groq's OpenAI-compatible chat API.
    Get a free key at https://console.groq.com/keys and put it in .env as
    GROQ_API_KEY -- see README.md "Phase 3 Setup" for the full steps.
    """
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    max_history_messages: int = int(os.getenv("AI_MAX_HISTORY", "12"))
    is_configured: bool = bool(os.getenv("GROQ_API_KEY", "").strip())


@dataclass(frozen=True)
class SMTPConfig:
    """Milestone 4, Part 1 -- SMTP-based doctor account provisioning.
    Populate these in .env (see .env.example / README "Milestone 4 Setup
    -- SMTP"). The app runs fine without them configured -- doctor
    accounts are still created in MySQL either way, but the "email the
    credentials" step is skipped with a clear message to the admin
    instead of silently failing or crashing.
    """
    host: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port: int = int(os.getenv("SMTP_PORT", "587"))
    username: str = os.getenv("SMTP_USERNAME", os.getenv("SMTP_USER", ""))
    password: str = os.getenv("SMTP_PASSWORD", "")
    from_name: str = os.getenv("SMTP_FROM_NAME", "IPCMS+ No Reply")
    app_login_url: str = os.getenv("APP_LOGIN_URL", "http://localhost:8501")

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.port and self.username and self.password)


DB_CONFIG = DatabaseConfig()
APP_CONFIG = AppConfig()
AI_CONFIG = AIConfig()
SMTP_CONFIG = SMTPConfig()
