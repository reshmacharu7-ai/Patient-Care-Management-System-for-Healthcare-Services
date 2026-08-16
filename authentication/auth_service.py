"""
authentication/auth_service.py
---------------------------------
All registration / login business logic lives here. Streamlit pages
call these functions and only ever deal with plain Python values
(dicts, strings, booleans) — never raw SQLAlchemy sessions.

Registration rules implemented (per the latest project spec):
  - Patients can self-register.
  - Administrators can self-register (there can be more than one).
  - Doctor accounts can ONLY be created by an existing Administrator
    from inside the Admin Dashboard (Phase 2) — there is no doctor
    option on the public sign-up form.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy.exc import IntegrityError

from authentication.security import hash_password, verify_password
from authentication.validators import (
    emails_match,
    passwords_match,
    validate_email_address,
    validate_password_strength,
    validate_phone,
)
from database.db import get_session
from database.models import Doctor, Role, User

# Roles selectable on the public self-registration form.
SELF_REGISTERABLE_ROLES = (Role.PATIENT, Role.ADMIN)


@dataclass
class AuthResult:
    success: bool
    message: str
    user: Optional[dict] = None


def _user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "gender": user.gender,
        "dob": user.dob,
        "phone": user.phone,
        "is_active": user.is_active,
    }


def register_user(
    full_name: str,
    email: str,
    confirm_email: str,
    password: str,
    confirm_password: str,
    role: str,
    phone: str = "",
    dob: Optional[date] = None,
    gender: str = "",
) -> AuthResult:
    """Validates and creates a new Patient or Administrator account."""

    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    confirm_email = (confirm_email or "").strip().lower()

    if not full_name:
        return AuthResult(False, "Full name is required.")

    if role not in {r.value for r in SELF_REGISTERABLE_ROLES}:
        return AuthResult(
            False,
            "Doctor accounts can only be created by an administrator. "
            "Please choose Patient or Administrator.",
        )

    for check in (
        validate_email_address(email),
        emails_match(email, confirm_email),
        validate_password_strength(password),
        passwords_match(password, confirm_password),
        validate_phone(phone),
    ):
        if not check.is_valid:
            return AuthResult(False, check.message)

    with get_session() as session:
        existing = session.query(User).filter(User.email == email).first()
        if existing:
            return AuthResult(False, "An account with this email already exists.")

        user = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=role,
            gender=gender or None,
            dob=dob,
            phone=phone or None,
            is_active=True,
        )
        session.add(user)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return AuthResult(False, "An account with this email already exists.")

        session.refresh(user)
        return AuthResult(True, "Registration successful! You can now log in.", _user_to_dict(user))


def authenticate_user(email: str, password: str, expected_role: str) -> AuthResult:
    """Verifies credentials AND that the account matches the role tab
    the person logged in from (Patient tab, Doctor tab, Admin tab)."""

    email = (email or "").strip().lower()
    if not email or not password:
        return AuthResult(False, "Enter both email and password.")

    with get_session() as session:
        user = session.query(User).filter(User.email == email).first()

        if not user or not verify_password(password, user.password_hash):
            return AuthResult(False, "Incorrect email or password.")

        if not user.is_active:
            return AuthResult(False, "This account has been deactivated. Contact the administrator.")

        if user.role != expected_role:
            return AuthResult(
                False,
                f"This account is registered as '{user.role}'. "
                f"Please use the {user.role.capitalize()} login tab.",
            )

        return AuthResult(True, "Login successful.", _user_to_dict(user))


def create_doctor_account(
    full_name: str,
    email: str,
    temporary_password: str,
    specialty_id: Optional[int],
    experience_years: Optional[int],
    consultation_fee: Optional[float],
    bio: str = "",
    contact_email: Optional[str] = None,
) -> AuthResult:
    """Used by the Admin Dashboard (Phase 2) to create a Doctor login.
    Included here now so the auth layer is complete for Phase 1 wiring.

    Milestone 4 follow-up: `email` is the doctor's ACCOUNT/LOGIN email
    (stored on `users.email`, unique, used to authenticate) -- it is
    unchanged in meaning from before. `contact_email` is the NEW, separate
    PERSONAL/CONTACT email (stored on `doctors.contact_email`) that the
    SMTP welcome email is actually delivered to. If `contact_email` is
    left blank, it falls back to the account email so single-email admins
    keep working exactly as before.
    """
    email = (email or "").strip().lower()
    contact_email = (contact_email or "").strip().lower() or email

    check = validate_email_address(email)
    if not check.is_valid:
        return AuthResult(False, f"Account/login email: {check.message}")

    check = validate_email_address(contact_email)
    if not check.is_valid:
        return AuthResult(False, f"Personal/contact email: {check.message}")

    check = validate_password_strength(temporary_password)
    if not check.is_valid:
        return AuthResult(False, check.message)

    with get_session() as session:
        if session.query(User).filter(User.email == email).first():
            return AuthResult(False, "An account with this login email already exists.")

        user = User(
            full_name=full_name.strip(),
            email=email,
            password_hash=hash_password(temporary_password),
            role=Role.DOCTOR.value,
            is_active=True,
        )
        session.add(user)
        session.flush()  # obtain user.id before creating the Doctor row

        doctor = Doctor(
            user_id=user.id,
            specialty_id=specialty_id,
            bio=bio or None,
            experience_years=experience_years,
            consultation_fee=consultation_fee,
            contact_email=contact_email,
        )
        session.add(doctor)
        session.commit()
        session.refresh(user)
        return AuthResult(True, "Doctor account created.", _user_to_dict(user))
