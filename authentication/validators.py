"""
authentication/validators.py
------------------------------
Validation rules for registration/login forms.

Per the latest requirements:
  - Email: just needs to be a normal, valid email address.
    No uppercase / special-character requirement.
  - Password: minimum 8 characters, and must contain at least one
    uppercase letter, one lowercase letter, one digit and one
    special character.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from email_validator import EmailNotValidError, validate_email

_SPECIAL_CHARS = r"""!@#$%^&*()_+\-=\[\]{};:'",.<>/?\\|`~"""
_SPECIAL_RE = re.compile(f"[{re.escape(_SPECIAL_CHARS)}]")
_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"\d")


@dataclass
class ValidationResult:
    is_valid: bool
    message: str = ""


def validate_email_address(email: str) -> ValidationResult:
    """Confirms the string is a syntactically valid, normal email
    address. No case or special-character requirements."""
    if not email or not email.strip():
        return ValidationResult(False, "Email is required.")

    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError as exc:
        return ValidationResult(False, f"Enter a valid email address ({exc}).")

    return ValidationResult(True)


def validate_password_strength(password: str) -> ValidationResult:
    """Password must be 8+ chars with upper, lower, digit and special char."""
    if not password:
        return ValidationResult(False, "Password is required.")
    if len(password) < 8:
        return ValidationResult(False, "Password must be at least 8 characters long.")
    if not _UPPER_RE.search(password):
        return ValidationResult(False, "Password must contain at least one uppercase letter.")
    if not _LOWER_RE.search(password):
        return ValidationResult(False, "Password must contain at least one lowercase letter.")
    if not _DIGIT_RE.search(password):
        return ValidationResult(False, "Password must contain at least one number.")
    if not _SPECIAL_RE.search(password):
        return ValidationResult(False, "Password must contain at least one special character.")
    return ValidationResult(True)


def validate_phone(phone: str) -> ValidationResult:
    if not phone:
        return ValidationResult(True)  # phone is optional
    digits_only = re.sub(r"\D", "", phone)
    if len(digits_only) < 7:
        return ValidationResult(False, "Enter a valid phone number.")
    return ValidationResult(True)


def passwords_match(password: str, confirm_password: str) -> ValidationResult:
    if password != confirm_password:
        return ValidationResult(False, "Passwords do not match.")
    return ValidationResult(True)


def emails_match(email: str, confirm_email: str) -> ValidationResult:
    if email.strip().lower() != confirm_email.strip().lower():
        return ValidationResult(False, "Email addresses do not match.")
    return ValidationResult(True)
