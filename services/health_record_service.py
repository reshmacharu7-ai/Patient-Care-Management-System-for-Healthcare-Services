"""
services/health_record_service.py
------------------------------------
Add/list cardiac vitals. Admins and Doctors can add records for a
patient; Patients and Doctors can read them. Also exposes small
trend-data helpers consumed by graphs/health_charts.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from database.db import get_session
from database.models import Doctor, HealthRecord, User

VITAL_FIELDS = (
    "heart_rate",
    "blood_pressure",
    "troponin",
    "ejection_fraction",
    "cardiac_output",
    "pulse_oximetry",
)


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


def _record_to_dict(record: HealthRecord) -> dict:
    return {
        "id": record.id,
        "patient_id": record.patient_id,
        "recorded_at": record.recorded_at,
        "heart_rate": record.heart_rate,
        "blood_pressure": record.blood_pressure,
        "troponin": float(record.troponin) if record.troponin is not None else None,
        "ejection_fraction": record.ejection_fraction,
        "cardiac_output": float(record.cardiac_output) if record.cardiac_output is not None else None,
        "pulse_oximetry": record.pulse_oximetry,
        "ecg_note": record.ecg_note,
        "diagnosis": record.diagnosis,
        "notes": record.notes,
        "doctor_id": record.doctor_id,
        "doctor_name": record.doctor.user.full_name if record.doctor and record.doctor.user else "Administrator",
    }


def add_record(
    patient_id: int,
    doctor_id: Optional[int] = None,
    heart_rate: Optional[int] = None,
    blood_pressure: str = "",
    troponin: Optional[float] = None,
    ejection_fraction: Optional[int] = None,
    cardiac_output: Optional[float] = None,
    pulse_oximetry: Optional[int] = None,
    ecg_note: str = "",
    diagnosis: str = "",
    notes: str = "",
) -> ServiceResult:
    with get_session() as session:
        patient = session.query(User).filter(User.id == patient_id).first()
        if not patient:
            return ServiceResult(False, "Patient not found.")

        record = HealthRecord(
            patient_id=patient_id,
            doctor_id=doctor_id,
            heart_rate=heart_rate,
            blood_pressure=blood_pressure or None,
            troponin=troponin,
            ejection_fraction=ejection_fraction,
            cardiac_output=cardiac_output,
            pulse_oximetry=pulse_oximetry,
            ecg_note=ecg_note or None,
            diagnosis=diagnosis or None,
            notes=notes or None,
        )
        session.add(record)
        session.commit()
        session.refresh(record)
        return ServiceResult(True, "Health record saved.", _record_to_dict(record))


def list_for_patient(patient_id: int, limit: Optional[int] = None) -> list[dict]:
    with get_session() as session:
        query = (
            session.query(HealthRecord)
            .filter(HealthRecord.patient_id == patient_id)
            .order_by(HealthRecord.recorded_at.desc())
        )
        if limit:
            query = query.limit(limit)
        return [_record_to_dict(r) for r in query.all()]


def latest_for_patient(patient_id: int) -> Optional[dict]:
    records = list_for_patient(patient_id, limit=1)
    return records[0] if records else None


def trend_data(patient_id: int, field: str) -> list[dict]:
    """Returns [{recorded_at, value}] ascending by time, skipping nulls,
    for a single vital field -- ready to hand to graphs/health_charts.py."""
    if field not in VITAL_FIELDS:
        raise ValueError(f"Unknown vital field: {field}")

    records = list_for_patient(patient_id)
    records.sort(key=lambda r: r["recorded_at"] or r["id"])
    return [
        {"recorded_at": r["recorded_at"], "value": r[field]}
        for r in records
        if r[field] is not None
    ]
