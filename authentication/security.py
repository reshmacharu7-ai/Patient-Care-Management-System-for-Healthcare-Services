"""
authentication/security.py
---------------------------
Password hashing helpers built on bcrypt. Nothing in the rest of the
app ever touches a plaintext password except right here.
"""

from __future__ import annotations

import bcrypt


def hash_password(plain_password: str) -> str:
    """Hashes a plaintext password with a fresh bcrypt salt."""
    pw_bytes = plain_password.encode("utf-8")
    hashed = bcrypt.hashpw(pw_bytes, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Checks a plaintext password against a stored bcrypt hash.

    Returns False (instead of raising) on malformed hashes so a
    corrupted DB row can never crash the login page.
    """
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False
