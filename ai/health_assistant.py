"""
ai/health_assistant.py
-------------------------
Grounds the two chat assistants in real data before calling Groq:
  - build_patient_context() summarizes the logged-in patient's own
    vitals history, trend direction, and upcoming appointments.
  - build_doctor_context() summarizes a specific patient (chosen by
    the doctor in the Patient Records tab) plus the ML risk score.

Neither function ever includes another patient's data -- context is
always scoped to exactly the patient_id passed in, mirroring the same
access-control boundaries enforced elsewhere in the app.
"""

from __future__ import annotations

from datetime import date

from ai.groq_client import get_chat_reply
from ai.prompts import DOCTOR_SYSTEM_PROMPT, PATIENT_SYSTEM_PROMPT
from services import appointment_service, health_record_service
from services.health_record_service import VITAL_FIELDS


def _age_from_dob(dob) -> "int | None":
    if not dob:
        return None
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _life_stage(age: "int | None") -> str:
    if age is None:
        return "unknown"
    if age < 13:
        return "child"
    if age < 18:
        return "teen"
    if age >= 65:
        return "senior"
    return "adult"


def _trend_note(field: str, records: list[dict]) -> str:
    values = [r[field] for r in records if r.get(field) is not None]
    if len(values) < 2:
        return "not enough readings yet"
    change = values[-1] - values[0]
    if abs(change) < 1e-6:
        return f"stable around {values[-1]}"
    direction = "up" if change > 0 else "down"
    return f"trending {direction} ({values[0]} -> {values[-1]})"


def build_patient_context(user: dict) -> str:
    records = health_record_service.list_for_patient(user["id"])
    records_asc = list(reversed(records))  # oldest -> newest for trend direction

    age = _age_from_dob(user.get("dob"))
    lines = [
        f"Patient: {user['full_name']}, gender: {user.get('gender') or 'unspecified'}, "
        f"age: {age if age is not None else 'unspecified'} ({_life_stage(age)}).",
    ]

    if records:
        latest = records[0]
        lines.append(
            f"Latest reading ({latest['recorded_at'].strftime('%d %b %Y') if latest['recorded_at'] else 'unknown date'}): "
            f"Heart Rate {latest['heart_rate']} bpm, BP {latest['blood_pressure']}, "
            f"SpO2 {latest['pulse_oximetry']}%, Ejection Fraction {latest['ejection_fraction']}%, "
            f"Troponin {latest['troponin']}, Cardiac Output {latest['cardiac_output']}, "
            f"Diagnosis noted: {latest['diagnosis'] or 'none recorded'}."
        )
        for field in ("heart_rate", "pulse_oximetry", "ejection_fraction", "troponin"):
            lines.append(f"{field.replace('_', ' ').title()} trend: {_trend_note(field, records_asc)}.")
    else:
        lines.append("No health records have been saved for this patient yet.")

    upcoming = [
        a for a in appointment_service.list_appointments(patient_id=user["id"], upcoming_only=True)
        if a["status"] in ("pending", "confirmed")
    ]
    if upcoming:
        nxt = upcoming[0]
        lines.append(
            f"Next appointment: Dr. {nxt['doctor_name']} ({nxt['specialty_name']}) on "
            f"{nxt['scheduled_date']} at {nxt['start_time'].strftime('%I:%M %p')}, status {nxt['status']}."
        )
    else:
        lines.append("No upcoming appointments booked.")

    return "\n".join(lines)


def build_doctor_context(patient_id: "int | None", patient_name: "str | None" = None) -> str:
    if patient_id is None:
        return "The doctor has not selected a specific patient -- answer generally or ask them to pick one from Patient Records."

    records = health_record_service.list_for_patient(patient_id)
    records_asc = list(reversed(records))
    lines = [f"Patient under discussion: {patient_name or f'#{patient_id}'}."]

    if records:
        latest = records[0]
        lines.append(
            f"Latest reading: HR {latest['heart_rate']} bpm, BP {latest['blood_pressure']}, "
            f"SpO2 {latest['pulse_oximetry']}%, EF {latest['ejection_fraction']}%, "
            f"Troponin {latest['troponin']}, Cardiac Output {latest['cardiac_output']}, "
            f"prior diagnosis: {latest['diagnosis'] or 'none recorded'}, notes: {latest['notes'] or 'none'}."
        )
        for field in VITAL_FIELDS:
            if field == "blood_pressure":
                continue
            lines.append(f"{field.replace('_', ' ').title()} trend: {_trend_note(field, records_asc)}.")
    else:
        lines.append("No health records on file for this patient yet.")

    try:
        from machine_learning.risk_model import predict_risk_from_latest

        risk = predict_risk_from_latest(patient_id)
        if risk:
            lines.append(
                f"ML risk-screening output: {risk['risk_level']} risk ({risk['risk_score']}/100). "
                f"Top contributing factors: {', '.join(risk['top_factors']) or 'none flagged'}."
            )
    except Exception:
        pass  # risk model is best-effort context, never block the chat on it

    return "\n".join(lines)


def _trim_history(history: list[dict], max_messages: int) -> list[dict]:
    return history[-max_messages:] if len(history) > max_messages else history


def get_patient_reply(user: dict, message: str, history: list[dict]) -> str:
    from config.settings import AI_CONFIG

    context = build_patient_context(user)
    messages = [
        {"role": "system", "content": PATIENT_SYSTEM_PROMPT},
        {"role": "system", "content": f"CONTEXT:\n{context}"},
        *_trim_history(history, AI_CONFIG.max_history_messages),
        {"role": "user", "content": message},
    ]
    return get_chat_reply(messages)


def get_doctor_reply(
    message: str, history: list[dict], patient_id: "int | None", patient_name: "str | None"
) -> str:
    from config.settings import AI_CONFIG

    context = build_doctor_context(patient_id, patient_name)
    messages = [
        {"role": "system", "content": DOCTOR_SYSTEM_PROMPT},
        {"role": "system", "content": f"CONTEXT:\n{context}"},
        *_trim_history(history, AI_CONFIG.max_history_messages),
        {"role": "user", "content": message},
    ]
    return get_chat_reply(messages)
