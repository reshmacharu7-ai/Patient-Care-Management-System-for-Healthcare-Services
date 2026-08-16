"""
dashboard/doctor.py
---------------------
Phase 2 + Phase 3 doctor dashboard: appointment approvals, patient
records (strictly scoped to this doctor's own patients) with ML risk
screening and PDF report export, doctor-level analytics, availability
management, profile settings, and the Doctor Insight AI assistant.
"""

from __future__ import annotations

from datetime import time

import pandas as pd
import streamlit as st

from dashboard.common import render_dashboard_header, render_sidebar
from database.db import get_session
from database.models import Appointment, Doctor
from graphs.analytics_charts import (
    appointments_per_day_chart,
    doctor_performance_chart,
    most_prescribed_medicines_chart,
    prescriptions_per_day_chart,
    status_distribution_chart,
)
from graphs.health_charts import vitals_trend_chart
from services import appointment_service, chat_service, doctor_service, health_record_service
from services import medicine_service, prescription_service
from services.doctor_service import WEEKDAY_NAMES
from services.health_record_service import VITAL_FIELDS
from services.patient_service import update_own_profile
from services.prescription_pdf_service import generate_prescription_pdf
from services.prescription_service import MedicationLine
from utils.calendar_ui import render_calendar
from utils.session import current_user
from utils.ui import render_chat_history, render_chat_welcome, render_quick_actions, render_risk_card, render_typing_indicator

STATUS_BADGE = {
    "pending": "🟡 Pending",
    "confirmed": "🔵 Confirmed",
    "completed": "🟢 Completed",
    "cancelled": "🔴 Cancelled",
}


