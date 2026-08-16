"""
ai/tool_functions.py
-----------------------
Phase 3.5 -- Personalized AI Hospital Assistant, tool layer.

This is the *only* new "brains" module the chatbot is allowed to reach
into for hospital data. It never writes SQL and never touches MySQL
directly -- every function below is a thin wrapper around the existing,
unmodified services/*.py layer (the same functions the Appointments,
Doctors, Patient Records and Analytics tabs already call). The LLM
picks a function by name; this file runs the real Python and returns
plain, readable text. MySQL remains the single source of truth.

Security model (mirrors the rest of the app):
  - Patient tools are built inside build_patient_tools(user, ...) and
    close over that patient's own user_id. No patient tool accepts a
    patient_id argument, so "show me someone else's records" is not
    something the model even has a parameter to express.
  - Doctor tools close over the calling doctor's own doctor_id and are
    filtered to patients that doctor actually has appointments/records
    with -- a doctor can never look up an arbitrary patient by ID.
  - Admin tools are aggregate/reporting only; they mirror exactly what
    the existing Admin > Analytics / Dashboard tabs already show.

Every tool returns a short, plain-text string (never JSON, never raw
ORM objects) because that's what the model narrates best -- and it's
also naturally impossible to leak a stray database column that way.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from services import appointment_service, doctor_service, health_record_service, medicine_service, prescription_service, specialty_service

WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# A tool dispatch table is just {name: callable}. Specs are the JSON-schema
# descriptions sent to Groq's OpenAI-compatible tool-calling API.
Dispatch = dict[str, Callable[..., str]]
Specs = list[dict]


# ==========================================================================
# Small shared helpers (date parsing, specialty/doctor resolution, formatting)
# ==========================================================================
def _parse_date(text: "str | None") -> "date | None":
    """Accepts 'today', 'tomorrow', 'yesterday', a weekday name (next
    occurrence), or common date formats. Returns None for anything it
    can't confidently parse -- callers must then ask the user to clarify
    rather than guessing a date."""
    if not text or not text.strip():
        return date.today()
    t = text.strip().lower()
    if t == "today":
        return date.today()
    if t == "tomorrow":
        return date.today() + timedelta(days=1)
    if t == "yesterday":
        return date.today() - timedelta(days=1)
    if t in WEEKDAY_NAMES:
        today = date.today()
        target = WEEKDAY_NAMES.index(t)
        days_ahead = (target - today.weekday()) % 7
        days_ahead = days_ahead or 7  # "monday" always means the *next* Monday
        return today + timedelta(days=days_ahead)
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def _resolve_specialty_id(name: "str | None") -> "int | None":
    if not name or not name.strip():
        return None
    options = specialty_service.specialty_options()
    needle = name.strip().lower()
    for sid, sname in options:
        if sname.lower() == needle:
            return sid
    for sid, sname in options:
        if needle in sname.lower() or sname.lower() in needle:
            return sid
    return None


def _fmt_doctor_line(d: dict) -> str:
    fee = f"₹{d['consultation_fee']:.0f}" if d.get("consultation_fee") is not None else "fee not set"
    exp = f"{d['experience_years']} yrs exp" if d.get("experience_years") is not None else "experience not set"
    status = "Active" if d.get("is_active") else "Inactive"
    return f"- Dr. {d['full_name']} ({d['specialty_name']}) -- {exp}, {fee}, {status}"


def _fmt_appt_line(a: dict, *, show_patient: bool = False, show_doctor: bool = True) -> str:
    who = f"{a['patient_name']} with " if show_patient else ""
    doc = f"Dr. {a['doctor_name']} ({a['specialty_name']})" if show_doctor else ""
    time_str = a["start_time"].strftime("%I:%M %p") if a.get("start_time") else "?"
    return f"[ID {a['id']}] {who}{doc} on {a['scheduled_date']} at {time_str} -- {a['status']}" + (
        f" · reason: {a['reason']}" if a.get("reason") else ""
    )


def _no_results(what: str) -> str:
    return f"No {what} found."


# ==========================================================================
# PATIENT TOOLS -- closed over the logged-in patient's own user id
# ==========================================================================
def _fmt_prescription_line(rx: dict, show_patient: bool = False) -> str:
    meds = ", ".join(it["medicine_name"] for it in rx.get("items", [])) or "no medicines listed"
    who = f"{rx['patient_name']} — " if show_patient else ""
    when = rx["issued_at"].strftime("%d %b %Y") if rx.get("issued_at") else "unknown date"
    return (
        f"- {who}{rx['code']} ({when}, {rx['status']}): Dr. {rx['doctor_name']} — "
        f"{rx.get('diagnosis') or 'no diagnosis recorded'} — Medicines: {meds}"
    )


def build_patient_tools(user: dict, signals: dict) -> tuple[Dispatch, Specs]:
    patient_id = user["id"]

    def list_doctors(specialty: str = "", only_active: bool = True) -> str:
        spec_id = _resolve_specialty_id(specialty) if specialty else None
        if specialty and spec_id is None:
            return f"I don't see a specialty called '{specialty}'. Try list_specialties to see valid names."
        rows = doctor_service.list_doctors(specialty_id=spec_id, only_active=only_active)
        if not rows:
            return _no_results("doctors")
        return "\n".join(_fmt_doctor_line(d) for d in rows)

    def top_fee_doctors(limit: int = 3, specialty: str = "") -> str:
        spec_id = _resolve_specialty_id(specialty) if specialty else None
        rows = doctor_service.list_doctors(specialty_id=spec_id, only_active=True)
        rows = [d for d in rows if d.get("consultation_fee") is not None]
        rows.sort(key=lambda d: d["consultation_fee"], reverse=True)
        rows = rows[: max(1, min(limit, 10))]
        if not rows:
            return _no_results("doctors with a fee on record")
        return "\n".join(_fmt_doctor_line(d) for d in rows)

    def lowest_fee_doctors(limit: int = 3, specialty: str = "") -> str:
        spec_id = _resolve_specialty_id(specialty) if specialty else None
        rows = doctor_service.list_doctors(specialty_id=spec_id, only_active=True)
        rows = [d for d in rows if d.get("consultation_fee") is not None]
        rows.sort(key=lambda d: d["consultation_fee"])
        rows = rows[: max(1, min(limit, 10))]
        if not rows:
            return _no_results("doctors with a fee on record")
        return "\n".join(_fmt_doctor_line(d) for d in rows)

    def doctors_by_experience(min_years: int = 0, specialty: str = "") -> str:
        spec_id = _resolve_specialty_id(specialty) if specialty else None
        rows = doctor_service.list_doctors(specialty_id=spec_id, only_active=True)
        rows = [d for d in rows if (d.get("experience_years") or 0) >= min_years]
        rows.sort(key=lambda d: d.get("experience_years") or 0, reverse=True)
        if not rows:
            return _no_results(f"doctors with {min_years}+ years of experience")
        return "\n".join(_fmt_doctor_line(d) for d in rows)

    def list_specialties() -> str:
        rows = specialty_service.list_specialties()
        if not rows:
            return _no_results("specialties")
        return "\n".join(f"- {s['name']} ({s['doctor_count']} doctor(s))" for s in rows)

    def available_doctors(date_text: str = "today", specialty: str = "", days: int = 1) -> str:
        the_date = _parse_date(date_text)
        if the_date is None:
            return f"I couldn't understand the date '{date_text}'. Try 'today', 'tomorrow', a weekday, or YYYY-MM-DD."
        spec_id = _resolve_specialty_id(specialty) if specialty else None
        if specialty and spec_id is None:
            return f"I don't see a specialty called '{specialty}'."
        doctors = doctor_service.list_doctors(specialty_id=spec_id, only_active=True)
        if not doctors:
            return _no_results("active doctors")

        days = max(1, min(days, 14))
        lines = []
        for offset in range(days):
            d = the_date + timedelta(days=offset)
            day_lines = []
            for doc in doctors:
                slots = appointment_service.available_slots(doc["id"], d)
                if slots:
                    times = ", ".join(s.strftime("%I:%M %p") for s in slots[:6])
                    more = f" (+{len(slots) - 6} more)" if len(slots) > 6 else ""
                    day_lines.append(f"  - Dr. {doc['full_name']} ({doc['specialty_name']}): {times}{more}")
            if day_lines:
                lines.append(f"{d.strftime('%A, %d %b %Y')}:")
                lines.extend(day_lines)
        if not lines:
            return f"No doctors have open slots in the requested window starting {the_date}."
        return "\n".join(lines)

    def doctor_schedule(doctor_name: str) -> str:
        if not doctor_name or not doctor_name.strip():
            return "Please give me a doctor's name to look up."
        matches = doctor_service.list_doctors(search=doctor_name, only_active=True)
        if not matches:
            return f"I couldn't find an active doctor matching '{doctor_name}'."
        if len(matches) > 1:
            names = ", ".join(f"Dr. {d['full_name']}" for d in matches[:6])
            return f"That matches more than one doctor: {names}. Could you be more specific?"
        doc = matches[0]
        slots = doctor_service.list_slots(doc["id"])
        header = _fmt_doctor_line(doc)
        if not slots:
            return f"{header}\nNo weekly availability has been configured for this doctor yet."
        body = "\n".join(
            f"  - {s['day_name']}: {s['start_time'].strftime('%I:%M %p')} - {s['end_time'].strftime('%I:%M %p')}"
            + ("" if s["is_active"] else " (inactive)")
            for s in slots
        )
        return f"{header}\n{body}"

    def my_upcoming_appointments() -> str:
        rows = [
            a
            for a in appointment_service.list_appointments(patient_id=patient_id, upcoming_only=True)
            if a["status"] in ("pending", "confirmed")
        ]
        if not rows:
            return "You have no upcoming appointments."
        rows.sort(key=lambda a: (a["scheduled_date"], a["start_time"]))
        return "\n".join(_fmt_appt_line(a) for a in rows)

    def my_previous_appointments(limit: int = 10) -> str:
        rows = [a for a in appointment_service.list_appointments(patient_id=patient_id) if a["status"] == "completed"]
        if not rows:
            return "You have no completed appointments on record yet."
        return "\n".join(_fmt_appt_line(a) for a in rows[: max(1, min(limit, 25))])

    def cancel_my_appointment(appointment_id: int) -> str:
        rows = appointment_service.list_appointments(patient_id=patient_id)
        match = next((a for a in rows if a["id"] == appointment_id), None)
        if not match:
            return "I couldn't find that appointment under your account -- double-check the ID from 'my upcoming appointments'."
        if match["status"] not in ("pending", "confirmed"):
            return f"That appointment is already {match['status']} and can't be cancelled."
        result = appointment_service.cancel_appointment(appointment_id)
        return result.message if result.success else f"Couldn't cancel it: {result.message}"

    def my_health_summary() -> str:
        from ai.health_assistant import build_patient_context

        return build_patient_context(user)

    def my_health_history(limit: int = 10) -> str:
        records = health_record_service.list_for_patient(patient_id, limit=max(1, min(limit, 25)))
        if not records:
            return "No health records have been saved for you yet."
        lines = []
        for r in records:
            when = r["recorded_at"].strftime("%d %b %Y") if r["recorded_at"] else "unknown date"
            lines.append(
                f"- {when}: HR {r['heart_rate']} bpm, BP {r['blood_pressure']}, SpO2 {r['pulse_oximetry']}%, "
                f"EF {r['ejection_fraction']}%, Troponin {r['troponin']}, "
                f"diagnosis: {r['diagnosis'] or 'none recorded'} (recorded by {r['doctor_name']})"
            )
        return "\n".join(lines)

    def my_profile() -> str:
        from services.patient_service import get_patient

        p = get_patient(patient_id) or {}
        return (
            f"Name: {p.get('full_name', user['full_name'])}\n"
            f"Email: {p.get('email', user['email'])}\n"
            f"Phone: {p.get('phone') or 'not set'}\n"
            f"Gender: {p.get('gender') or 'not set'}\n"
            f"Date of birth: {p.get('dob') or 'not set'}\n"
            f"Account status: {'Active' if p.get('is_active', True) else 'Inactive'}"
        )

    def search_hospital_knowledge(query: str) -> str:
        from rag.rag_service import search_knowledge_base

        return search_knowledge_base(query)

    # ---- Milestone 3: prescription + pharmacy awareness (Sections 14-15) ----
    def my_prescriptions(limit: int = 10) -> str:
        rows = prescription_service.list_for_patient(patient_id)
        if not rows:
            return "You have no prescriptions on file yet."
        return "\n".join(_fmt_prescription_line(r) for r in rows[: max(1, min(limit, 25))])

    def my_latest_prescription() -> str:
        rows = prescription_service.list_for_patient(patient_id)
        if not rows:
            return "You have no prescriptions on file yet."
        rx = rows[0]  # already newest-first
        lines = [
            f"Prescription {rx['code']} from Dr. {rx['doctor_name']} ({rx['specialty_name']}) on "
            f"{rx['issued_at'].strftime('%d %b %Y') if rx['issued_at'] else 'unknown date'} -- status: {rx['status']}.",
            f"Diagnosis: {rx.get('diagnosis') or 'not recorded'}.",
        ]
        for it in rx.get("items", []):
            lines.append(
                f"  - {it['medicine_name']}: {it.get('dosage') or '-'}, {it.get('frequency') or '-'}, "
                f"for {it.get('duration') or '-'}, timing: {it.get('timing') or '-'}"
                + (f" -- {it['instructions']}" if it.get("instructions") else "")
            )
        if rx.get("advice"):
            lines.append(f"Doctor's advice: {rx['advice']}")
        return "\n".join(lines)

    def explain_prescription(prescription_code: str = "") -> str:
        rows = prescription_service.list_for_patient(patient_id)
        if not rows:
            return "You have no prescriptions on file yet."
        rx = rows[0]
        if prescription_code and prescription_code.strip():
            needle = prescription_code.strip().lower()
            match = next((r for r in rows if r["code"].lower() == needle), None)
            if not match:
                return f"I couldn't find a prescription with code '{prescription_code}' under your account."
            rx = match
        if not rx.get("items"):
            return f"Prescription {rx['code']} has no medicines listed."
        parts = [f"Prescription {rx['code']} ({rx.get('diagnosis') or 'no diagnosis recorded'}) contains:"]
        for it in rx["items"]:
            when_food = it.get("timing") or "no specific timing noted"
            parts.append(
                f"- {it['medicine_name']}: take {it.get('dosage') or 'as directed'}, "
                f"{it.get('frequency') or 'as directed'}, for {it.get('duration') or 'as directed'}, {when_food}."
                + (f" Instructions: {it['instructions']}" if it.get("instructions") else "")
            )
        return "\n".join(parts)

    def search_available_medicines(query: str) -> str:
        rows = medicine_service.list_medicines(search=query, limit=15)
        if not rows:
            return f"No medicine matching '{query}' was found in the pharmacy catalogue."
        return "\n".join(
            f"- {m['name']} ({m['category']}, {m['dosage_form'] or '-'}) -- "
            f"{'in stock' if m['stock'] > 0 else 'out of stock'}, ₹{m['price']:.2f}"
            for m in rows
        )

    def lookup_general_medicine_info(medicine_name: str) -> str:
        """External, non-hospital medicine-information lookup (Milestone 4
        follow-up) -- separate from search_available_medicines, which only
        checks THIS hospital's own inventory. Use this for a medicine that
        isn't in the pharmacy catalogue (e.g. from an uploaded tablet photo)
        as a supplementary, independently-sourced cross-check -- you may
        still answer from your own medical knowledge even if this returns
        nothing, per your instructions."""
        from services.medicine_info_service import lookup_medicine_info

        result = lookup_medicine_info(medicine_name)
        if not result or not result.found:
            return (
                f"No external record found for '{medicine_name}' either -- this doesn't mean the "
                f"medicine isn't real; answer from your own general medical knowledge as instructed."
            )
        return f"[{result.source}] {result.name}\n{result.summary}"

    def generate_my_health_report() -> str:
        """Signals the UI to render the patient's full health report (with
        trend charts) below the chat, with Preview/Download PDF/Download
        HTML buttons -- mirrors start_booking_flow's pattern."""
        signals["show_health_report"] = True
        return "Your health report is ready below -- you can preview it, or download it as a PDF or HTML file."

    def generate_my_prescription_report(prescription_code: str = "") -> str:
        rows = prescription_service.list_for_patient(patient_id)
        if not rows:
            return "You have no prescriptions to generate a report for."
        rx = rows[0]
        if prescription_code and prescription_code.strip():
            match = next((r for r in rows if r["code"].lower() == prescription_code.strip().lower()), None)
            if not match:
                return f"I couldn't find a prescription with code '{prescription_code}'."
            rx = match
        signals["show_prescription_report"] = rx["id"]
        return f"Prescription {rx['code']} is ready below -- you can preview it, or download it as a PDF or HTML file."

    def start_booking_flow() -> str:
        """Signals the UI to render the in-chat booking wizard."""
        signals["start_booking"] = True
        return (
            "Opening the booking assistant below the chat -- pick a specialty, doctor, date and time there "
            "and confirm to book, exactly like the Appointments tab."
        )

    dispatch: Dispatch = {
        "list_doctors": list_doctors,
        "top_fee_doctors": top_fee_doctors,
        "lowest_fee_doctors": lowest_fee_doctors,
        "doctors_by_experience": doctors_by_experience,
        "list_specialties": list_specialties,
        "available_doctors": available_doctors,
        "doctor_schedule": doctor_schedule,
        "my_upcoming_appointments": my_upcoming_appointments,
        "my_previous_appointments": my_previous_appointments,
        "cancel_my_appointment": cancel_my_appointment,
        "my_health_summary": my_health_summary,
        "my_health_history": my_health_history,
        "my_profile": my_profile,
        "search_hospital_knowledge": search_hospital_knowledge,
        "start_booking_flow": start_booking_flow,
        "my_prescriptions": my_prescriptions,
        "my_latest_prescription": my_latest_prescription,
        "explain_prescription": explain_prescription,
        "search_available_medicines": search_available_medicines,
        "lookup_general_medicine_info": lookup_general_medicine_info,
        "generate_my_health_report": generate_my_health_report,
        "generate_my_prescription_report": generate_my_prescription_report,
    }

    specs: Specs = [
        _spec("list_doctors", "List doctors, optionally by specialty.",
              {"specialty": _s("Specialty filter, e.g. 'Cardiology'. Empty = all."),
               "only_active": _b("Active doctors only. Default true.")}),
        _spec("top_fee_doctors", "Highest-fee doctors, descending.",
              {"limit": _i("Default 3."), "specialty": _s("Optional filter.")}),
        _spec("lowest_fee_doctors", "Lowest-fee doctors, ascending.",
              {"limit": _i("Default 3."), "specialty": _s("Optional filter.")}),
        _spec("doctors_by_experience", "Doctors by min years experience, most experienced first.",
              {"min_years": _i("Default 0."), "specialty": _s("Optional filter.")}),
        _spec("list_specialties", "All specialties + doctor counts.", {}),
        _spec("available_doctors", "Doctors free on a date/span. For a range set days (e.g. 7) in ONE call.",
              {"date_text": _s("'today'/'tomorrow'/weekday/YYYY-MM-DD."),
               "specialty": _s("Optional filter."),
               "days": _i("Days to check from date_text, default 1.")}),
        _spec("doctor_schedule", "Weekly slots + fee/experience for one named doctor.",
              {"doctor_name": _s("Doctor name (partial ok).", required=True)}),
        _spec("my_upcoming_appointments", "Caller's own upcoming appointments (incl. IDs to cancel).", {}),
        _spec("my_previous_appointments", "Caller's own completed/past appointments.",
              {"limit": _i("Default 10.")}),
        _spec("cancel_my_appointment", "Cancels one of caller's OWN appointments by ID.",
              {"appointment_id": _i("ID from my_upcoming_appointments.", required=True)}),
        _spec("my_health_summary", "Caller's own latest vitals + trend + next appointment.", {}),
        _spec("my_health_history", "Caller's own past health records.",
              {"limit": _i("Default 10.")}),
        _spec("my_profile", "Caller's own profile/account details.", {}),
        _spec("search_hospital_knowledge", "Search hospital policies/FAQs/guidelines (not patient records).",
              {"query": _s("Search query.", required=True)}),
        _spec("start_booking_flow", "Opens the in-chat booking wizard. Call for any booking intent, never book in prose.", {}),
        _spec("my_prescriptions", "Caller's own prescriptions, newest first.", {"limit": _i("Default 10.")}),
        _spec("my_latest_prescription", "Caller's single most recent prescription with full medicine details.", {}),
        _spec("explain_prescription", "Explains one of the caller's OWN prescriptions in plain language (dosage/timing/duration).",
              {"prescription_code": _s("e.g. 'RX-00006'. Empty = latest.")}),
        _spec("search_available_medicines", "Search the hospital pharmacy catalogue (name/category) -- read-only, for ANY patient.",
              {"query": _s("Medicine name or category to search.", required=True)}),
        _spec("lookup_general_medicine_info", "OPTIONAL supplementary cross-check against an external, non-hospital medicine-information source (e.g. an uploaded medicine not in our pharmacy). You may still answer from your own knowledge even if this finds nothing.",
              {"medicine_name": _s("Best-guess medicine name, e.g. from OCR text.", required=True)}),
        _spec("generate_my_health_report", "Opens the caller's full health report (vitals, trends, history) below the chat with Preview/PDF/HTML.", {}),
        _spec("generate_my_prescription_report", "Opens ONE of the caller's own prescriptions below the chat with Preview/PDF/HTML.",
              {"prescription_code": _s("e.g. 'RX-00006'. Empty = latest.")}),
    ]
    return dispatch, specs


