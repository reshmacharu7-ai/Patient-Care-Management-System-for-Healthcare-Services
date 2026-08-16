"""
services/prescription_service.py
-----------------------------------
Feature 1: Complete E-Prescription System.

Doctors issue prescriptions (one prescription -> many medicines),
patients view/download their own, admins see every prescription
system-wide. Same self-contained-session / dict-return pattern as
services/appointment_service.py.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import func

from database.db import get_session
from database.models import Doctor, Medicine, Prescription, PrescriptionItem, User
from services.medicine_service import adjust_stock

DEFAULT_VALIDITY_DAYS = 30


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


@dataclass
class MedicationLine:
    """One row the doctor has staged in the 'Add Medication' builder
    before hitting 'Issue Prescription'. Lives in st.session_state."""
    medicine_id: Optional[int]
    medicine_name: str
    dosage: str = ""
    frequency: str = ""
    duration: str = ""
    quantity: int = 0
    timing: list[str] = field(default_factory=list)
    instructions: str = ""


def _rx_to_dict(rx: Prescription) -> dict:
    return {
        "id": rx.id,
        "code": rx.code,
        "patient_id": rx.patient_id,
        "patient_name": rx.patient.full_name if rx.patient else "Unknown",
        "patient_gender": rx.patient.gender if rx.patient else None,
        "patient_phone": rx.patient.phone if rx.patient else None,
        "patient_dob": rx.patient.dob if rx.patient else None,
        "doctor_id": rx.doctor_id,
        "doctor_name": rx.doctor.user.full_name if rx.doctor and rx.doctor.user else "Unknown",
        "specialty_name": rx.doctor.specialty.name if rx.doctor and rx.doctor.specialty else "General",
        "diagnosis": rx.diagnosis,
        "advice": rx.advice,
        "doctor_notes": rx.doctor_notes,
        "status": rx.status,
        "issued_at": rx.issued_at,
        "valid_until": rx.valid_until,
        "items": [
            {
                "id": it.id,
                "medicine_id": it.medicine_id,
                "medicine_name": it.medicine_name,
                "dosage": it.dosage,
                "frequency": it.frequency,
                "duration": it.duration,
                "quantity": it.quantity,
                "timing": it.timing,
                "instructions": it.instructions,
                "image_url": it.medicine.image_url if it.medicine else None,
                "category": it.medicine.category if it.medicine else None,
            }
            for it in rx.items
        ],
    }


# --------------------------------------------------------------------------
# Create (Doctor "New Prescription")
# --------------------------------------------------------------------------
def issue_prescription(
    doctor_id: int,
    patient_id: int,
    diagnosis: str,
    advice: str,
    doctor_notes: str,
    medications: list[MedicationLine],
    valid_days: int = DEFAULT_VALIDITY_DAYS,
    appointment_id: Optional[int] = None,
) -> ServiceResult:
    if not medications:
        return ServiceResult(False, "Add at least one medication before issuing the prescription.")

    with get_session() as session:
        patient = session.get(User, patient_id)
        doctor = session.get(Doctor, doctor_id)
        if not patient:
            return ServiceResult(False, "Patient not found.")
        if not doctor:
            return ServiceResult(False, "Doctor profile not found.")

        rx = Prescription(
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_id=appointment_id,
            diagnosis=diagnosis or None,
            advice=advice or None,
            doctor_notes=doctor_notes or None,
            status="active",
            issued_at=datetime.utcnow(),
            valid_until=date.today() + timedelta(days=valid_days),
        )
        session.add(rx)
        session.flush()  # get rx.id before generating the code

        rx.code = f"RX-{rx.id:05d}"

        for med in medications:
            session.add(
                PrescriptionItem(
                    prescription_id=rx.id,
                    medicine_id=med.medicine_id,
                    medicine_name=med.medicine_name,
                    dosage=med.dosage or None,
                    frequency=med.frequency or None,
                    duration=med.duration or None,
                    quantity=med.quantity or None,
                    timing=", ".join(med.timing) if med.timing else None,
                    instructions=med.instructions or None,
                )
            )
            # Feature 4: dispensing a prescription draws down catalogue stock
            # (best-effort -- never blocks issuing the prescription).
            if med.medicine_id and med.quantity:
                try:
                    adjust_stock(med.medicine_id, -abs(int(med.quantity)))
                except Exception:
                    pass

        session.commit()
        session.refresh(rx)
        return ServiceResult(True, f"Prescription {rx.code} issued successfully.", _rx_to_dict(rx))


# --------------------------------------------------------------------------
# Listings
# --------------------------------------------------------------------------
def get_prescription(prescription_id: int) -> Optional[dict]:
    with get_session() as session:
        rx = session.get(Prescription, prescription_id)
        return _rx_to_dict(rx) if rx else None


def list_for_patient(patient_id: int) -> list[dict]:
    with get_session() as session:
        rows = (
            session.query(Prescription)
            .filter(Prescription.patient_id == patient_id)
            .order_by(Prescription.issued_at.desc())
            .all()
        )
        return [_rx_to_dict(r) for r in rows]


def list_for_doctor(doctor_id: int, search: str = "") -> list[dict]:
    with get_session() as session:
        query = session.query(Prescription).filter(Prescription.doctor_id == doctor_id)
        if search:
            like = f"%{search.strip()}%"
            query = query.join(User, Prescription.patient_id == User.id).filter(
                (User.full_name.ilike(like)) | (Prescription.code.ilike(like)) | (Prescription.diagnosis.ilike(like))
            )
        rows = query.order_by(Prescription.issued_at.desc()).all()
        return [_rx_to_dict(r) for r in rows]


def list_all(
    search: str = "",
    doctor_id: Optional[int] = None,
    patient_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> list[dict]:
    """Admin-wide listing with doctor-wise / patient-wise / date-wise filters."""
    with get_session() as session:
        query = session.query(Prescription)
        if doctor_id:
            query = query.filter(Prescription.doctor_id == doctor_id)
        if patient_id:
            query = query.filter(Prescription.patient_id == patient_id)
        if date_from:
            query = query.filter(Prescription.issued_at >= datetime.combine(date_from, datetime.min.time()))
        if date_to:
            query = query.filter(Prescription.issued_at <= datetime.combine(date_to, datetime.max.time()))
        if search:
            like = f"%{search.strip()}%"
            query = query.filter(
                (Prescription.code.ilike(like)) | (Prescription.diagnosis.ilike(like))
            )
        rows = query.order_by(Prescription.issued_at.desc()).all()
        return [_rx_to_dict(r) for r in rows]


def update_details(
    prescription_id: int,
    diagnosis: Optional[str] = None,
    advice: Optional[str] = None,
    doctor_notes: Optional[str] = None,
) -> ServiceResult:
    """Feature 1 'Edit': lets a doctor correct diagnosis/advice/notes on
    a prescription they already issued. The medicine list itself is
    immutable once issued (issue a fresh prescription for dosage
    changes) so dispensing/PDF history always matches what was printed."""
    with get_session() as session:
        rx = session.get(Prescription, prescription_id)
        if not rx:
            return ServiceResult(False, "Prescription not found.")
        if diagnosis is not None:
            rx.diagnosis = diagnosis or None
        if advice is not None:
            rx.advice = advice or None
        if doctor_notes is not None:
            rx.doctor_notes = doctor_notes or None
        session.commit()
        return ServiceResult(True, "Prescription updated.")


def update_status(prescription_id: int, new_status: str) -> ServiceResult:
    with get_session() as session:
        rx = session.get(Prescription, prescription_id)
        if not rx:
            return ServiceResult(False, "Prescription not found.")
        rx.status = new_status
        session.commit()
        return ServiceResult(True, f"Prescription marked as {new_status}.")


def auto_expire_overdue() -> int:
    """Flips any 'active' prescription past its valid_until date to
    'expired'. Cheap enough to call on every dashboard load."""
    today = date.today()
    with get_session() as session:
        rows = (
            session.query(Prescription)
            .filter(Prescription.status == "active", Prescription.valid_until < today)
            .all()
        )
        for rx in rows:
            rx.status = "expired"
        if rows:
            session.commit()
        return len(rows)


# --------------------------------------------------------------------------
# Analytics (Feature 7 + Feature 8)
# --------------------------------------------------------------------------
def prescription_count(doctor_id: Optional[int] = None, days: Optional[int] = None) -> int:
    with get_session() as session:
        query = session.query(func.count(Prescription.id))
        if doctor_id:
            query = query.filter(Prescription.doctor_id == doctor_id)
        if days:
            since = datetime.utcnow() - timedelta(days=days)
            query = query.filter(Prescription.issued_at >= since)
        return query.scalar() or 0


def most_prescribed_medicines(doctor_id: Optional[int] = None, limit: int = 10) -> list[dict]:
    with get_session() as session:
        query = (
            session.query(PrescriptionItem.medicine_name, func.count(PrescriptionItem.id))
            .join(Prescription, PrescriptionItem.prescription_id == Prescription.id)
        )
        if doctor_id:
            query = query.filter(Prescription.doctor_id == doctor_id)
        rows = (
            query.group_by(PrescriptionItem.medicine_name)
            .order_by(func.count(PrescriptionItem.id).desc())
            .limit(limit)
            .all()
        )
        return [{"medicine_name": name, "count": c} for name, c in rows]


def prescriptions_per_day(days: int = 14, doctor_id: Optional[int] = None) -> list[dict]:
    start = date.today() - timedelta(days=days - 1)
    with get_session() as session:
        query = session.query(Prescription.issued_at, Prescription.id).filter(
            Prescription.issued_at >= datetime.combine(start, datetime.min.time())
        )
        if doctor_id:
            query = query.filter(Prescription.doctor_id == doctor_id)
        rows = query.all()

    counts = Counter((issued_at.date() if issued_at else start) for issued_at, _id in rows)
    return [
        {"date": start + timedelta(days=i), "count": counts.get(start + timedelta(days=i), 0)}
        for i in range(days)
    ]


def top_doctors_by_prescriptions(limit: int = 10) -> list[dict]:
    with get_session() as session:
        rows = (
            session.query(User.full_name, func.count(Prescription.id))
            .join(Doctor, Doctor.user_id == User.id)
            .join(Prescription, Prescription.doctor_id == Doctor.id)
            .group_by(User.full_name)
            .order_by(func.count(Prescription.id).desc())
            .limit(limit)
            .all()
        )
        return [{"doctor_name": name, "count": c} for name, c in rows]