def render_doctor_dashboard() -> None:
    user = current_user()
    active_nav = render_sidebar()

    render_dashboard_header(
        f"Welcome, Dr. {user['full_name'].split()[-1]} 👋",
        "Here's your IPCMS+ practice overview.",
    )

    doctor = doctor_service.get_doctor_by_user_id(user["id"])
    if not doctor:
        st.warning(
            "Your doctor profile hasn't been fully set up by the administrator yet "
            "(specialty, fee, bio). Appointment features will activate once it is."
        )
        return

    router = {
        "Dashboard": lambda: _overview(doctor),
        "Appointments": lambda: _appointments_tab(doctor),
        "Prescription": lambda: _prescription_tab(doctor),
        "Patient Records": lambda: _patient_records_tab(doctor),
        "Analytics": lambda: _analytics_tab(doctor),
        "Doctor Insight AI": lambda: _doctor_ai_tab(user, doctor),
        "Settings": lambda: _settings_tab(user, doctor),
    }
    router.get(active_nav, lambda: _overview(doctor))()


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
def _overview(doctor: dict) -> None:
    with get_session() as session:
        d = session.query(Doctor).filter(Doctor.id == doctor["id"]).first()
        total = session.query(Appointment).filter(Appointment.doctor_id == d.id).count()
        upcoming = (
            session.query(Appointment)
            .filter(Appointment.doctor_id == d.id, Appointment.status == "confirmed")
            .count()
        )
        completed = (
            session.query(Appointment)
            .filter(Appointment.doctor_id == d.id, Appointment.status == "completed")
            .count()
        )
        unique_patients = (
            session.query(Appointment.patient_id)
            .filter(Appointment.doctor_id == d.id)
            .distinct()
            .count()
        )

    c1, c2, c3, c4 = st.columns(4)
    for col, (label, value) in zip(
        (c1, c2, c3, c4),
        [
            ("Total Appointments", total),
            ("Upcoming", upcoming),
            ("Completed", completed),
            ("Unique Patients", unique_patients),
        ],
    ):
        with col:
            st.markdown(
                f"""<div class="glass-card stat-card">
                    <div class="stat-value">{value}</div>
                    <div class="stat-label">{label}</div>
                </div>""",
                unsafe_allow_html=True,
            )

    st.write("")
    with st.container(border=True):
        st.markdown("##### 📅 Today's / Upcoming Appointments")
        rows = [
            a for a in appointment_service.list_appointments(doctor_id=doctor["id"], upcoming_only=True)
            if a["status"] in ("pending", "confirmed")
        ][:8]
        if rows:
            df = pd.DataFrame(
                [
                    {
                        "Date": r["scheduled_date"],
                        "Time": r["start_time"].strftime("%I:%M %p"),
                        "Patient": r["patient_name"],
                        "Status": STATUS_BADGE.get(r["status"], r["status"]),
                    }
                    for r in rows
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.caption("No upcoming appointments.")


# --------------------------------------------------------------------------
# Appointments
# --------------------------------------------------------------------------
def _appointments_tab(doctor: dict) -> None:
    tab_list, tab_calendar = st.tabs(["📋 Appointments", "📆 Calendar"])

    with tab_calendar:
        rows = appointment_service.list_appointments(doctor_id=doctor["id"])
        events = [
            {
                "date": a["scheduled_date"],
                "time": a["start_time"],
                "title": a["patient_name"],
                "subtitle": a["reason"] or "",
                "status": a["status"],
                "id": a["id"],
            }
            for a in rows
        ]
        render_calendar(events, key_prefix="doctor_appt")

    with tab_list:
        _appointments_list(doctor)


def _appointments_list(doctor: dict) -> None:
    status_filter = st.selectbox(
        "Filter by status", ["All", "pending", "confirmed", "completed", "cancelled"],
        key="doctor_appt_status_filter",
    )
    status = None if status_filter == "All" else status_filter
    rows = appointment_service.list_appointments(doctor_id=doctor["id"], status=status)
    st.caption(f"{len(rows)} appointment(s)")

    for a in rows:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            with c1:
                st.markdown(
                    f"**{a['patient_name']}**  \n"
                    f"📅 {a['scheduled_date']} at {a['start_time'].strftime('%I:%M %p')}"
                    + (f"  \n💬 {a['reason']}" if a["reason"] else "")
                )
            with c2:
                st.markdown(f"**{STATUS_BADGE.get(a['status'], a['status'])}**")

            bc1, bc2, bc3 = st.columns(3)
            with bc1:
                if a["status"] == "pending":
                    if st.button("Approve", key=f"appr_{a['id']}", use_container_width=True):
                        appointment_service.confirm_appointment(a["id"])
                        st.rerun()
            with bc2:
                if a["status"] == "confirmed":
                    if st.button("Mark Completed", key=f"comp_{a['id']}", use_container_width=True):
                        appointment_service.complete_appointment(a["id"])
                        st.rerun()
            with bc3:
                if a["status"] in ("pending", "confirmed"):
                    if st.button("Reject / Cancel", key=f"rej_{a['id']}", use_container_width=True):
                        appointment_service.cancel_appointment(a["id"])
                        st.rerun()


# --------------------------------------------------------------------------
# Prescription (Feature 1: e-Prescription system)
# --------------------------------------------------------------------------
TIMING_OPTIONS = ["Morning", "Afternoon", "Night", "Before Food", "After Food", "After Dinner", "Before Sleep"]


def _prescription_tab(doctor: dict) -> None:
    tab_new, tab_latest = st.tabs(["➕ New Prescription", "🕘 Latest Prescriptions"])
    with tab_new:
        _new_prescription(doctor)
    with tab_latest:
        _latest_prescriptions(doctor)


def _new_prescription(doctor: dict) -> None:
    from services import patient_service

    with st.container(border=True):
        st.markdown("##### 🧑‍⚕️ Patient")
        search = st.text_input("Search patient by name or email", key="doc_rx_patient_search")
        patients = patient_service.list_patients(search=search, only_active=True)
        if not patients:
            st.warning("No matching patients found. Try a different search.")
            return
        labels = [f"{p['full_name']} ({p['email']})" for p in patients]
        choice = st.selectbox("Patient", labels, key="doc_rx_patient_select")
        patient = patients[labels.index(choice)]

        diagnosis = st.text_input("Diagnosis", key="doc_rx_diagnosis", placeholder="e.g. Hypertension with hyperlipidemia")

    st.write("")
    with st.container(border=True):
        st.markdown("##### 💊 Add Medication")
        med_search = st.text_input("Search medicine", key="doc_rx_med_search", placeholder="e.g. Amoxicillin")
        meds = medicine_service.list_medicines(search=med_search, limit=200)
        if not meds:
            st.info("No medicines match that search.")
        else:
            med_labels = [f"{m['name']} — {m['dosage_form'] or ''} ({m['category']})" for m in meds]
            med_choice = st.selectbox("Medicine", med_labels, key="doc_rx_med_choice")
            selected_med = meds[med_labels.index(med_choice)]

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                dosage = st.text_input("Dosage", value="1 tablet", key="doc_rx_dosage")
            with c2:
                frequency = st.text_input("Frequency", value="Twice a day", key="doc_rx_frequency")
            with c3:
                duration = st.text_input("Duration", value="7 days", key="doc_rx_duration")
            with c4:
                quantity = st.number_input("Quantity", min_value=0, value=14, key="doc_rx_quantity")

            timing = st.multiselect("Timing", TIMING_OPTIONS, default=["After Food"], key="doc_rx_timing")
            instructions = st.text_input("Instructions", key="doc_rx_instructions", placeholder="e.g. Take with a full glass of water")

            if st.button("➕ Add Medication", key="doc_rx_add_med", use_container_width=True):
                staged = st.session_state.setdefault("doc_rx_staged_meds", [])
                staged.append({
                    "medicine_id": selected_med["id"],
                    "medicine_name": selected_med["name"],
                    "dosage": dosage,
                    "frequency": frequency,
                    "duration": duration,
                    "quantity": int(quantity),
                    "timing": timing,
                    "instructions": instructions,
                })
                st.rerun()

    staged = st.session_state.get("doc_rx_staged_meds", [])
    if staged:
        st.write("")
        with st.container(border=True):
            st.markdown(f"##### 📝 Medications in this Prescription ({len(staged)})")
            for i, m in enumerate(staged):
                rc1, rc2 = st.columns([6, 1])
                with rc1:
                    st.write(
                        f"**{m['medicine_name']}** — {m['dosage']}, {m['frequency']}, {m['duration']}, "
                        f"Qty {m['quantity']}, {', '.join(m['timing']) or '—'}"
                        + (f" · _{m['instructions']}_" if m["instructions"] else "")
                    )
                with rc2:
                    if st.button("🗑️", key=f"doc_rx_rm_{i}", use_container_width=True):
                        staged.pop(i)
                        st.rerun()

    st.write("")
    with st.container(border=True):
        st.markdown("##### 🗒️ Advice & Notes")
        advice = st.text_area("Advice for the patient", key="doc_rx_advice", placeholder="e.g. Low-salt diet. Walk 30 minutes daily.")
        doctor_notes = st.text_area("Doctor's Notes (internal)", key="doc_rx_notes")
        valid_days = st.number_input("Valid for (days)", min_value=1, max_value=365, value=30, key="doc_rx_valid_days")

        if st.button("✅ Issue Prescription", key="doc_rx_issue", use_container_width=True, type="primary"):
            if not staged:
                st.error("Add at least one medication before issuing the prescription.")
            else:
                lines = [
                    MedicationLine(
                        medicine_id=m["medicine_id"], medicine_name=m["medicine_name"],
                        dosage=m["dosage"], frequency=m["frequency"], duration=m["duration"],
                        quantity=m["quantity"], timing=m["timing"], instructions=m["instructions"],
                    )
                    for m in staged
                ]
                result = prescription_service.issue_prescription(
                    doctor_id=doctor["id"], patient_id=patient["id"],
                    diagnosis=diagnosis, advice=advice, doctor_notes=doctor_notes,
                    medications=lines, valid_days=int(valid_days),
                )
                if result.success:
                    st.success(f"✅ {result.message}")
                    st.session_state["doc_rx_staged_meds"] = []
                    st.balloons()
                else:
                    st.error(result.message)


def _latest_prescriptions(doctor: dict) -> None:
    search = st.text_input("Search by patient, code, or diagnosis", key="doc_rx_search")
    rows = prescription_service.list_for_doctor(doctor["id"], search=search)
    st.caption(f"{len(rows)} prescription(s)")

    status_colors = {"active": "🟢", "expired": "⚪", "cancelled": "🔴"}

    for rx in rows:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1.4])
            with c1:
                st.markdown(
                    f"**{rx['patient_name']}** · 🧾 {rx['code']}  \n"
                    f"📅 {rx['issued_at'].strftime('%d %b %Y') if rx['issued_at'] else '—'} "
                    f"· valid till {rx['valid_until'].strftime('%d %b %Y') if rx['valid_until'] else '—'}"
                    + (f"  \n*{rx['diagnosis']}*" if rx["diagnosis"] else "")
                )
            with c2:
                st.markdown(f"{status_colors.get(rx['status'], '⚪')} {rx['status'].title()}")
                try:
                    pdf_bytes = generate_prescription_pdf(rx)
                    st.download_button(
                        "⬇️ PDF", data=pdf_bytes, file_name=f"{rx['code']}.pdf",
                        mime="application/pdf", use_container_width=True, key=f"doc_rx_pdf_{rx['id']}",
                    )
                except Exception as exc:
                    st.caption(f"PDF unavailable ({exc}).")
                if st.button("👁️ HTML", key=f"doc_rx_html_{rx['id']}", use_container_width=True):
                    st.session_state[f"doc_rx_show_html_{rx['id']}"] = not st.session_state.get(f"doc_rx_show_html_{rx['id']}", False)

            if st.session_state.get(f"doc_rx_show_html_{rx['id']}"):
                from services.prescription_pdf_service import generate_prescription_html
                from utils.report_renderer import render_preview

                render_preview(generate_prescription_html(rx), height=560)

            with st.expander("Open / Edit"):
                for item in rx["items"]:
                    st.write(
                        f"**{item['medicine_name']}** — {item.get('dosage') or '-'}, "
                        f"{item.get('frequency') or '-'}, {item.get('duration') or '-'}, "
                        f"Qty {item.get('quantity') or '-'}, {item.get('timing') or '-'}"
                    )
                with st.form(key=f"doc_rx_edit_{rx['id']}"):
                    new_diag = st.text_input("Diagnosis", value=rx["diagnosis"] or "")
                    new_advice = st.text_area("Advice", value=rx["advice"] or "")
                    new_notes = st.text_area("Doctor's Notes", value=rx["doctor_notes"] or "")
                    ec1, ec2 = st.columns(2)
                    with ec1:
                        if st.form_submit_button("💾 Save Changes", use_container_width=True):
                            prescription_service.update_details(rx["id"], diagnosis=new_diag, advice=new_advice, doctor_notes=new_notes)
                            st.success("Prescription updated.")
                            st.rerun()
                    with ec2:
                        if rx["status"] == "active" and st.form_submit_button("🚫 Cancel Prescription", use_container_width=True):
                            prescription_service.update_status(rx["id"], "cancelled")
                            st.rerun()