# ==========================================================================
# DOCTOR TOOLS -- closed over the logged-in doctor's own doctor_id
# ==========================================================================
def build_doctor_tools(doctor: dict, signals: dict) -> tuple[Dispatch, Specs]:
    doctor_id = doctor["id"]

    def _own_patients() -> dict:
        appts = appointment_service.list_appointments(doctor_id=doctor_id)
        seen: dict[int, str] = {}
        for a in appts:
            seen.setdefault(a["patient_id"], a["patient_name"])
        return seen

    def appointments_on(date_text: str = "today") -> str:
        the_date = _parse_date(date_text)
        if the_date is None:
            return f"I couldn't understand the date '{date_text}'."
        rows = [a for a in appointment_service.list_appointments(doctor_id=doctor_id) if a["scheduled_date"] == the_date]
        if not rows:
            return f"No appointments on {the_date}."
        rows.sort(key=lambda a: a["start_time"])
        return "\n".join(_fmt_appt_line(a, show_patient=True, show_doctor=False) for a in rows)

    def appointments_between(start_date_text: str = "today", days: int = 7) -> str:
        start = _parse_date(start_date_text)
        if start is None:
            return f"I couldn't understand the date '{start_date_text}'."
        days = max(1, min(days, 31))
        end = start + timedelta(days=days - 1)
        rows = [
            a
            for a in appointment_service.list_appointments(doctor_id=doctor_id)
            if start <= a["scheduled_date"] <= end
        ]
        if not rows:
            return f"No appointments between {start} and {end}."
        rows.sort(key=lambda a: (a["scheduled_date"], a["start_time"]))
        return "\n".join(_fmt_appt_line(a, show_patient=True, show_doctor=False) for a in rows)

    def my_patients() -> str:
        seen = _own_patients()
        if not seen:
            return "You have no patients yet -- they'll appear here once they book with you."
        return "\n".join(f"- {name}" for name in sorted(seen.values()))

    def patient_summary(patient_name: str) -> str:
        seen = _own_patients()
        if not seen:
            return "You have no patients yet."
        needle = (patient_name or "").strip().lower()
        matches = [(pid, name) for pid, name in seen.items() if needle in name.lower()]
        if not matches:
            return f"'{patient_name}' isn't one of your patients."
        if len(matches) > 1:
            return "That matches more than one patient: " + ", ".join(n for _, n in matches) + ". Please be more specific."
        patient_id, name = matches[0]
        from ai.health_assistant import build_doctor_context

        return build_doctor_context(patient_id, name)

    def high_risk_patients() -> str:
        from machine_learning.risk_model import predict_risk_from_latest

        seen = _own_patients()
        flagged = []
        for pid, name in seen.items():
            try:
                risk = predict_risk_from_latest(pid)
            except Exception:
                risk = None
            if risk and risk["risk_level"] == "High":
                flagged.append(f"- {name}: High risk ({risk['risk_score']}/100) -- {', '.join(risk['top_factors']) or 'no single factor flagged'}")
        if not flagged:
            return "None of your patients are currently flagged High risk."
        return "\n".join(flagged)

    def my_schedule() -> str:
        slots = doctor_service.list_slots(doctor_id)
        if not slots:
            return "You have no weekly availability configured yet."
        return "\n".join(
            f"- {s['day_name']}: {s['start_time'].strftime('%I:%M %p')} - {s['end_time'].strftime('%I:%M %p')}"
            + ("" if s["is_active"] else " (inactive)")
            for s in slots
        )

    def doctor_analytics() -> str:
        dist = appointment_service.status_distribution(doctor_id=doctor_id)
        total = sum(d["count"] for d in dist)
        lines = [f"Total appointments: {total}"]
        for d in dist:
            lines.append(f"- {d['status']}: {d['count']}")
        return "\n".join(lines)

    def search_hospital_knowledge(query: str) -> str:
        from rag.rag_service import search_knowledge_base

        return search_knowledge_base(query)

    # ---- Milestone 3: pharmacy READ-ONLY + prescription tools (Sections 5, 14-15, 27) ----
    def search_medicines(query: str) -> str:
        """Doctor pharmacy access is explicitly READ-ONLY -- this tool can
        never create/update/delete a medicine, only look one up to decide
        what to prescribe."""
        rows = medicine_service.list_medicines(search=query, limit=15)
        if not rows:
            return f"No medicine matching '{query}' was found in the pharmacy catalogue."
        return "\n".join(
            f"- {m['name']} ({m['category']}, {m['dosage_form'] or '-'}, {m['strength'] or '-'}) -- "
            f"stock: {m['stock']}, ₹{m['price']:.2f}"
            for m in rows
        )

    def patient_prescriptions(patient_name: str) -> str:
        seen = _own_patients()
        needle = (patient_name or "").strip().lower()
        matches = [(pid, name) for pid, name in seen.items() if needle in name.lower()]
        if not matches:
            return f"'{patient_name}' isn't one of your patients."
        if len(matches) > 1:
            return "That matches more than one patient: " + ", ".join(n for _, n in matches) + ". Please be more specific."
        patient_id, name = matches[0]
        rows = [r for r in prescription_service.list_for_doctor(doctor_id) if r["patient_id"] == patient_id]
        if not rows:
            return f"{name} has no prescriptions from you on file yet."
        return "\n".join(_fmt_prescription_line(r) for r in rows)

    def start_prescription_flow(patient_name: str = "") -> str:
        """Signals the UI to render the in-chat Prescription Assistant
        widget (see ai/prescription_flow.py) -- the model NEVER writes a
        prescription to MySQL itself; it only opens the deterministic
        form, which requires the doctor's own 'Confirm & Save' click."""
        signals["start_prescription"] = True
        if patient_name and patient_name.strip():
            signals["start_prescription_patient_hint"] = patient_name.strip()
        return (
            "Opening the Prescription Assistant below the chat -- select the patient, add diagnosis and "
            "medicines there, preview it, and click Confirm & Save. Nothing is written to the record until "
            "you confirm."
        )

    def generate_patient_report(patient_name: str) -> str:
        seen = _own_patients()
        needle = (patient_name or "").strip().lower()
        matches = [(pid, name) for pid, name in seen.items() if needle in name.lower()]
        if not matches:
            return f"'{patient_name}' isn't one of your patients."
        if len(matches) > 1:
            return "That matches more than one patient: " + ", ".join(n for _, n in matches) + ". Please be more specific."
        patient_id, name = matches[0]
        signals["show_health_report_for"] = patient_id
        return f"{name}'s health report is ready below -- you can preview it, or download it as a PDF or HTML file."

    def lookup_general_medicine_info(medicine_name: str) -> str:
        """External, non-hospital medicine-information lookup (Milestone 4
        follow-up) -- separate from search_medicines, which only checks
        THIS hospital's own inventory. Supplementary cross-check for a
        medicine that isn't stocked here."""
        from services.medicine_info_service import lookup_medicine_info

        result = lookup_medicine_info(medicine_name)
        if not result or not result.found:
            return (
                f"No external record found for '{medicine_name}' either -- this doesn't mean the "
                f"medicine isn't real; answer from your own clinical knowledge as instructed."
            )
        return f"[{result.source}] {result.name}\n{result.summary}"

    dispatch: Dispatch = {
        "appointments_on": appointments_on,
        "appointments_between": appointments_between,
        "my_patients": my_patients,
        "patient_summary": patient_summary,
        "high_risk_patients": high_risk_patients,
        "my_schedule": my_schedule,
        "doctor_analytics": doctor_analytics,
        "search_hospital_knowledge": search_hospital_knowledge,
        "search_medicines": search_medicines,
        "lookup_general_medicine_info": lookup_general_medicine_info,
        "patient_prescriptions": patient_prescriptions,
        "start_prescription_flow": start_prescription_flow,
        "generate_patient_report": generate_patient_report,
    }
    specs: Specs = [
        _spec("appointments_on", "Caller's own appointments on one date.",
              {"date_text": _s("'today'/'tomorrow'/weekday/YYYY-MM-DD.")}),
        _spec("appointments_between", "Caller's own appointments over a date range -- prefer this over per-day calls.",
              {"start_date_text": _s("Start date, default 'today'."), "days": _i("Default 7.")}),
        _spec("my_patients", "Caller's own patient names.", {}),
        _spec("patient_summary", "Vitals/trend/risk for ONE of caller's OWN patients, by name.",
              {"patient_name": _s("Name (partial ok).", required=True)}),
        _spec("high_risk_patients", "Caller's own patients currently flagged High risk.", {}),
        _spec("my_schedule", "Caller's own weekly availability slots.", {}),
        _spec("doctor_analytics", "Caller's appointment status breakdown.", {}),
        _spec("search_hospital_knowledge", "Search hospital policies/FAQs/guidelines/manuals (not patient records).",
              {"query": _s("Search query.", required=True)}),
        _spec("search_medicines", "READ-ONLY pharmacy lookup -- search medicines by name/category to check stock before prescribing.",
              {"query": _s("Medicine name or category.", required=True)}),
        _spec("lookup_general_medicine_info", "OPTIONAL supplementary cross-check against an external, non-hospital medicine-information source (e.g. an uploaded medicine not in our pharmacy). You may still answer from your own knowledge even if this finds nothing.",
              {"medicine_name": _s("Best-guess medicine name, e.g. from OCR text.", required=True)}),
        _spec("patient_prescriptions", "Prescriptions the caller has issued to ONE of their own patients, by name.",
              {"patient_name": _s("Name (partial ok).", required=True)}),
        _spec("start_prescription_flow", "Opens the in-chat Prescription Assistant. Call for ANY create/write-a-prescription intent -- never draft one in prose.",
              {"patient_name": _s("Optional patient name to pre-fill the search box.")}),
        _spec("generate_patient_report", "Opens ONE of caller's own patient's full health report below the chat with Preview/PDF/HTML.",
              {"patient_name": _s("Name (partial ok).", required=True)}),
    ]
    return dispatch, specs


