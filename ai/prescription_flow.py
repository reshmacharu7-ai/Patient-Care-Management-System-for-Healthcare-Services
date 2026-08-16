"""
ai/prescription_flow.py
---------------------------
Milestone 3, Sections 17 & 27: the in-chat "Prescription Assistant".

Exactly like ai/booking_flow.py, the LLM is deliberately never given a
tool that writes a prescription to MySQL directly. A wrong appointment
is a bad afternoon; a wrong medication dose is a genuine safety issue.
So the model's only job is noticing the intent ("create a prescription
for Reshma") and calling `start_prescription_flow` (see
ai/tool_functions.py), which sets a signal the doctor's chat tab reads
to render this deterministic Streamlit widget below the chat.

Every dropdown here is populated by the exact same service calls the
regular Doctor -> Prescription tab already uses (patient_service,
medicine_service, prescription_service), and the final write only
happens when the doctor clicks "Confirm & Save" -- never automatically,
per the brief's "DO NOT silently modify medical records without
confirmation" rule (Section 17).
"""

from __future__ import annotations

import streamlit as st

from services import medicine_service, patient_service, prescription_service
from services.prescription_service import MedicationLine

TIMING_OPTIONS = ["Morning", "Afternoon", "Night", "Before Food", "After Food", "After Dinner", "Before Sleep"]


def render_doctor_prescription_widget(doctor: dict, key_prefix: str = "chat_rx") -> None:
    with st.container(border=True):
        header_col, close_col = st.columns([5, 1])
        with header_col:
            st.markdown("##### 💊 Prescription Assistant")
        with close_col:
            if st.button("✕", key=f"{key_prefix}_close", help="Close the prescription assistant"):
                st.session_state[f"{key_prefix}_active"] = False
                st.session_state[f"{key_prefix}_meds"] = []
                st.rerun()

        search = st.text_input("1. Search patient", key=f"{key_prefix}_patient_search")
        patients = patient_service.list_patients(search=search, only_active=True) if search else patient_service.list_patients(only_active=True)
        if not patients:
            st.info("No matching patients. Try a different search.")
            return
        labels = [f"{p['full_name']} ({p['email']})" for p in patients]
        choice = st.selectbox("Patient", labels, key=f"{key_prefix}_patient_select")
        patient = patients[labels.index(choice)]

        diagnosis = st.text_input("2. Diagnosis", key=f"{key_prefix}_diagnosis")

        st.markdown("**3. Add Medication**")
        med_search = st.text_input("Search medicine", key=f"{key_prefix}_med_search")
        meds = medicine_service.list_medicines(search=med_search, limit=100)
        if meds:
            med_labels = [f"{m['name']} — {m['dosage_form'] or ''} ({m['category']})" for m in meds]
            med_choice = st.selectbox("Medicine", med_labels, key=f"{key_prefix}_med_choice")
            selected_med = meds[med_labels.index(med_choice)]

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                dosage = st.text_input("Dosage", value="1 tablet", key=f"{key_prefix}_dosage")
            with c2:
                frequency = st.text_input("Frequency", value="Twice a day", key=f"{key_prefix}_frequency")
            with c3:
                duration = st.text_input("Duration", value="5 days", key=f"{key_prefix}_duration")
            with c4:
                quantity = st.number_input("Quantity", min_value=0, value=10, key=f"{key_prefix}_quantity")
            timing = st.multiselect("Timing", TIMING_OPTIONS, default=["After Food"], key=f"{key_prefix}_timing")
            instructions = st.text_input("Instructions", key=f"{key_prefix}_instructions")

            if st.button("➕ Add Medication", key=f"{key_prefix}_add_med", use_container_width=True):
                staged = st.session_state.setdefault(f"{key_prefix}_meds", [])
                staged.append({
                    "medicine_id": selected_med["id"], "medicine_name": selected_med["name"],
                    "dosage": dosage, "frequency": frequency, "duration": duration,
                    "quantity": int(quantity), "timing": timing, "instructions": instructions,
                })
                st.rerun()
        else:
            st.info("No medicines match that search.")

        staged = st.session_state.get(f"{key_prefix}_meds", [])
        if staged:
            st.markdown(f"**Medicines in this prescription ({len(staged)}):**")
            for i, m in enumerate(staged):
                rc1, rc2 = st.columns([6, 1])
                with rc1:
                    st.write(
                        f"**{m['medicine_name']}** — {m['dosage']}, {m['frequency']}, {m['duration']}, "
                        f"Qty {m['quantity']}, {', '.join(m['timing']) or '—'}"
                    )
                with rc2:
                    if st.button("🗑️", key=f"{key_prefix}_rm_{i}"):
                        staged.pop(i)
                        st.rerun()

        advice = st.text_area("4. Advice for the patient", key=f"{key_prefix}_advice")
        notes = st.text_area("Doctor's Notes (internal)", key=f"{key_prefix}_notes")
        valid_days = st.number_input("Valid for (days)", min_value=1, max_value=365, value=30, key=f"{key_prefix}_valid_days")

        st.markdown("**5. Preview**")
        if staged:
            preview_lines = "\n".join(
                f"- {m['medicine_name']} — {m['dosage']}, {m['frequency']}, {m['duration']}, {', '.join(m['timing']) or '—'}"
                for m in staged
            )
            st.info(f"**Patient:** {patient['full_name']}  \n**Diagnosis:** {diagnosis or '—'}\n\n{preview_lines}")
        else:
            st.caption("Add at least one medicine to see a preview.")

        if st.button("✅ Confirm & Save Prescription", type="primary", use_container_width=True, key=f"{key_prefix}_confirm"):
            if not staged:
                st.error("Add at least one medication before saving.")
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
                    doctor_id=doctor["id"], patient_id=patient["id"], diagnosis=diagnosis,
                    advice=advice, doctor_notes=notes, medications=lines, valid_days=int(valid_days),
                )
                if result.success:
                    st.success(f"✅ {result.message} The patient can now see it in their Pharmacy tab.")
                    st.balloons()
                    st.session_state[f"{key_prefix}_meds"] = []
                    st.session_state[f"{key_prefix}_active"] = False
                else:
                    st.error(result.message)