# --------------------------------------------------------------------------
# Patient Records (scoped to this doctor's own patients only)
# --------------------------------------------------------------------------
def _patient_records_tab(doctor: dict) -> None:
    appts = appointment_service.list_appointments(doctor_id=doctor["id"])
    seen = {}
    for a in appts:
        seen.setdefault(a["patient_id"], a["patient_name"])

    if not seen:
        st.info("You'll see your patients here once they book an appointment with you.")
        return

    search = st.text_input("Search your patients", key="doctor_patient_search")
    options = [(pid, name) for pid, name in seen.items() if search.lower() in name.lower()] if search else list(seen.items())
    options.sort(key=lambda x: x[1])

    labels = [name for _, name in options]
    choice = st.selectbox("Select a patient", labels, key="doctor_patient_select")
    patient_id = options[labels.index(choice)][0] if labels else None

    if not patient_id:
        st.caption("No matching patients.")
        return

    with st.container(border=True):
        st.markdown(f"##### 🗂️ Add Health Record — {choice}")
        with st.form("doctor_add_health_record"):
            c1, c2, c3 = st.columns(3)
            with c1:
                heart_rate = st.number_input("Heart Rate (bpm)", min_value=0, max_value=300, value=72)
                bp = st.text_input("Blood Pressure", placeholder="120/80")
            with c2:
                troponin = st.number_input("Troponin (ng/mL)", min_value=0.0, value=0.0, step=0.01, format="%.3f")
                ejection_fraction = st.number_input("Ejection Fraction (%)", min_value=0, max_value=100, value=60)
            with c3:
                cardiac_output = st.number_input("Cardiac Output (L/min)", min_value=0.0, value=5.0, step=0.1)
                pulse_ox = st.number_input("SpO₂ (%)", min_value=0, max_value=100, value=98)

            ecg_note = st.text_input("ECG Note", placeholder="Normal sinus rhythm")
            diagnosis = st.text_input("Diagnosis", placeholder="—")
            notes = st.text_area("Notes")

            if st.form_submit_button("Save Health Record", use_container_width=True):
                result = health_record_service.add_record(
                    patient_id=patient_id,
                    doctor_id=doctor["id"],
                    heart_rate=int(heart_rate),
                    blood_pressure=bp,
                    troponin=float(troponin),
                    ejection_fraction=int(ejection_fraction),
                    cardiac_output=float(cardiac_output),
                    pulse_oximetry=int(pulse_ox),
                    ecg_note=ecg_note,
                    diagnosis=diagnosis,
                    notes=notes,
                )
                st.success(result.message) if result.success else st.error(result.message)
                if result.success:
                    st.rerun()

    st.write("")
    records = health_record_service.list_for_patient(patient_id)
    if not records:
        with st.container(border=True):
            st.caption("No records yet for this patient.")
        return

    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.markdown("##### History & Vitals Trend")
            df = pd.DataFrame(
                [
                    {
                        "Date": r["recorded_at"].strftime("%d %b %Y %I:%M %p") if r["recorded_at"] else "—",
                        "HR": r["heart_rate"],
                        "BP": r["blood_pressure"],
                        "Troponin": r["troponin"],
                        "EF %": r["ejection_fraction"],
                        "SpO₂": r["pulse_oximetry"],
                        "Diagnosis": r["diagnosis"],
                    }
                    for r in records
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)

            field_labels = {f: f.replace("_", " ").title() for f in VITAL_FIELDS if f != "blood_pressure"}
            field_choice = st.selectbox("Trend for", list(field_labels.values()), key="doctor_trend_field")
            field_key = [f for f, label in field_labels.items() if label == field_choice][0]
            trend = health_record_service.trend_data(patient_id, field_key)
            st.plotly_chart(vitals_trend_chart(trend, field_key), use_container_width=True)

    with right:
        with st.container(border=True):
            st.markdown("##### 🧠 AI Risk Screening")
            try:
                from machine_learning.risk_model import predict_risk_from_latest

                risk = predict_risk_from_latest(patient_id)
            except Exception:
                risk = None
            if risk:
                render_risk_card(risk)
            else:
                st.caption("Not enough data to screen yet.")

            st.write("")
            st.markdown("##### 📄 Patient Report")
            try:
                from services.report_service import generate_patient_report_pdf

                pdf_bytes = generate_patient_report_pdf(patient_id)
                st.download_button(
                    "⬇️ Download PDF Report",
                    data=pdf_bytes,
                    file_name=f"health_report_{patient_id}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key=f"doc_report_{patient_id}",
                )
            except Exception as exc:
                st.caption(f"Report unavailable right now ({exc}).")

            st.write("")
            st.markdown("##### 💬 Ask Doctor Insight AI")
            st.caption("Jump to the Doctor Insight AI tab with this patient pre-selected.")
            if st.button("Discuss this patient with AI", key=f"jump_ai_{patient_id}", use_container_width=True):
                st.session_state["doctor_ai_patient_id"] = patient_id
                st.session_state["doctor_ai_patient_name"] = choice
                st.session_state["doctor_active_nav"] = "Doctor Insight AI"
                st.rerun()


# --------------------------------------------------------------------------
# Analytics (doctor-scoped)
# --------------------------------------------------------------------------
def _analytics_tab(doctor: dict) -> None:
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            appointments_per_day_chart(appointment_service.appointments_per_day(doctor_id=doctor["id"])),
            use_container_width=True,
        )
    with c2:
        st.plotly_chart(
            status_distribution_chart(appointment_service.status_distribution(doctor_id=doctor["id"])),
            use_container_width=True,
        )

    st.plotly_chart(
        doctor_performance_chart(
            [d for d in appointment_service.doctor_performance(limit=50) if d["doctor_name"] == doctor["full_name"]]
        ),
        use_container_width=True,
    )

    st.write("")
    st.markdown("##### 💊 Prescription Statistics")
    p1, p2, p3 = st.columns(3)
    with p1:
        st.markdown(
            f"""<div class="glass-card stat-card">
                <div class="stat-value">{prescription_service.prescription_count(doctor_id=doctor['id'])}</div>
                <div class="stat-label">Total Prescriptions</div>
            </div>""",
            unsafe_allow_html=True,
        )
    with p2:
        st.markdown(
            f"""<div class="glass-card stat-card">
                <div class="stat-value">{prescription_service.prescription_count(doctor_id=doctor['id'], days=7)}</div>
                <div class="stat-label">This Week</div>
            </div>""",
            unsafe_allow_html=True,
        )
    with p3:
        st.markdown(
            f"""<div class="glass-card stat-card">
                <div class="stat-value">{prescription_service.prescription_count(doctor_id=doctor['id'], days=30)}</div>
                <div class="stat-label">This Month</div>
            </div>""",
            unsafe_allow_html=True,
        )

    q1, q2 = st.columns(2)
    with q1:
        st.plotly_chart(
            prescriptions_per_day_chart(prescription_service.prescriptions_per_day(doctor_id=doctor["id"])),
            use_container_width=True,
        )
    with q2:
        st.plotly_chart(
            most_prescribed_medicines_chart(prescription_service.most_prescribed_medicines(doctor_id=doctor["id"])),
            use_container_width=True,
        )


