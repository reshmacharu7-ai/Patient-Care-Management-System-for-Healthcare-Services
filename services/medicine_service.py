"""
services/medicine_service.py
-----------------------------
Feature 2 (Medicine master database) + Feature 4 (Admin pharmacy
management) data-access layer. Follows the same pattern as the other
services/*.py modules: every function opens/closes its own session
and returns plain dicts, so dashboard/*.py never has to juggle
SQLAlchemy sessions or detached-instance errors.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import or_, select

from database.db import get_session
from database.medicine_seed_data import iter_medicine_seed
from database.models import Medicine

CATEGORIES = [
    "Analgesic", "Antibiotic", "Antifungal", "Antiviral", "Cardiology",
    "Neurology", "Orthopedic", "Dermatology", "Diabetes", "ENT",
    "Respiratory", "Vitamin", "Gastrointestinal", "Gynecology",
    "Emergency", "Vaccination",
]

DOSAGE_FORMS = [
    "Tablet", "Capsule", "Syrup", "Injection", "Cream", "Ointment", "Gel",
    "Drops", "Ear Drops", "Nasal Drops", "Nasal Spray", "Inhaler",
    "Lotion", "Powder", "Shampoo", "Suspension", "Sachet", "IV Infusion",
]

# Milestone 3: medicine images are saved to disk (NOT as BLOBs in MySQL --
# per the brief's "do not store unnecessarily huge image files in MySQL").
# Only the relative path is stored in medicines.image_url, exactly like the
# existing column already expected.
MEDICINE_IMAGE_DIR = os.path.join("assets", "uploads", "medicines")


def save_medicine_image(file_bytes: bytes, original_filename: str) -> str:
    """Writes an uploaded medicine image to disk and returns the relative
    path to store in Medicine.image_url. Raises ValueError on a disallowed
    extension so the caller can show a friendly error instead of silently
    saving an unexpected file type."""
    ext = os.path.splitext(original_filename or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise ValueError("Only PNG, JPG, JPEG, or WEBP images are supported for medicine photos.")
    os.makedirs(MEDICINE_IMAGE_DIR, exist_ok=True)
    fname = f"{uuid.uuid4().hex}{ext}"
    full_path = os.path.join(MEDICINE_IMAGE_DIR, fname)
    with open(full_path, "wb") as f:
        f.write(file_bytes)
    return full_path


@dataclass
class ServiceResult:
    success: bool
    message: str
    data: Optional[dict] = None


def _med_to_dict(m: Medicine) -> dict:
    return {
        "id": m.id,
        "name": m.name,
        "generic_name": m.generic_name,
        "brand_name": getattr(m, "brand_name", None),
        "category": m.category,
        "description": m.description,
        "dosage_form": m.dosage_form,
        "strength": m.strength,
        "image_url": m.image_url,
        "stock": m.stock or 0,
        "price": float(m.price) if m.price is not None else 0.0,
        "manufacturer": m.manufacturer,
        "low_stock_threshold": m.low_stock_threshold or 20,
        "expiry_date": getattr(m, "expiry_date", None),
        "is_active": m.is_active,
        "created_at": m.created_at,
    }


# --------------------------------------------------------------------------
# Startup seed (Feature 2: ~500+ generic medicines)
# --------------------------------------------------------------------------
def seed_medicines_if_empty() -> int:
    """Idempotent: only inserts the 500+ medicine catalogue the first
    time the table is empty. Safe to call on every app startup."""
    with get_session() as session:
        existing = session.execute(select(Medicine.id).limit(1)).first()
        if existing:
            return 0

        rows = [
            Medicine(
                name=seed["name"],
                generic_name=seed["generic_name"],
                category=seed["category"],
                description=seed["description"],
                dosage_form=seed["dosage_form"],
                strength=seed["strength"],
                price=seed["price"],
                stock=seed["stock"],
                manufacturer=seed["manufacturer"],
                image_url=None,
                is_active=True,
                created_at=datetime.utcnow(),
            )
            for seed in iter_medicine_seed()
        ]
        session.add_all(rows)
        session.commit()
        return len(rows)


# --------------------------------------------------------------------------
# Listing / search (Patient "Browse Pharmacy", Doctor "New Prescription",
# Admin "Pharmacy")
# --------------------------------------------------------------------------
def list_medicines(
    search: str = "",
    category: Optional[str] = None,
    active_only: bool = True,
    limit: int = 1000,
) -> list[dict]:
    with get_session() as session:
        query = select(Medicine)
        if active_only:
            query = query.where(Medicine.is_active.is_(True))
        if category and category != "All":
            query = query.where(Medicine.category == category)
        if search:
            like = f"%{search.strip()}%"
            query = query.where(or_(Medicine.name.ilike(like), Medicine.generic_name.ilike(like)))
        query = query.order_by(Medicine.category, Medicine.name).limit(limit)
        rows = session.execute(query).scalars().all()
        return [_med_to_dict(m) for m in rows]


def list_categories() -> list[str]:
    with get_session() as session:
        rows = session.execute(
            select(Medicine.category).distinct().where(Medicine.category.isnot(None)).order_by(Medicine.category)
        ).scalars().all()
        return list(rows) or CATEGORIES


def get_medicine(medicine_id: int) -> Optional[dict]:
    with get_session() as session:
        m = session.get(Medicine, medicine_id)
        return _med_to_dict(m) if m else None


def medicine_options(search: str = "") -> list[tuple[int, str]]:
    """(id, label) pairs for the doctor's medicine-selector dropdown."""
    meds = list_medicines(search=search, limit=500)
    return [(m["id"], f"{m['name']} — {m['dosage_form'] or ''} ({m['category']})") for m in meds]