# ==========================================================================
# ADMIN TOOLS -- aggregate/reporting only, mirrors the Admin dashboard tabs
# ==========================================================================
def build_admin_tools(signals: dict) -> tuple[Dispatch, Specs]:
    def hospital_stats() -> str:
        from database.db import get_session
        from database.models import Appointment, Doctor, Role, User

        with get_session() as session:
            total_patients = session.query(User).filter(User.role == Role.PATIENT.value).count()
            total_doctors = session.query(Doctor).count()
            total_appointments = session.query(Appointment).count()
            active_users = session.query(User).filter(User.is_active.is_(True)).count()
        return (
            f"Total patients: {total_patients}\n"
            f"Total doctors: {total_doctors}\n"
            f"Total appointments: {total_appointments}\n"
            f"Active user accounts: {active_users}"
        )

    def appointments_today() -> str:
        rows = [a for a in appointment_service.list_appointments() if a["scheduled_date"] == date.today()]
        if not rows:
            return "No appointments scheduled today."
        return f"{len(rows)} appointment(s) today:\n" + "\n".join(
            _fmt_appt_line(a, show_patient=True) for a in rows[:25]
        )

    def pending_appointments() -> str:
        rows = appointment_service.list_appointments(status="pending")
        return f"{len(rows)} pending appointment(s)." if rows else "No pending appointments."

    def cancelled_appointments() -> str:
        rows = appointment_service.list_appointments(status="cancelled")
        return f"{len(rows)} cancelled appointment(s)." if rows else "No cancelled appointments."

    def completed_appointments() -> str:
        rows = appointment_service.list_appointments(status="completed")
        return f"{len(rows)} completed appointment(s)." if rows else "No completed appointments yet."

    def most_popular_specialty() -> str:
        rows = appointment_service.specialty_breakdown()
        if not rows:
            return "No appointment data yet to determine a popular specialty."
        rows.sort(key=lambda r: r["count"], reverse=True)
        top = rows[0]
        rest = ", ".join(f"{r['specialty']} ({r['count']})" for r in rows[1:6])
        return f"Most popular specialty: {top['specialty']} with {top['count']} appointment(s)." + (
            f" Others: {rest}." if rest else ""
        )

    def top_doctors(limit: int = 5) -> str:
        rows = appointment_service.doctor_performance(limit=max(1, min(limit, 20)))
        if not rows:
            return "No completed appointments yet to rank doctors by."
        return "\n".join(f"- {r['doctor_name']}: {r['completed']} completed appointment(s)" for r in rows)

    def revenue_analytics(limit: int = 10) -> str:
        perf = {r["doctor_name"]: r["completed"] for r in appointment_service.doctor_performance(limit=200)}
        doctors = doctor_service.list_doctors()
        rows = []
        for d in doctors:
            completed = perf.get(d["full_name"], 0)
            fee = d.get("consultation_fee") or 0
            if completed:
                rows.append((d["full_name"], completed, fee, completed * fee))
        if not rows:
            return "No completed appointments with fee data yet -- revenue can't be estimated."
        rows.sort(key=lambda r: r[3], reverse=True)
        rows = rows[: max(1, min(limit, 20))]
        total = sum(r[3] for r in rows)
        lines = [f"- Dr. {n}: {c} completed x ₹{f:.0f} = ₹{rev:,.0f}" for n, c, f, rev in rows]
        return "Estimated revenue (completed appointments x consultation fee):\n" + "\n".join(lines) + f"\nTotal (shown doctors): ₹{total:,.0f}"

    def list_all_doctors(specialty: str = "", only_active: bool = False) -> str:
        spec_id = _resolve_specialty_id(specialty) if specialty else None
        rows = doctor_service.list_doctors(specialty_id=spec_id, only_active=only_active)
        if not rows:
            return _no_results("doctors")
        return "\n".join(_fmt_doctor_line(d) for d in rows)

    def doctors_available_today() -> str:
        doctors = doctor_service.list_doctors(only_active=True)
        today = date.today()
        lines = []
        for d in doctors:
            slots = appointment_service.available_slots(d["id"], today)
            if slots:
                lines.append(f"- Dr. {d['full_name']} ({d['specialty_name']}): {len(slots)} open slot(s)")
        if not lines:
            return "No doctors currently have open slots today."
        return "\n".join(lines)

    def search_hospital_knowledge(query: str) -> str:
        from rag.rag_service import search_knowledge_base

        return search_knowledge_base(query)

    # ---- Milestone 3: pharmacy CRUD tools (Sections 7, 16, 29) ----
    # NOTE: this admin tool builder deliberately has NO tool that can read
    # an individual patient's prescription/report content -- that's the
    # Section 30 privacy rule enforced structurally (no such function
    # exists here), not just by prompt instruction.
    def pharmacy_statistics() -> str:
        s = medicine_service.stock_summary()
        return (
            f"Total medicines: {s['total_medicines']}\n"
            f"Total stock units: {s['total_stock_units']}\n"
            f"Low-stock items: {s['low_stock_count']}\n"
            f"Out-of-stock items: {s['out_of_stock_count']}\n"
            f"Expiring within 60 days: {s['expiring_soon_count']}\n"
            f"Categories: {s['categories']}"
        )

    def list_medicines_tool(category: str = "", limit: int = 20) -> str:
        rows = medicine_service.list_medicines(category=category or None, active_only=False, limit=max(1, min(limit, 100)))
        if not rows:
            return _no_results("medicines")
        return "\n".join(
            f"- #{m['id']} {m['name']} ({m['category']}) -- stock {m['stock']}, ₹{m['price']:.2f}, "
            f"{'active' if m['is_active'] else 'inactive'}"
            for m in rows
        )

    def search_medicine_tool(query: str) -> str:
        rows = medicine_service.list_medicines(search=query, active_only=False, limit=15)
        if not rows:
            return f"No medicine matching '{query}' found."
        return "\n".join(
            f"- #{m['id']} {m['name']} ({m['category']}) -- stock {m['stock']}, ₹{m['price']:.2f}, "
            f"{'active' if m['is_active'] else 'inactive'}"
            for m in rows
        )

    def low_stock_medicines_tool() -> str:
        rows = medicine_service.low_stock_medicines()
        if not rows:
            return "No medicines are currently low on stock."
        return "\n".join(f"- {m['name']}: {m['stock']} left (threshold {m['low_stock_threshold']})" for m in rows[:25])

    def expiring_medicines_tool(within_days: int = 60) -> str:
        rows = medicine_service.expiring_soon_medicines(within_days=max(1, min(within_days, 365)))
        if not rows:
            return f"No medicines are expiring within the next {within_days} days."
        from datetime import date as _date
        today = _date.today()
        return "\n".join(
            f"- {m['name']}: expires {m['expiry_date']}"
            + (" (ALREADY EXPIRED)" if m["expiry_date"] and m["expiry_date"] < today else "")
            for m in rows[:25]
        )

    def create_medicine_tool(
        name: str, category: str = "", strength: str = "", dosage_form: str = "",
        price: str = "0", stock: int = 0, manufacturer: str = "",
    ) -> str:
        try:
            price_val = float(str(price).strip() or 0)
        except ValueError:
            price_val = 0.0
        result = medicine_service.create_medicine(
            name=name, category=category, strength=strength, dosage_form=dosage_form,
            price=price_val, stock=stock, manufacturer=manufacturer,
        )
        return result.message

    def update_medicine_stock_tool(medicine_name: str, new_stock: int) -> str:
        matches = medicine_service.list_medicines(search=medicine_name, active_only=False, limit=5)
        if not matches:
            return f"No medicine matching '{medicine_name}' found."
        if len(matches) > 1:
            return "That matches more than one medicine: " + ", ".join(m["name"] for m in matches) + ". Please be more specific."
        result = medicine_service.update_stock(matches[0]["id"], int(new_stock))
        return result.message

    def deactivate_medicine_tool(medicine_name: str, confirm: bool = False) -> str:
        matches = medicine_service.list_medicines(search=medicine_name, active_only=True, limit=5)
        if not matches:
            return f"No ACTIVE medicine matching '{medicine_name}' found (it may already be deactivated)."
        if len(matches) > 1:
            return "That matches more than one medicine: " + ", ".join(m["name"] for m in matches) + ". Please be more specific."
        if not confirm:
            return (
                f"About to deactivate '{matches[0]['name']}' -- it will no longer appear in Browse Pharmacy or the "
                f"doctor's prescribing list. Ask the admin to explicitly confirm, then call this again with confirm=true."
            )
        result = medicine_service.delete_medicine(matches[0]["id"])
        return result.message

    dispatch: Dispatch = {
        "hospital_stats": hospital_stats,
        "appointments_today": appointments_today,
        "pending_appointments": pending_appointments,
        "cancelled_appointments": cancelled_appointments,
        "completed_appointments": completed_appointments,
        "most_popular_specialty": most_popular_specialty,
        "top_doctors": top_doctors,
        "revenue_analytics": revenue_analytics,
        "list_all_doctors": list_all_doctors,
        "doctors_available_today": doctors_available_today,
        "search_hospital_knowledge": search_hospital_knowledge,
        "pharmacy_statistics": pharmacy_statistics,
        "list_medicines_tool": list_medicines_tool,
        "search_medicine_tool": search_medicine_tool,
        "low_stock_medicines_tool": low_stock_medicines_tool,
        "expiring_medicines_tool": expiring_medicines_tool,
        "create_medicine_tool": create_medicine_tool,
        "update_medicine_stock_tool": update_medicine_stock_tool,
        "deactivate_medicine_tool": deactivate_medicine_tool,
    }
    specs: Specs = [
        _spec("hospital_stats", "System-wide counts: patients, doctors, appointments, active accounts.", {}),
        _spec("appointments_today", "All appointments today, hospital-wide.", {}),
        _spec("pending_appointments", "Count of pending appointments.", {}),
        _spec("cancelled_appointments", "Count of cancelled appointments.", {}),
        _spec("completed_appointments", "Count of completed appointments.", {}),
        _spec("most_popular_specialty", "Specialty with the most booked appointments.", {}),
        _spec("top_doctors", "Doctors ranked by completed appointments.", {"limit": _i("Default 5.")}),
        _spec("revenue_analytics", "Est. revenue per doctor (completed x fee).", {"limit": _i("Default 10.")}),
        _spec("list_all_doctors", "Doctor directory: specialty, experience, fee, status.",
              {"specialty": _s("Optional filter."), "only_active": _b("Default false.")}),
        _spec("doctors_available_today", "Doctors with open slots today, hospital-wide.", {}),
        _spec("search_hospital_knowledge", "Search hospital policies/FAQs/guidelines.",
              {"query": _s("The question to search for.", required=True)}),
        _spec("pharmacy_statistics", "Hospital-wide pharmacy summary: totals, low-stock, expiring, categories.", {}),
        _spec("list_medicines_tool", "Browse the medicine catalogue (incl. inactive).",
              {"category": _s("Optional category filter."), "limit": _i("Default 20.")}),
        _spec("search_medicine_tool", "Search medicines by name/category (incl. inactive, with IDs).",
              {"query": _s("Search text.", required=True)}),
        _spec("low_stock_medicines_tool", "Medicines at or below their low-stock threshold.", {}),
        _spec("expiring_medicines_tool", "Medicines expiring within N days (default 60).",
              {"within_days": _i("Default 60.")}),
        _spec("create_medicine_tool", "Adds a NEW medicine to the pharmacy catalogue.",
              {"name": _s("Medicine name.", required=True), "category": _s("Category, e.g. 'Analgesic'."),
               "strength": _s("e.g. '500 mg'."), "dosage_form": _s("e.g. 'Tablet'."),
               "price": _s("Price in rupees, as a number-string, e.g. '25.0'."),
               "stock": _i("Initial stock. Default 0."), "manufacturer": _s("Optional manufacturer.")}),
        _spec("update_medicine_stock_tool", "Sets a medicine's stock to an exact new value.",
              {"medicine_name": _s("Medicine name (partial ok).", required=True),
               "new_stock": _i("New stock quantity.", required=True)}),
        _spec("deactivate_medicine_tool",
              "Deactivates/removes a medicine. MUST be called once WITHOUT confirm to preview, then again "
              "with confirm=true only after the admin explicitly says yes.",
              {"medicine_name": _s("Medicine name (partial ok).", required=True),
               "confirm": _b("Only pass true after the admin has explicitly confirmed. Default false.")}),
    ]
    return dispatch, specs


