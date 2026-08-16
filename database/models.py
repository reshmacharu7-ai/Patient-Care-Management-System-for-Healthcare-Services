"""
database/models.py
-------------------
SQLAlchemy ORM models. These map 1:1 onto the MySQL schema you already
created in `patient_care_db` (users, specialties, doctors, doctor_slots,
appointments, health_records, chat_messages). Column names, types and
constraints mirror your CREATE TABLE statements exactly so
`Base.metadata.create_all()` is a safe no-op against your existing DB.
"""

from __future__ import annotations

import enum
from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Role(str, enum.Enum):
    """Application-level roles. Stored as plain strings in `users.role`
    so the column matches your existing VARCHAR(20) schema exactly."""

    ADMIN = "admin"
    DOCTOR = "doctor"
    PATIENT = "patient"


# --------------------------------------------------------------------------
# users
# --------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    gender: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    dob: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_active: Mapped[Optional[bool]] = mapped_column(Boolean, default=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow)

    doctor_profile: Mapped[Optional["Doctor"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.id} email={self.email} role={self.role}>"


# --------------------------------------------------------------------------
# specialties
# --------------------------------------------------------------------------
class Specialty(Base):
    __tablename__ = "specialties"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    icon: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    doctors: Mapped[list["Doctor"]] = relationship(back_populates="specialty")


# --------------------------------------------------------------------------
# doctors
# --------------------------------------------------------------------------
class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True)
    specialty_id: Mapped[Optional[int]] = mapped_column(ForeignKey("specialties.id"), nullable=True)
    bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    experience_years: Mapped[Optional[int]] = mapped_column(nullable=True)
    consultation_fee: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Milestone 4 (follow-up): separate PERSONAL/CONTACT email from the
    # LOGIN email stored on `users.email`. `users.email` stays the doctor's
    # account/login username (unique, unchanged) -- this new column is only
    # where the SMTP welcome email is delivered, so a hospital-issued login
    # address (e.g. dr.aswin@ipcms.com) and a real personal inbox (e.g.
    # aswin.personal@gmail.com) can differ. Nullable + no uniqueness
    # constraint: it's contact info, not a login credential, and existing
    # doctor rows created before this column existed simply have it NULL.
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    user: Mapped["User"] = relationship(back_populates="doctor_profile")
    specialty: Mapped[Optional["Specialty"]] = relationship(back_populates="doctors")
    slots: Mapped[list["DoctorSlot"]] = relationship(back_populates="doctor", cascade="all, delete-orphan")


# --------------------------------------------------------------------------
# doctor_slots
# --------------------------------------------------------------------------
class DoctorSlot(Base):
    __tablename__ = "doctor_slots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    day_of_week: Mapped[int] = mapped_column(nullable=False)  # 0=Monday .. 6=Sunday
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[Optional[bool]] = mapped_column(Boolean, default=True)

    doctor: Mapped["Doctor"] = relationship(back_populates="slots")


# --------------------------------------------------------------------------
# appointments
# --------------------------------------------------------------------------
class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        UniqueConstraint("doctor_id", "scheduled_date", "start_time", name="uq_doctor_slot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(20), default="pending")
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # "patient" | "admin"
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow)

    patient: Mapped["User"] = relationship(foreign_keys=[patient_id])
    doctor: Mapped["Doctor"] = relationship(foreign_keys=[doctor_id])


# --------------------------------------------------------------------------
# health_records
# --------------------------------------------------------------------------
class HealthRecord(Base):
    __tablename__ = "health_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    recorded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow)
    heart_rate: Mapped[Optional[int]] = mapped_column(nullable=True)
    blood_pressure: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    troponin: Mapped[Optional[float]] = mapped_column(Numeric(6, 3), nullable=True)
    ejection_fraction: Mapped[Optional[int]] = mapped_column(nullable=True)
    cardiac_output: Mapped[Optional[float]] = mapped_column(Numeric(5, 2), nullable=True)
    pulse_oximetry: Mapped[Optional[int]] = mapped_column(nullable=True)
    ecg_note: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    diagnosis: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    doctor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("doctors.id"), nullable=True)

    patient: Mapped["User"] = relationship(foreign_keys=[patient_id])
    doctor: Mapped[Optional["Doctor"]] = relationship(foreign_keys=[doctor_id])


# --------------------------------------------------------------------------
# medicines  (Feature 2: Medicine master database)
# --------------------------------------------------------------------------
class Medicine(Base):
    __tablename__ = "medicines"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    generic_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    brand_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dosage_form: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # tablet/capsule/syrup...
    strength: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)     # e.g. "500 mg"
    image_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    stock: Mapped[Optional[int]] = mapped_column(default=0)
    price: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    manufacturer: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    low_stock_threshold: Mapped[Optional[int]] = mapped_column(default=20)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_active: Mapped[Optional[bool]] = mapped_column(Boolean, default=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Medicine id={self.id} name={self.name}>"


# --------------------------------------------------------------------------
# prescriptions  (Feature 1: E-Prescription System)
# --------------------------------------------------------------------------
class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, unique=True)  # e.g. RX-00001
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    appointment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("appointments.id"), nullable=True)
    diagnosis: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    advice: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    doctor_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(20), default="active")  # active/expired/cancelled
    issued_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow)
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    patient: Mapped["User"] = relationship(foreign_keys=[patient_id])
    doctor: Mapped["Doctor"] = relationship(foreign_keys=[doctor_id])
    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="prescription", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Prescription id={self.id} code={self.code}>"


# --------------------------------------------------------------------------
# prescription_items  (medicines within a prescription)
# --------------------------------------------------------------------------
class PrescriptionItem(Base):
    __tablename__ = "prescription_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id"), nullable=False)
    medicine_id: Mapped[Optional[int]] = mapped_column(ForeignKey("medicines.id"), nullable=True)
    medicine_name: Mapped[str] = mapped_column(String(160), nullable=False)  # snapshot, survives medicine edits
    dosage: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)      # e.g. "1 tablet"
    frequency: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)   # e.g. "Twice a day"
    duration: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)    # e.g. "7 days"
    quantity: Mapped[Optional[int]] = mapped_column(nullable=True)
    timing: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)  # "Morning, After Food"
    instructions: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    prescription: Mapped["Prescription"] = relationship(back_populates="items")
    medicine: Mapped[Optional["Medicine"]] = relationship(foreign_keys=[medicine_id])


# --------------------------------------------------------------------------
# chat_messages
# --------------------------------------------------------------------------
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)  # "user" | "assistant"
    content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow)

    # Milestone 4: uploaded-file persistence inside chat (Part 3 of the
    # brief). All three are nullable/None for ordinary text messages --
    # only populated on the user message a file was attached to, so the
    # attachment stays visually associated with that exact turn even
    # after a rerun / page refresh / re-login.
    attachment_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    attachment_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    attachment_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # "image" | "pdf"

    user: Mapped["User"] = relationship()
