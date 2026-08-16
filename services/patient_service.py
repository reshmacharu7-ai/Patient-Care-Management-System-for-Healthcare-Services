"""
services/patient_service.py
-----------------------------
Listing/search for Admin & Doctor "Patients" screens, activate/
deactivate, and self-service profile edits used from the Patient
Settings tab.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from database.db import get_session
from database.models import Role, User


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


def _patient_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "gender": user.gender,
        "dob": user.dob,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


def list_patients(search: str = "", only_active: bool = False) -> list[dict]:
    with get_session() as session:
        query = session.query(User).filter(User.role == Role.PATIENT.value)
        if search:
            like = f"%{search.strip()}%"
            query = query.filter(User.full_name.ilike(like) | User.email.ilike(like))
        if only_active:
            query = query.filter(User.is_active.is_(True))
        rows = query.order_by(User.full_name.asc()).all()
        return [_patient_to_dict(u) for u in rows]


def get_patient(patient_id: int) -> Optional[dict]:
    with get_session() as session:
        user = session.query(User).filter(User.id == patient_id, User.role == Role.PATIENT.value).first()
        return _patient_to_dict(user) if user else None


def set_patient_active(patient_id: int, is_active: bool) -> ServiceResult:
    with get_session() as session:
        user = session.query(User).filter(User.id == patient_id, User.role == Role.PATIENT.value).first()
        if not user:
            return ServiceResult(False, "Patient not found.")
        user.is_active = is_active
        session.commit()
        verb = "activated" if is_active else "deactivated"
        return ServiceResult(True, f"Patient account {verb}.")


def update_own_profile(
    user_id: int,
    full_name: str = None,
    phone: str = None,
    gender: str = None,
    dob: Optional[date] = None,
) -> ServiceResult:
    with get_session() as session:
        user = session.query(User).filter(User.id == user_id).first()
        if not user:
            return ServiceResult(False, "Account not found.")

        if full_name is not None and full_name.strip():
            user.full_name = full_name.strip()
        if phone is not None:
            user.phone = phone or None
        if gender is not None:
            user.gender = gender or None
        if dob is not None:
            user.dob = dob

        session.commit()
        session.refresh(user)
        return ServiceResult(True, "Profile updated.", _patient_to_dict(user))