# ==========================================================================
# JSON-schema spec builders (Groq / OpenAI function-calling format)
# ==========================================================================
def _s(description: str, required: bool = False) -> dict:
    return {"type": "string", "description": description, "_required": required}


def _i(description: str, required: bool = False) -> dict:
    # Declared as a STRING, not a JSON integer -- for the same reason as
    # _b() above: Groq's tool-calling schema validation is strict, and
    # Llama models on Groq frequently emit numbers as quoted strings
    # (e.g. {"limit": "10"}), which then fails a declared `"type": "integer"`
    # schema server-side with a hard 400 ("tool_use_failed: expected
    # integer, but got string"). ai/agent.py coerces numeric strings back
    # to a real int before calling the Python function.
    return {"type": "string", "description": f"{description} A whole number, as a string.", "_required": required}


def _b(description: str, required: bool = False) -> dict:
    # Declared as a STRING, not a JSON boolean. Groq's tool-calling schema
    # validation is strict, and Llama models on Groq frequently emit
    # booleans as the *string* "true"/"false" -- which then fails a
    # declared `"type": "boolean"` schema server-side with a hard 400
    # ("tool_use_failed: expected boolean, but got string"), before our
    # code ever sees the request. Declaring it as a string sidesteps that
    # mismatch entirely; ai/agent.py coerces "true"/"false" back to a real
    # bool before calling the Python function.
    return {
        "type": "string",
        "enum": ["true", "false"],
        "description": f"{description} Pass exactly the string \"true\" or \"false\".",
        "_required": required,
    }


def _spec(name: str, description: str, params: dict) -> dict:
    properties = {}
    required = []
    for key, val in params.items():
        req = val.pop("_required", False)
        properties[key] = val
        if req:
            required.append(key)
    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return {"type": "function", "function": {"name": name, "description": description, "parameters": schema}}