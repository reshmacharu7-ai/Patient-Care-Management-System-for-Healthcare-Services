"""
services/appointment_service.py
----------------------------------
Booking (with slot-conflict detection backed by the DB's UNIQUE
constraint on doctor_id+scheduled_date+start_time), status
transitions, filtered listings for each role, and the aggregate
queries that power the Analytics tabs.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database.db import get_session
from database.models import Appointment, Doctor, DoctorSlot, Specialty, User

SLOT_MINUTES = 30

STATUS_FLOW = {
    "pending": {"confirmed", "cancelled"},
    "confirmed": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


def _appt_to_dict(appt: Appointment) -> dict:
    return {
        "id": appt.id,
        "patient_id": appt.patient_id,
        "patient_name": appt.patient.full_name if appt.patient else "Unknown",
        "doctor_id": appt.doctor_id,
        "doctor_name": appt.doctor.user.full_name if appt.doctor and appt.doctor.user else "Unknown",
        "specialty_name": appt.doctor.specialty.name if appt.doctor and appt.doctor.specialty else "General",
        "scheduled_date": appt.scheduled_date,
        "start_time": appt.start_time,
        "end_time": appt.end_time,
        "status": appt.status,
        "reason": appt.reason,
        "source": appt.source,
        "created_at": appt.created_at,
    }


# --------------------------------------------------------------------------
# Availability
# --------------------------------------------------------------------------
def available_slots(doctor_id: int, on_date: date) -> list[time]:
    """Returns open start-times for a doctor on a given calendar date,
    derived from their weekly DoctorSlot ranges minus already-booked
    (non-cancelled) appointments."""
    weekday = on_date.weekday()  # 0=Monday .. 6=Sunday, matches DoctorSlot

    with get_session() as session:
        ranges = (
            session.query(DoctorSlot)
            .filter(
                DoctorSlot.doctor_id == doctor_id,
                DoctorSlot.day_of_week == weekday,
                DoctorSlot.is_active.is_(True),
            )
            .all()
        )
        if not ranges:
            return []

        booked = {
            a.start_time
            for a in session.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.scheduled_date == on_date,
                Appointment.status != "cancelled",
            )
        }

        slots: list[time] = []
        for r in ranges:
            cursor = datetime.combine(on_date, r.start_time)
            end = datetime.combine(on_date, r.end_time)
            while cursor + timedelta(minutes=SLOT_MINUTES) <= end:
                candidate = cursor.time()
                if candidate not in booked:
                    slots.append(candidate)
                cursor += timedelta(minutes=SLOT_MINUTES)

        return sorted(slots)


# --------------------------------------------------------------------------
# Booking / status
# --------------------------------------------------------------------------
def book_appointment(
    patient_id: int,
    doctor_id: int,
    scheduled_date: date,
    start_time: time,
    reason: str = "",
    source: str = "patient",
) -> ServiceResult:
    if scheduled_date < date.today():
        return ServiceResult(False, "Cannot book an appointment in the past.")

    end_dt = datetime.combine(scheduled_date, start_time) + timedelta(minutes=SLOT_MINUTES)

    with get_session() as session:
        clash = (
            session.query(Appointment)
            .filter(
                Appointment.doctor_id == doctor_id,
                Appointment.scheduled_date == scheduled_date,
                Appointment.start_time == start_time,
                Appointment.status != "cancelled",
            )
            .first()
        )
        if clash:
            return ServiceResult(False, "That slot was just taken. Please pick another time.")

        appt = Appointment(
            patient_id=patient_id,
            doctor_id=doctor_id,
            scheduled_date=scheduled_date,
            start_time=start_time,
            end_time=end_dt.time(),
            status="pending",
            reason=reason or None,
            source=source,
        )
        session.add(appt)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return ServiceResult(False, "That slot was just taken. Please pick another time.")

        session.refresh(appt)
        return ServiceResult(True, "Appointment booked and pending confirmation.", _appt_to_dict(appt))


def update_status(appointment_id: int, new_status: str) -> ServiceResult:
    with get_session() as session:
        appt = session.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not appt:
            return ServiceResult(False, "Appointment not found.")

        current = appt.status or "pending"
        if new_status not in STATUS_FLOW.get(current, set()):
            return ServiceResult(False, f"Cannot move an appointment from '{current}' to '{new_status}'.")

        appt.status = new_status
        session.commit()
        return ServiceResult(True, f"Appointment marked as {new_status}.")


def cancel_appointment(appointment_id: int) -> ServiceResult:
    return update_status(appointment_id, "cancelled")


def confirm_appointment(appointment_id: int) -> ServiceResult:
    return update_status(appointment_id, "confirmed")


def complete_appointment(appointment_id: int) -> ServiceResult:
    return update_status(appointment_id, "completed")


# --------------------------------------------------------------------------
# Listings
# --------------------------------------------------------------------------
def list_appointments(
    patient_id: Optional[int] = None,
    doctor_id: Optional[int] = None,
    status: Optional[str] = None,
    upcoming_only: bool = False,
) -> list[dict]:
    with get_session() as session:
        query = session.query(Appointment)
        if patient_id:
            query = query.filter(Appointment.patient_id == patient_id)
        if doctor_id:
            query = query.filter(Appointment.doctor_id == doctor_id)
        if status:
            query = query.filter(Appointment.status == status)
        if upcoming_only:
            query = query.filter(Appointment.scheduled_date >= date.today())

        rows = query.order_by(Appointment.scheduled_date.desc(), Appointment.start_time.desc()).all()
        return [_appt_to_dict(a) for a in rows]


# --------------------------------------------------------------------------
# Analytics
# --------------------------------------------------------------------------
def appointments_per_day(days: int = 14, doctor_id: Optional[int] = None) -> list[dict]:
    start = date.today() - timedelta(days=days - 1)
    with get_session() as session:
        query = session.query(Appointment.scheduled_date, func.count(Appointment.id)).filter(
            Appointment.scheduled_date >= start
        )
        if doctor_id:
            query = query.filter(Appointment.doctor_id == doctor_id)
        rows = query.group_by(Appointment.scheduled_date).all()

    counts = {d: c for d, c in rows}
    return [
        {"date": start + timedelta(days=i), "count": counts.get(start + timedelta(days=i), 0)}
        for i in range(days)
    ]


def status_distribution(doctor_id: Optional[int] = None) -> list[dict]:
    with get_session() as session:
        query = session.query(Appointment.status, func.count(Appointment.id))
        if doctor_id:
            query = query.filter(Appointment.doctor_id == doctor_id)
        rows = query.group_by(Appointment.status).all()
        return [{"status": s or "pending", "count": c} for s, c in rows]


def specialty_breakdown() -> list[dict]:
    with get_session() as session:
        rows = (
            session.query(Specialty.name, func.count(Appointment.id))
            .join(Doctor, Doctor.specialty_id == Specialty.id)
            .join(Appointment, Appointment.doctor_id == Doctor.id)
            .group_by(Specialty.name)
            .all()
        )
        return [{"specialty": name, "count": c} for name, c in rows]


def doctor_performance(limit: int = 10) -> list[dict]:
    with get_session() as session:
        rows = (
            session.query(User.full_name, func.count(Appointment.id))
            .join(Doctor, Doctor.user_id == User.id)
            .join(Appointment, Appointment.doctor_id == Doctor.id)
            .filter(Appointment.status == "completed")
            .group_by(User.full_name)
            .order_by(func.count(Appointment.id).desc())
            .limit(limit)
            .all()
        )
        return [{"doctor_name": name, "completed": c} for name, c in rows]
