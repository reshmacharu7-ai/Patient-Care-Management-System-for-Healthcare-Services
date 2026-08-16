"""
services/specialty_service.py
-------------------------------
CRUD for medical specialties. Dashboards only ever deal with plain
dicts here -- never raw SQLAlchemy objects -- so a session can safely
close before the caller touches the data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy.exc import IntegrityError

from database.db import get_session
from database.models import Doctor, Specialty


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


def _to_dict(specialty: Specialty, doctor_count: int = 0) -> dict:
    return {
        "id": specialty.id,
        "name": specialty.name,
        "description": specialty.description,
        "icon": specialty.icon,
        "doctor_count": doctor_count,
    }


def list_specialties() -> list[dict]:
    """Returns every specialty with a live count of doctors assigned to it."""
    with get_session() as session:
        specialties = session.query(Specialty).order_by(Specialty.name.asc()).all()
        result = []
        for s in specialties:
            count = session.query(Doctor).filter(Doctor.specialty_id == s.id).count()
            result.append(_to_dict(s, count))
        return result


def get_specialty(specialty_id: int) -> Optional[dict]:
    with get_session() as session:
        s = session.query(Specialty).filter(Specialty.id == specialty_id).first()
        return _to_dict(s) if s else None


def create_specialty(name: str, description: str = "", icon: str = "🩺") -> ServiceResult:
    name = (name or "").strip()
    if not name:
        return ServiceResult(False, "Specialty name is required.")

    with get_session() as session:
        if session.query(Specialty).filter(Specialty.name == name).first():
            return ServiceResult(False, "A specialty with this name already exists.")

        specialty = Specialty(name=name, description=description or None, icon=icon or None)
        session.add(specialty)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return ServiceResult(False, "A specialty with this name already exists.")
        session.refresh(specialty)
        return ServiceResult(True, "Specialty created.", _to_dict(specialty))


def update_specialty(
    specialty_id: int, name: str = None, description: str = None, icon: str = None
) -> ServiceResult:
    with get_session() as session:
        specialty = session.query(Specialty).filter(Specialty.id == specialty_id).first()
        if not specialty:
            return ServiceResult(False, "Specialty not found.")

        if name is not None and name.strip():
            specialty.name = name.strip()
        if description is not None:
            specialty.description = description or None
        if icon is not None:
            specialty.icon = icon or None

        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return ServiceResult(False, "A specialty with this name already exists.")
        session.refresh(specialty)
        return ServiceResult(True, "Specialty updated.", _to_dict(specialty))


def delete_specialty(specialty_id: int) -> ServiceResult:
    with get_session() as session:
        specialty = session.query(Specialty).filter(Specialty.id == specialty_id).first()
        if not specialty:
            return ServiceResult(False, "Specialty not found.")

        in_use = session.query(Doctor).filter(Doctor.specialty_id == specialty_id).count()
        if in_use:
            return ServiceResult(
                False,
                f"Cannot delete -- {in_use} doctor(s) are currently assigned to this specialty.",
            )

        session.delete(specialty)
        session.commit()
        return ServiceResult(True, "Specialty deleted.")


def specialty_options() -> list[tuple[int, str]]:
    """Returns (id, name) pairs for use in selectboxes."""
    with get_session() as session:
        rows = session.query(Specialty).order_by(Specialty.name.asc()).all()
        return [(s.id, s.name) for s in rows]