# --------------------------------------------------------------------------
# Admin CRUD (Feature 4)
# --------------------------------------------------------------------------
def create_medicine(
    name: str, generic_name: str = "", category: str = "", description: str = "",
    dosage_form: str = "", strength: str = "", price: float = 0.0, stock: int = 0,
    manufacturer: str = "", image_url: Optional[str] = None,
    brand_name: str = "", expiry_date: Optional[date] = None,
) -> ServiceResult:
    if not name or not name.strip():
        return ServiceResult(False, "Medicine name is required.")
    with get_session() as session:
        med = Medicine(
            name=name.strip(), generic_name=generic_name or None, brand_name=brand_name or None,
            category=category or "Uncategorized",
            description=description or None, dosage_form=dosage_form or None, strength=strength or None,
            price=price, stock=stock, manufacturer=manufacturer or None, image_url=image_url,
            expiry_date=expiry_date, is_active=True, created_at=datetime.utcnow(),
        )
        session.add(med)
        session.commit()
        session.refresh(med)
        return ServiceResult(True, f"'{med.name}' added to the pharmacy catalogue.", _med_to_dict(med))


def update_medicine(medicine_id: int, **fields) -> ServiceResult:
    with get_session() as session:
        med = session.get(Medicine, medicine_id)
        if not med:
            return ServiceResult(False, "Medicine not found.")
        for key, value in fields.items():
            if value is not None and hasattr(med, key):
                setattr(med, key, value)
        session.commit()
        session.refresh(med)
        return ServiceResult(True, "Medicine updated.", _med_to_dict(med))


def delete_medicine(medicine_id: int) -> ServiceResult:
    """Soft delete -- keeps prescription history intact since
    PrescriptionItem stores a name snapshot, not just a FK."""
    with get_session() as session:
        med = session.get(Medicine, medicine_id)
        if not med:
            return ServiceResult(False, "Medicine not found.")
        med.is_active = False
        session.commit()
        return ServiceResult(True, f"'{med.name}' removed from the active catalogue.")


def restore_medicine(medicine_id: int) -> ServiceResult:
    with get_session() as session:
        med = session.get(Medicine, medicine_id)
        if not med:
            return ServiceResult(False, "Medicine not found.")
        med.is_active = True
        session.commit()
        return ServiceResult(True, f"'{med.name}' restored.")


def update_stock(medicine_id: int, new_stock: int) -> ServiceResult:
    with get_session() as session:
        med = session.get(Medicine, medicine_id)
        if not med:
            return ServiceResult(False, "Medicine not found.")
        med.stock = max(0, int(new_stock))
        session.commit()
        return ServiceResult(True, f"Stock for '{med.name}' updated to {med.stock}.")


def adjust_stock(medicine_id: int, delta: int) -> ServiceResult:
    with get_session() as session:
        med = session.get(Medicine, medicine_id)
        if not med:
            return ServiceResult(False, "Medicine not found.")
        med.stock = max(0, (med.stock or 0) + delta)
        session.commit()
        return ServiceResult(True, f"Stock for '{med.name}' is now {med.stock}.")


def low_stock_medicines(threshold_override: Optional[int] = None) -> list[dict]:
    meds = list_medicines(limit=2000)
    return [
        m for m in meds
        if m["stock"] <= (threshold_override if threshold_override is not None else m["low_stock_threshold"])
    ]


def expiring_soon_medicines(within_days: int = 60) -> list[dict]:
    """Medicines whose expiry_date falls within the next `within_days`
    days (already-expired items are included too, listed first)."""
    cutoff = date.today() + timedelta(days=within_days)
    meds = list_medicines(limit=2000)
    out = [m for m in meds if m["expiry_date"] and m["expiry_date"] <= cutoff]
    out.sort(key=lambda m: m["expiry_date"])
    return out


def stock_summary() -> dict:
    meds = list_medicines(limit=2000)
    return {
        "total_medicines": len(meds),
        "total_stock_units": sum(m["stock"] for m in meds),
        "low_stock_count": sum(1 for m in meds if m["stock"] <= m["low_stock_threshold"]),
        "out_of_stock_count": sum(1 for m in meds if m["stock"] == 0),
        "expiring_soon_count": len(expiring_soon_medicines()),
        "categories": len({m["category"] for m in meds if m["category"]}),
    }