# --------------------------------------------------------------------------
# Doctor Insight AI (Phase 3 chat assistant)
# --------------------------------------------------------------------------
_DOCTOR_QUICK_ACTIONS = [
    ("📅 Today's Patients", "Who are my appointments today?"),
    ("⚠️ High Risk", "Which of my patients are high risk right now?"),
    ("🗓️ My Schedule", "Show my weekly schedule."),
    ("📊 Analytics", "Give me my appointment analytics."),
]


def _doctor_ai_tab(user: dict, doctor: dict) -> None:
    from ai.agent import ask_doctor
    from ai.groq_client import is_ai_available
    from ai.prescription_flow import render_doctor_prescription_widget
    from utils.chat_extras import (
        augmented_message,
        chat_input_with_attachment,
        render_language_selector,
        render_speaker_button,
    )

    hdr_title, hdr_lang = st.columns([5, 1.4])
    with hdr_title:
        st.markdown("##### 🤖 Doctor Insight AI")
    with hdr_lang:
        render_language_selector(key_prefix="doc_chat")
    st.caption(
        "Your personalized clinical assistant -- scoped strictly to your own patients, schedule and "
        "appointments. If a patient's name is mentioned, it looks up their real, live vitals for you. "
        "It can also open the Prescription Assistant and generate patient reports."
    )

    if not is_ai_available():
        st.warning(
            "The AI Assistant isn't configured yet. An administrator needs to add a "
            "`GROQ_API_KEY` to the `.env` file -- see README.md \"Phase 3 Setup\"."
        )
        return

    history = chat_service.get_history(user["id"])
    first_name = user["full_name"].split()[0]

    preselected = st.session_state.pop("doctor_ai_patient_name", None)
    st.session_state.pop("doctor_ai_patient_id", None)

    if not history:
        render_chat_welcome(
            "Doctor Insight AI",
            "Ask about today's schedule, a specific patient's trend, or create a prescription right here.",
            f"Dr. {first_name}",
            [
                "Who are my appointments today?",
                "Summarize Reshma's cardiac trend",
                "Create a prescription for Reshma",
                "Search for Paracetamol",
            ],
        )
    render_chat_history(history, key_prefix="doc_chat")

    quick_prompt = render_quick_actions(_DOCTOR_QUICK_ACTIONS, key_prefix="doc_qa")

    default_prompt = f"Summarize {preselected}'s recent vitals and risk." if preselected else None
    extras = chat_input_with_attachment("Ask Doctor Insight AI…", key_prefix="doc_chat", user_id=user["id"])
    prompt = quick_prompt or default_prompt or extras["prompt"]

    if prompt:
        chat_service.save_message(
            user["id"], "user", prompt,
            attachment_name=extras.get("attachment_name"),
            attachment_path=extras.get("attachment_path"),
            attachment_type=extras.get("attachment_type"),
        )
        with st.chat_message("user", avatar="🧑"):
            from utils.ui import render_chat_attachment
            render_chat_attachment(extras.get("attachment_name"), extras.get("attachment_path"), extras.get("attachment_type"))
            st.markdown(prompt)
        llm_message = augmented_message(prompt, extras["doc_context"], extras["doc_name"])
        from utils.chat_extras import apply_response_language
        llm_message = apply_response_language(llm_message, extras["language"])
        with st.chat_message("assistant", avatar="🤖"):
            placeholder = st.empty()
            render_typing_indicator(placeholder, "Analyzing patient data")
            reply, signals = ask_doctor(user, doctor, llm_message, history)
            placeholder.markdown(reply)
            render_speaker_button(reply, extras["language"], widget_key="doc_chat_reply_new")
        chat_service.save_message(user["id"], "assistant", reply)
        if signals.get("start_prescription"):
            st.session_state["doc_chat_rx_active"] = True
        if signals.get("show_health_report_for"):
            st.session_state["doc_chat_show_report_for"] = signals["show_health_report_for"]
        st.rerun()

    if st.session_state.get("doc_chat_rx_active"):
        render_doctor_prescription_widget(doctor, key_prefix="doc_chat_rx")

    if st.session_state.get("doc_chat_show_report_for"):
        from dashboard.patient import _render_health_report_widget

        _render_health_report_widget(
            st.session_state["doc_chat_show_report_for"], key_prefix="doc_chat_health",
            close_state_key="doc_chat_show_report_for",
        )

    if history:
        if st.button("🗑️ Clear Conversation", key="clear_doctor_chat"):
            chat_service.clear_history(user["id"])
            st.session_state["doc_chat_rx_active"] = False
            st.session_state["doc_chat_show_report_for"] = None
            st.rerun()


