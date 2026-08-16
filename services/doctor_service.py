"""
services/doctor_service.py
----------------------------
Doctor CRUD (built on top of authentication.auth_service.create_doctor_account
for the initial User+Doctor creation), listing/search, activate/deactivate,
profile edits, and weekly availability slot management.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Optional

from database.db import get_session
from database.models import Doctor, DoctorSlot, Specialty, User

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


def _doctor_to_dict(doctor: Doctor, user: User, specialty: Optional[Specialty]) -> dict:
    return {
        "id": doctor.id,
        "user_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "contact_email": doctor.contact_email,
        "phone": user.phone,
        "is_active": user.is_active,
        "specialty_id": doctor.specialty_id,
        "specialty_name": specialty.name if specialty else "Unassigned",
        "bio": doctor.bio,
        "experience_years": doctor.experience_years,
        "consultation_fee": float(doctor.consultation_fee) if doctor.consultation_fee is not None else None,
        "avatar_url": doctor.avatar_url,
    }


def list_doctors(search: str = "", specialty_id: Optional[int] = None, only_active: bool = False) -> list[dict]:
    with get_session() as session:
        query = session.query(Doctor).join(User, Doctor.user_id == User.id)

        if search:
            like = f"%{search.strip()}%"
            query = query.filter(User.full_name.ilike(like) | User.email.ilike(like))
        if specialty_id:
            query = query.filter(Doctor.specialty_id == specialty_id)
        if only_active:
            query = query.filter(User.is_active.is_(True))

        doctors = query.order_by(User.full_name.asc()).all()
        return [_doctor_to_dict(d, d.user, d.specialty) for d in doctors]


def get_doctor(doctor_id: int) -> Optional[dict]:
    with get_session() as session:
        d = session.query(Doctor).filter(Doctor.id == doctor_id).first()
        return _doctor_to_dict(d, d.user, d.specialty) if d else None


def get_doctor_by_user_id(user_id: int) -> Optional[dict]:
    with get_session() as session:
        d = session.query(Doctor).filter(Doctor.user_id == user_id).first()
        return _doctor_to_dict(d, d.user, d.specialty) if d else None


def update_doctor_profile(
    doctor_id: int,
    full_name: str = None,
    phone: str = None,
    specialty_id: int = None,
    bio: str = None,
    experience_years: int = None,
    consultation_fee: float = None,
    contact_email: str = None,
) -> ServiceResult:
    with get_session() as session:
        doctor = session.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doctor:
            return ServiceResult(False, "Doctor not found.")

        user = session.query(User).filter(User.id == doctor.user_id).first()

        if full_name is not None and full_name.strip():
            user.full_name = full_name.strip()
        if phone is not None:
            user.phone = phone or None
        if specialty_id is not None:
            doctor.specialty_id = specialty_id or None
        if bio is not None:
            doctor.bio = bio or None
        if experience_years is not None:
            doctor.experience_years = experience_years
        if consultation_fee is not None:
            doctor.consultation_fee = consultation_fee
        if contact_email is not None:
            # Milestone 4 follow-up: personal/contact email is editable
            # separately from the login email (user.email) -- blank input
            # clears it back to "unset" rather than being forced non-empty,
            # since send_doctor_credentials_email() already falls back to
            # the login email when this is blank.
            doctor.contact_email = contact_email.strip().lower() or None

        session.commit()
        session.refresh(doctor)
        session.refresh(user)
        return ServiceResult(True, "Doctor profile updated.", _doctor_to_dict(doctor, user, doctor.specialty))


def set_doctor_active(doctor_id: int, is_active: bool) -> ServiceResult:
    with get_session() as session:
        doctor = session.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doctor:
            return ServiceResult(False, "Doctor not found.")
        user = session.query(User).filter(User.id == doctor.user_id).first()
        user.is_active = is_active
        session.commit()
        verb = "activated" if is_active else "deactivated"
        return ServiceResult(True, f"Doctor account {verb}.")


def delete_doctor(doctor_id: int) -> ServiceResult:
    """Hard-deletes a doctor and their login. Prefer set_doctor_active(False)
    unless the record truly needs to be removed (e.g. created by mistake)."""
    with get_session() as session:
        doctor = session.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doctor:
            return ServiceResult(False, "Doctor not found.")
        user = session.query(User).filter(User.id == doctor.user_id).first()
        session.delete(doctor)
        if user:
            session.delete(user)
        session.commit()
        return ServiceResult(True, "Doctor removed.")


# --------------------------------------------------------------------------
# Availability slots
# --------------------------------------------------------------------------
def list_slots(doctor_id: int) -> list[dict]:
    with get_session() as session:
        slots = (
            session.query(DoctorSlot)
            .filter(DoctorSlot.doctor_id == doctor_id)
            .order_by(DoctorSlot.day_of_week.asc(), DoctorSlot.start_time.asc())
            .all()
        )
        return [
            {
                "id": s.id,
                "doctor_id": s.doctor_id,
                "day_of_week": s.day_of_week,
                "day_name": WEEKDAY_NAMES[s.day_of_week],
                "start_time": s.start_time,
                "end_time": s.end_time,
                "is_active": s.is_active,
            }
            for s in slots
        ]


def add_slot(doctor_id: int, day_of_week: int, start_time: time, end_time: time) -> ServiceResult:
    if start_time >= end_time:
        return ServiceResult(False, "Start time must be before end time.")

    with get_session() as session:
        overlap = (
            session.query(DoctorSlot)
            .filter(
                DoctorSlot.doctor_id == doctor_id,
                DoctorSlot.day_of_week == day_of_week,
                DoctorSlot.start_time < end_time,
                DoctorSlot.end_time > start_time,
            )
            .first()
        )
        if overlap:
            return ServiceResult(False, "This overlaps an existing slot on that day.")

        slot = DoctorSlot(
            doctor_id=doctor_id,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
            is_active=True,
        )
        session.add(slot)
        session.commit()
        return ServiceResult(True, "Availability slot added.")


def remove_slot(slot_id: int) -> ServiceResult:
    with get_session() as session:
        slot = session.query(DoctorSlot).filter(DoctorSlot.id == slot_id).first()
        if not slot:
            return ServiceResult(False, "Slot not found.")
        session.delete(slot)
        session.commit()
        return ServiceResult(True, "Availability slot removed.")


def toggle_slot(slot_id: int, is_active: bool) -> ServiceResult:
    with get_session() as session:
        slot = session.query(DoctorSlot).filter(DoctorSlot.id == slot_id).first()
        if not slot:
            return ServiceResult(False, "Slot not found.")
        slot.is_active = is_active
        session.commit()
        return ServiceResult(True, "Slot updated.")
