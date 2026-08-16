"""
dashboard/patient.py
---------------------
Phase 2 + Phase 3 patient dashboard: live vitals with trend graphs and
ML risk screening, appointment booking (specialty -> doctor -> date ->
time), a searchable doctor directory, downloadable PDF health report,
the SmartCare AI chat assistant, and profile settings.

Every "card" here is a real st.container(border=True) so its content
is genuinely wrapped in the styled box (see assets/css/style.css for
why the old hand-rolled <div> pattern silently broke this).
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from dashboard.common import render_dashboard_header, render_sidebar
from graphs.health_charts import vitals_trend_chart
from services import appointment_service, chat_service, doctor_service, health_record_service, specialty_service
from services import medicine_service, prescription_service
from services.health_record_service import VITAL_FIELDS
from services.patient_service import update_own_profile
from services.prescription_pdf_service import generate_prescription_pdf
from utils.calendar_ui import render_calendar
from utils.session import current_user
from utils.ui import (
    render_booking_nudge,
    render_chat_history,
    render_chat_welcome,
    render_quick_actions,
    render_risk_card,
    render_typing_indicator,
)

STATUS_BADGE = {
    "pending": "🟡 Pending",
    "confirmed": "🔵 Confirmed",
    "completed": "🟢 Completed",
    "cancelled": "🔴 Cancelled",
}

FIELD_LABELS = {
    "heart_rate": "Heart Rate",
    "blood_pressure": "Blood Pressure",
    "troponin": "Troponin",
    "ejection_fraction": "Ejection Fraction",
    "cardiac_output": "Cardiac Output",
    "pulse_oximetry": "SpO₂",
}


def render_patient_dashboard() -> None:
    user = current_user()
    active_nav = render_sidebar()

    render_dashboard_header(
        f"Welcome, {user['full_name'].split()[0]} 👋",
        "Here's your IPCMS+ patient overview.",
    )

    router = {
        "Dashboard": lambda: _overview(user),
        "My Health": lambda: _my_health_tab(user),
        "Appointments": lambda: _appointments_tab(user),
        "Pharmacy": lambda: _pharmacy_tab(user),
        "Doctors": lambda: _doctors_tab(user),
        "SmartCare AI": lambda: _smartcare_ai_tab(user),
        "Settings": lambda: _settings_tab(user),
    }
    router.get(active_nav, lambda: _overview(user))()


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
def _overview(user: dict) -> None:
    c1, c2, c3, c4 = st.columns(4)
    for col, (label, value) in zip(
        (c1, c2, c3, c4),
        [
            ("Patient ID", f"#{user['id']:05d}"),
            ("Gender", user.get("gender") or "—"),
            ("Phone", user.get("phone") or "—"),
            ("Account Status", "Active" if user.get("is_active") else "Inactive"),
        ],
    ):
        with col:
            st.markdown(
                f"""<div class="glass-card stat-card">
                    <div class="stat-value" style="font-size:1.3rem;">{value}</div>
                    <div class="stat-label">{label}</div>
                </div>""",
                unsafe_allow_html=True,
            )

    st.write("")
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.markdown("##### ❤️ Latest Vitals")
            latest = health_record_service.latest_for_patient(user["id"])
            if latest:
                st.write(f"**Heart Rate:** {latest['heart_rate'] or '—'} bpm")
                st.write(f"**Blood Pressure:** {latest['blood_pressure'] or '—'}")
                st.write(f"**SpO₂:** {latest['pulse_oximetry'] or '—'}%")
                st.caption(f"Recorded {latest['recorded_at'].strftime('%d %b %Y')} by {latest['doctor_name']}")
            else:
                st.caption("No health records yet. Your doctor or administrator will add these after a visit.")

    with right:
        with st.container(border=True):
            st.markdown("##### 📅 Upcoming Appointments")
            upcoming = [
                a for a in appointment_service.list_appointments(patient_id=user["id"], upcoming_only=True)
                if a["status"] in ("pending", "confirmed")
            ]
            if upcoming:
                for a in upcoming[:3]:
                    st.write(
                        f"**Dr. {a['doctor_name']}** ({a['specialty_name']}) — "
                        f"{a['scheduled_date']} at {a['start_time'].strftime('%I:%M %p')} "
                        f"· {STATUS_BADGE.get(a['status'], a['status'])}"
                    )
            else:
                st.caption("No upcoming appointments. Book one from the Appointments tab.")


# --------------------------------------------------------------------------
# My Health
# --------------------------------------------------------------------------
def _my_health_tab(user: dict) -> None:
    records = health_record_service.list_for_patient(user["id"])

    if not records:
        with st.container(border=True):
            st.info(
                "No health records yet. Once your administrator or doctor saves a vitals "
                "reading after a visit, it will appear here with full trend graphs and a "
                "risk screening."
            )
        return

    latest = records[0]
    c1, c2, c3, c4 = st.columns(4)
    for col, (label, value) in zip(
        (c1, c2, c3, c4),
        [
            ("Heart Rate", f"{latest['heart_rate'] or '—'} bpm"),
            ("Blood Pressure", latest["blood_pressure"] or "—"),
            ("SpO₂", f"{latest['pulse_oximetry'] or '—'}%"),
            ("Ejection Fraction", f"{latest['ejection_fraction'] or '—'}%"),
        ],
    ):
        with col:
            st.markdown(
                f"""<div class="glass-card stat-card">
                    <div class="stat-value" style="font-size:1.3rem;">{value}</div>
                    <div class="stat-label">{label}</div>
                </div>""",
                unsafe_allow_html=True,
            )

    st.write("")
    rc1, rc2 = st.columns([5, 2])
    with rc2:
        if st.button("📄 Generate Full Health Report", use_container_width=True, key="pat_health_report_btn"):
            st.session_state["pat_chat_show_health_report"] = True
    if st.session_state.get("pat_chat_show_health_report"):
        _render_health_report_widget(user["id"], key_prefix="pat_health_tab")

    st.write("")
    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.markdown("##### 📈 Vitals Trend")
            numeric_fields = [f for f in VITAL_FIELDS if f != "blood_pressure"]
            field_choice = st.selectbox(
                "View trend for", [FIELD_LABELS[f] for f in numeric_fields], key="patient_trend_field"
            )
            field_key = [f for f in numeric_fields if FIELD_LABELS[f] == field_choice][0]
            trend = health_record_service.trend_data(user["id"], field_key)
            st.plotly_chart(vitals_trend_chart(trend, field_key), use_container_width=True)

    with right:
        with st.container(border=True):
            st.markdown("##### 🧠 AI Risk Screening")
            try:
                from machine_learning.risk_model import predict_risk_from_latest

                risk = predict_risk_from_latest(user["id"])
            except Exception:
                risk = None
            if risk:
                render_risk_card(risk)
            else:
                st.caption("Not enough data to screen yet.")

            st.write("")
            st.markdown("##### 📄 Health Report")
            st.caption("Download a PDF summary of your vitals history for your records.")
            try:
                from services.report_service import generate_patient_report_pdf

                pdf_bytes = generate_patient_report_pdf(user["id"])
                st.download_button(
                    "⬇️ Download PDF Report",
                    data=pdf_bytes,
                    file_name=f"health_report_{user['id']}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )
            except Exception as exc:
                st.caption(f"Report unavailable right now ({exc}).")

    st.write("")
    with st.container(border=True):
        st.markdown("##### Full History")
        df = pd.DataFrame(
            [
                {
                    "Date": r["recorded_at"].strftime("%d %b %Y %I:%M %p") if r["recorded_at"] else "—",
                    "HR": r["heart_rate"],
                    "BP": r["blood_pressure"],
                    "Troponin": r["troponin"],
                    "EF %": r["ejection_fraction"],
                    "Cardiac Output": r["cardiac_output"],
                    "SpO₂": r["pulse_oximetry"],
                    "Diagnosis": r["diagnosis"],
                    "Seen By": r["doctor_name"],
                }
                for r in records
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)


# --------------------------------------------------------------------------
# Appointments
# --------------------------------------------------------------------------
def _appointments_tab(user: dict) -> None:
    tab_book, tab_calendar, tab_manage = st.tabs(["➕ Book Appointment", "📆 Calendar", "📋 My Appointments"])

    with tab_book:
        _booking_flow(user)

    with tab_calendar:
        rows = appointment_service.list_appointments(patient_id=user["id"])
        events = [
            {
                "date": a["scheduled_date"],
                "time": a["start_time"],
                "title": f"Dr. {a['doctor_name']}",
                "subtitle": a["specialty_name"],
                "status": a["status"],
                "id": a["id"],
            }
            for a in rows
        ]
        render_calendar(events, key_prefix="patient_appt")

    with tab_manage:
        rows = appointment_service.list_appointments(patient_id=user["id"])
        st.caption(f"{len(rows)} appointment(s)")
        for a in rows:
            with st.container(border=True):
                c1, c2 = st.columns([4, 1])
                with c1:
                    st.markdown(
                        f"**Dr. {a['doctor_name']}** ({a['specialty_name']})  \n"
                        f"📅 {a['scheduled_date']} at {a['start_time'].strftime('%I:%M %p')}"
                        + (f"  \n💬 {a['reason']}" if a["reason"] else "")
                    )
                with c2:
                    st.markdown(f"**{STATUS_BADGE.get(a['status'], a['status'])}**")
                if a["status"] in ("pending", "confirmed"):
                    if st.button("Cancel Appointment", key=f"pat_cancel_{a['id']}"):
                        appointment_service.cancel_appointment(a["id"])
                        st.rerun()


def _booking_flow(user: dict) -> None:
    with st.container(border=True):
        specialties = specialty_service.specialty_options()
        if not specialties:
            st.warning("No specialties are available yet. Please check back later.")
            return

        spec_name = st.selectbox("1. Choose a Specialty", [name for _, name in specialties], key="book_specialty")
        spec_id = next(sid for sid, name in specialties if name == spec_name)

        doctors = doctor_service.list_doctors(specialty_id=spec_id, only_active=True)
        if not doctors:
            st.info("No active doctors currently assigned to this specialty.")
            return

        doctor_labels = [
            f"Dr. {d['full_name']} — ₹{d['consultation_fee'] or 0:.0f} · {d['experience_years'] or 0} yrs exp"
            for d in doctors
        ]
        doc_choice = st.selectbox("2. Choose a Doctor", doctor_labels, key="book_doctor")
        doctor = doctors[doctor_labels.index(doc_choice)]

        booking_date = st.date_input(
            "3. Choose a Date",
            min_value=date.today(),
            max_value=date.today() + timedelta(days=60),
            value=date.today(),
            key="book_date",
        )

        slots = appointment_service.available_slots(doctor["id"], booking_date)
        if not slots:
            st.warning("This doctor has no open slots on the selected date. Try another date.")
            return

        slot_labels = [s.strftime("%I:%M %p") for s in slots]
        slot_choice = st.selectbox("4. Choose a Time", slot_labels, key="book_time")
        chosen_time = slots[slot_labels.index(slot_choice)]

        reason = st.text_area("Reason for visit (optional)", key="book_reason")

        if st.button("Confirm Booking", use_container_width=True, key="book_submit"):
            result = appointment_service.book_appointment(
                patient_id=user["id"],
                doctor_id=doctor["id"],
                scheduled_date=booking_date,
                start_time=chosen_time,
                reason=reason,
                source="patient",
            )
            if result.success:
                st.success(f"✅ {result.message}")
                st.balloons()
            else:
                st.error(result.message)


# --------------------------------------------------------------------------
# Pharmacy (Feature 3: My Prescriptions + Browse Pharmacy)
# --------------------------------------------------------------------------
def _pharmacy_tab(user: dict) -> None:
    prescription_service.auto_expire_overdue()
    tab_rx, tab_browse = st.tabs(["📋 My Prescriptions", "🛒 Browse Pharmacy"])

    with tab_rx:
        _my_prescriptions(user)

    with tab_browse:
        _browse_pharmacy()


def _my_prescriptions(user: dict) -> None:
    rows = prescription_service.list_for_patient(user["id"])
    if not rows:
        st.info("No prescriptions yet. Once a doctor issues one, it will appear here with full medicine details.")
        return

    active_count = sum(1 for r in rows if r["status"] == "active")
    st.caption(f"{len(rows)} prescription(s) · {active_count} active")

    status_colors = {"active": "🟢", "expired": "⚪", "cancelled": "🔴"}

    for rx in rows:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1.4])
            with c1:
                st.markdown(
                    f"**Dr. {rx['doctor_name']}** · {rx['specialty_name']}  \n"
                    f"📅 {rx['issued_at'].strftime('%d %b %Y') if rx['issued_at'] else '—'} "
                    f"· 🧾 {rx['code']} · valid till {rx['valid_until'].strftime('%d %b %Y') if rx['valid_until'] else '—'}"
                )
                if rx["diagnosis"]:
                    st.markdown(f"*{rx['diagnosis']}*")
            with c2:
                st.markdown(f"{status_colors.get(rx['status'], '⚪')} {rx['status'].title()}")
                try:
                    pdf_bytes = generate_prescription_pdf(rx)
                    st.download_button(
                        "⬇️ Download report", data=pdf_bytes,
                        file_name=f"{rx['code']}.pdf", mime="application/pdf",
                        use_container_width=True, key=f"pat_rx_pdf_{rx['id']}",
                    )
                except Exception as exc:
                    st.caption(f"PDF unavailable ({exc}).")
                if st.button("👁️ Preview HTML", key=f"pat_rx_html_{rx['id']}", use_container_width=True):
                    st.session_state[f"pat_rx_show_html_{rx['id']}"] = not st.session_state.get(f"pat_rx_show_html_{rx['id']}", False)

            if st.session_state.get(f"pat_rx_show_html_{rx['id']}"):
                from services.prescription_pdf_service import generate_prescription_html
                from utils.report_renderer import render_preview

                render_preview(generate_prescription_html(rx), height=560)
                st.download_button(
                    "⬇️ Download HTML", data=generate_prescription_html(rx),
                    file_name=f"{rx['code']}.html", mime="text/html",
                    key=f"pat_rx_html_dl_{rx['id']}",
                )

            if rx["items"]:
                med_cols = st.columns(min(3, len(rx["items"])) or 1)
                for i, item in enumerate(rx["items"]):
                    with med_cols[i % len(med_cols)]:
                        st.markdown(
                            f"""<div class="glass-card" style="padding:0.7rem; text-align:center;">
                                <div style="font-size:1.6rem;">💊</div>
                                <div style="font-weight:700; font-size:0.9rem;">{item['medicine_name']}</div>
                                <div style="color:var(--text-muted); font-size:0.78rem;">{item.get('category') or ''}</div>
                                <div style="font-size:0.78rem; margin-top:0.2rem;">
                                    {item.get('dosage') or ''} · {item.get('frequency') or ''}
                                </div>
                            </div>""",
                            unsafe_allow_html=True,
                        )
                        st.caption(f"{item.get('duration') or ''} · {item.get('timing') or ''}")

            if rx["advice"]:
                st.markdown(f"**Advice:** {rx['advice']}")

            with st.expander("View Full Prescription"):
                for item in rx["items"]:
                    st.write(
                        f"**{item['medicine_name']}** — {item.get('dosage') or '-'}, "
                        f"{item.get('frequency') or '-'}, {item.get('duration') or '-'}, "
                        f"Qty {item.get('quantity') or '-'}"
                    )
                    if item.get("instructions"):
                        st.caption(f"Instructions: {item['instructions']}")
                if rx["doctor_notes"]:
                    st.write(f"**Doctor's Notes:** {rx['doctor_notes']}")


def _browse_pharmacy() -> None:
    c1, c2 = st.columns([3, 2])
    with c1:
        search = st.text_input("Search medicine", key="pat_pharmacy_search", placeholder="e.g. Paracetamol")
    with c2:
        categories = ["All"] + medicine_service.list_categories()
        category = st.selectbox("Category", categories, key="pat_pharmacy_category")

    meds = medicine_service.list_medicines(search=search, category=category, limit=60)
    st.caption(f"{len(meds)} medicine(s) found")

    cols = st.columns(3)
    for i, med in enumerate(meds):
        with cols[i % 3]:
            with st.container(border=True):
                if med.get("image_url"):
                    try:
                        st.image(med["image_url"], use_container_width=True)
                    except Exception:
                        pass
                st.markdown(f"**💊 {med['name']}**")
                st.caption(f"{med['category']} · {med['dosage_form'] or ''}")
                st.write(f"₹{med['price']:.2f}")
                if med["stock"] > 0:
                    st.markdown(f"<span style='color:var(--accent-green);'>In stock ({med['stock']})</span>", unsafe_allow_html=True)
                else:
                    st.markdown("<span style='color:var(--accent-rose);'>Out of stock</span>", unsafe_allow_html=True)
                if med["description"]:
                    st.caption(med["description"])


# --------------------------------------------------------------------------
# Doctors directory
# --------------------------------------------------------------------------
def _doctors_tab(user: dict) -> None:
    search = st.text_input("Search doctors by name", key="patient_doctor_search")
    specialties = specialty_service.specialty_options()
    spec_labels = ["All Specialties"] + [name for _, name in specialties]
    spec_choice = st.selectbox("Filter by specialty", spec_labels, key="patient_doctor_spec_filter")
    spec_id = None
    if spec_choice != "All Specialties":
        spec_id = next(sid for sid, name in specialties if name == spec_choice)

    doctors = doctor_service.list_doctors(search=search, specialty_id=spec_id, only_active=True)
    st.caption(f"{len(doctors)} doctor(s) found")

    for d in doctors:
        with st.container(border=True):
            st.markdown(f"**Dr. {d['full_name']}** — {d['specialty_name']}")
            st.write(f"Experience: {d['experience_years'] or 0} years · Fee: ₹{d['consultation_fee'] or 0:.0f}")
            if d["bio"]:
                st.caption(d["bio"])


# --------------------------------------------------------------------------
# SmartCare AI -- Personalized AI Hospital Assistant (Phase 3.5)
# --------------------------------------------------------------------------
_PATIENT_QUICK_ACTIONS = [
    ("📅 Book Appointment", "I'd like to book an appointment."),
    ("❤️ My Health", "What is my current health condition?"),
    ("👨‍⚕️ Doctors", "List the doctors available here."),
    ("📆 Upcoming", "Show my upcoming appointments."),
    ("🧾 Hospital FAQ", "What is the appointment cancellation policy?"),
]


def _smartcare_ai_tab(user: dict) -> None:
    from ai.agent import ask_patient
    from ai.booking_flow import render_patient_booking_widget
    from ai.groq_client import is_ai_available
    from utils.chat_extras import (
        augmented_message,
        chat_input_with_attachment,
        render_language_selector,
        render_speaker_button,
    )

    hdr_title, hdr_lang = st.columns([5, 1.4])
    with hdr_title:
        st.markdown("##### 🤖 SmartCare AI")
    with hdr_lang:
        render_language_selector(key_prefix="pat_chat")
    st.caption(
        "Your personalized hospital assistant -- ask about doctors, book appointments, or check your "
        "own health data. It never diagnoses or prescribes, and every answer comes straight from the "
        "hospital's live records."
    )

    if not is_ai_available():
        st.warning(
            "The AI Assistant isn't configured yet. An administrator needs to add a "
            "`GROQ_API_KEY` to the `.env` file -- see README.md \"Phase 3 Setup\"."
        )
        return

    history = chat_service.get_history(user["id"])
    first_name = user["full_name"].split()[0]

    if not history:
        render_chat_welcome(
            "SmartCare AI",
            "Try a quick action below, or ask anything -- \"which doctor has the highest fee?\", "
            "\"what is my health condition?\", \"book an appointment\", \"what's my latest prescription?\".",
            first_name,
            ["List the doctors", "Book an appointment", "What is my latest prescription?", "My upcoming appointments"],
        )

    render_chat_history(history, key_prefix="pat_chat")

    quick_prompt = render_quick_actions(_PATIENT_QUICK_ACTIONS, key_prefix="pat_qa")

    extras = chat_input_with_attachment(
        "Ask SmartCare AI anything about doctors, appointments, or your health…",
        key_prefix="pat_chat",
        user_id=user["id"],
    )
    prompt = quick_prompt or extras["prompt"]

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
            render_typing_indicator(placeholder, "SmartCare AI is thinking")
            reply, signals = ask_patient(user, llm_message, history)
            placeholder.markdown(reply)
            render_speaker_button(reply, extras["language"], widget_key="pat_chat_reply_new")
        chat_service.save_message(user["id"], "assistant", reply)
        if signals.get("start_booking"):
            st.session_state["chat_book_active"] = True
        if signals.get("show_health_report"):
            st.session_state["pat_chat_show_health_report"] = True
        if signals.get("show_prescription_report"):
            st.session_state["pat_chat_show_rx_report"] = signals["show_prescription_report"]
        st.rerun()

    if st.session_state.get("chat_book_active"):
        render_booking_nudge(True)
        render_patient_booking_widget(user, key_prefix="chat_book")

    if st.session_state.get("pat_chat_show_health_report"):
        _render_health_report_widget(user["id"], key_prefix="pat_chat_health")
    if st.session_state.get("pat_chat_show_rx_report"):
        _render_prescription_report_widget(st.session_state["pat_chat_show_rx_report"], key_prefix="pat_chat_rx")

    if history:
        if st.button("🗑️ Clear Conversation", key="clear_patient_chat"):
            chat_service.clear_history(user["id"])
            st.session_state["chat_book_active"] = False
            st.session_state["pat_chat_show_health_report"] = False
            st.session_state["pat_chat_show_rx_report"] = None
            st.rerun()


def _render_health_report_widget(patient_id: int, key_prefix: str, close_state_key: str = "pat_chat_show_health_report") -> None:
    """Milestone 3, Section 19: renders the unified health report --
    Preview / Download PDF / Download HTML -- triggered either from the
    chatbot's generate_my_health_report/generate_patient_report tools or
    a dashboard button. Reused by both the patient and doctor chat tabs;
    `close_state_key` says which session_state flag the ✕ button clears."""
    from services.report_service import generate_patient_health_report
    from utils.report_renderer import render_preview

    with st.container(border=True):
        h1, h2 = st.columns([5, 1])
        with h1:
            st.markdown("##### 📄 Health Report")
        with h2:
            if st.button("✕", key=f"{key_prefix}_close"):
                st.session_state[close_state_key] = False
                st.rerun()
        try:
            bundle = generate_patient_health_report(patient_id)
        except Exception as exc:
            st.error(f"Couldn't generate the report ({exc}).")
            return
        tabs = st.tabs(["👁️ Preview", "⬇️ Download"])
        with tabs[0]:
            render_preview(bundle["html"], height=650)
        with tabs[1]:
            st.download_button("⬇️ Download PDF", data=bundle["pdf"], file_name="health_report.pdf",
                                mime="application/pdf", key=f"{key_prefix}_pdf", use_container_width=True)
            st.download_button("⬇️ Download HTML", data=bundle["html"], file_name="health_report.html",
                                mime="text/html", key=f"{key_prefix}_html", use_container_width=True)


def _render_prescription_report_widget(prescription_id: int, key_prefix: str) -> None:
    from services.prescription_pdf_service import generate_prescription_html
    from services.prescription_service import get_prescription
    from utils.report_renderer import render_preview

    with st.container(border=True):
        h1, h2 = st.columns([5, 1])
        with h1:
            st.markdown("##### 📄 Prescription Report")
        with h2:
            if st.button("✕", key=f"{key_prefix}_close"):
                st.session_state["pat_chat_show_rx_report"] = None
                st.rerun()
        rx = get_prescription(prescription_id)
        if not rx:
            st.error("That prescription couldn't be found.")
            return
        html = generate_prescription_html(rx)
        pdf_bytes = generate_prescription_pdf(rx)
        tabs = st.tabs(["👁️ Preview", "⬇️ Download"])
        with tabs[0]:
            render_preview(html, height=600)
        with tabs[1]:
            st.download_button("⬇️ Download PDF", data=pdf_bytes, file_name=f"{rx['code']}.pdf",
                                mime="application/pdf", key=f"{key_prefix}_pdf", use_container_width=True)
            st.download_button("⬇️ Download HTML", data=html, file_name=f"{rx['code']}.html",
                                mime="text/html", key=f"{key_prefix}_html", use_container_width=True)


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
def _settings_tab(user: dict) -> None:
    with st.container(border=True):
        st.markdown("##### ⚙️ Profile Settings")
        with st.form("patient_settings_form"):
            c1, c2 = st.columns(2)
            with c1:
                full_name = st.text_input("Full Name", value=user["full_name"])
                phone = st.text_input("Phone", value=user.get("phone") or "")
            with c2:
                st.text_input("Email", value=user["email"], disabled=True)
                gender_options = ["Female", "Male", "Other", "Prefer not to say"]
                gender = st.selectbox(
                    "Gender", gender_options,
                    index=gender_options.index(user.get("gender")) if user.get("gender") in gender_options else 0,
                )

            if st.form_submit_button("Save Changes", use_container_width=True):
                result = update_own_profile(user["id"], full_name=full_name, phone=phone, gender=gender)
                if result.success:
                    st.success(result.message)
                    user["full_name"] = full_name
                    user["phone"] = phone
                    user["gender"] = gender
                    st.session_state["user"] = user
                else:
                    st.error(result.message)

    st.write("")
    with st.container(border=True):
        st.markdown("##### ♿ Accessibility")
        st.caption(
            "Prefer bigger text? Use the **Large Text Mode** toggle in the sidebar -- "
            "it enlarges every screen in the app, which many senior users find easier to read."
        )