# --------------------------------------------------------------------------
# Settings (profile + availability)
# --------------------------------------------------------------------------
def _settings_tab(user: dict, doctor: dict) -> None:
    with st.container(border=True):
        st.markdown("##### ⚙️ Profile")
        with st.form("doctor_settings_form"):
            c1, c2 = st.columns(2)
            with c1:
                full_name = st.text_input("Full Name", value=user["full_name"])
                phone = st.text_input("Phone", value=user.get("phone") or "")
                experience = st.number_input(
                    "Experience (years)", min_value=0, max_value=60, value=doctor["experience_years"] or 0
                )
            with c2:
                st.text_input("Email", value=user["email"], disabled=True)
                fee = st.number_input(
                    "Consultation Fee (₹)", min_value=0.0, value=float(doctor["consultation_fee"] or 0), step=100.0
                )
            bio = st.text_area("Bio", value=doctor["bio"] or "")

            if st.form_submit_button("Save Changes", use_container_width=True):
                update_own_profile(user["id"], full_name=full_name, phone=phone)
                result = doctor_service.update_doctor_profile(
                    doctor["id"],
                    bio=bio,
                    experience_years=int(experience),
                    consultation_fee=float(fee),
                )
                if result.success:
                    st.success("Profile updated.")
                    user["full_name"] = full_name
                    user["phone"] = phone
                    st.session_state["user"] = user
                    st.rerun()
                else:
                    st.error(result.message)

    st.write("")
    with st.container(border=True):
        st.markdown("##### 🗓️ Weekly Availability")
        slots = doctor_service.list_slots(doctor["id"])
        if slots:
            for slot in slots:
                sc1, sc2 = st.columns([5, 1])
                with sc1:
                    st.write(
                        f"{slot['day_name']}: {slot['start_time'].strftime('%I:%M %p')} – "
                        f"{slot['end_time'].strftime('%I:%M %p')}"
                    )
                with sc2:
                    if st.button("Remove", key=f"doc_rm_slot_{slot['id']}"):
                        doctor_service.remove_slot(slot["id"])
                        st.rerun()
        else:
            st.caption("No availability slots configured yet -- add one below.")

        with st.form("doctor_add_slot"):
            ac1, ac2, ac3 = st.columns(3)
            with ac1:
                day_name = st.selectbox("Day", WEEKDAY_NAMES, key="doc_slot_day")
            with ac2:
                start = st.time_input("Start", value=time(9, 0), key="doc_slot_start")
            with ac3:
                end = st.time_input("End", value=time(13, 0), key="doc_slot_end")
            if st.form_submit_button("Add Slot", use_container_width=True):
                result = doctor_service.add_slot(doctor["id"], WEEKDAY_NAMES.index(day_name), start, end)
                st.success(result.message) if result.success else st.error(result.message)
                if result.success:
                    st.rerun()