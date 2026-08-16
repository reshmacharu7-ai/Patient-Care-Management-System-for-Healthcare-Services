"""
ai/booking_flow.py
---------------------
Phase 3.5 -- the in-chat "Appointment Booking Assistant" (Task 4).

The LLM is deliberately never given a "book_appointment" tool. Reads can
be wrong (an incorrect answer); writes put a wrong row in production. So
booking stays a deterministic Streamlit widget -- every specialty,
doctor, date and time shown here comes from a real dropdown populated by
the exact same service calls the Appointments tab already uses
(specialty_service, doctor_service, appointment_service). The model's
only role is noticing the intent and calling `start_booking_flow`
(see ai/tool_functions.py), which sets a signal the chat tab reads to
render this widget. No appointment logic is duplicated -- this file is
pure UI plumbing around the existing, unmodified services layer.
"""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from services import appointment_service, doctor_service, specialty_service


def render_patient_booking_widget(user: dict, key_prefix: str = "chat_book") -> None:
    """Renders the 4-step booking wizard (specialty -> doctor -> date ->
    time -> confirm) directly inside the chat tab. Calls the SAME
    appointment_service.book_appointment() used by the regular
    Appointments tab, so a chatbot booking behaves identically."""
    with st.container(border=True):
        header_col, close_col = st.columns([5, 1])
        with header_col:
            st.markdown("##### 📅 Booking Assistant")
        with close_col:
            if st.button("✕", key=f"{key_prefix}_close", help="Close the booking assistant"):
                st.session_state[f"{key_prefix}_active"] = False
                st.rerun()

        specialties = specialty_service.specialty_options()
        if not specialties:
            st.warning("No specialties are configured yet. Please check back later.")
            return

        spec_name = st.selectbox(
            "1. Which specialty are you looking for?",
            [name for _, name in specialties],
            key=f"{key_prefix}_specialty",
        )
        spec_id = next(sid for sid, name in specialties if name == spec_name)

        doctors = doctor_service.list_doctors(specialty_id=spec_id, only_active=True)
        if not doctors:
            st.info("No active doctors are currently assigned to this specialty.")
            return

        doctor_labels = [
            f"Dr. {d['full_name']} — ₹{d['consultation_fee'] or 0:.0f} · {d['experience_years'] or 0} yrs exp"
            for d in doctors
        ]
        doc_choice = st.selectbox("2. Which doctor?", doctor_labels, key=f"{key_prefix}_doctor")
        doctor = doctors[doctor_labels.index(doc_choice)]

        booking_date = st.date_input(
            "3. Which date?",
            min_value=date.today(),
            max_value=date.today() + timedelta(days=60),
            value=date.today(),
            key=f"{key_prefix}_date",
        )

        slots = appointment_service.available_slots(doctor["id"], booking_date)
        if not slots:
            st.warning("This doctor has no open slots on that date -- try another date.")
            return

        slot_labels = [s.strftime("%I:%M %p") for s in slots]
        slot_choice = st.selectbox("4. Which time?", slot_labels, key=f"{key_prefix}_time")
        chosen_time = slots[slot_labels.index(slot_choice)]

        reason = st.text_area("Reason for visit (optional)", key=f"{key_prefix}_reason")

        if st.button("✅ Confirm Booking", use_container_width=True, key=f"{key_prefix}_confirm"):
            result = appointment_service.book_appointment(
                patient_id=user["id"],
                doctor_id=doctor["id"],
                scheduled_date=booking_date,
                start_time=chosen_time,
                reason=reason,
                source="chatbot",
            )
            if result.success:
                st.success(f"✅ {result.message}")
                st.balloons()
                st.session_state[f"{key_prefix}_active"] = False
            else:
                st.error(result.message)
