"""
dashboard/admin.py
--------------------
Phase 2 + Phase 3 admin dashboard: full CRUD for doctors, patients,
appointments, specialties and medical records (now with ML risk
screening and PDF report export), plus system-wide analytics. Every
number and row is a live query against MySQL through the services
layer -- there is no mock data anywhere in this file.
"""

from __future__ import annotations

from datetime import time

import pandas as pd
import streamlit as st

from authentication.auth_service import create_doctor_account
from dashboard.common import render_dashboard_header, render_sidebar
from database.db import get_session
from database.models import Appointment, Doctor, Role, User
from graphs.analytics_charts import (
    appointments_per_day_chart,
    doctor_performance_chart,
    medicine_category_chart,
    most_prescribed_medicines_chart,
    prescriptions_per_day_chart,
    specialty_breakdown_chart,
    status_distribution_chart,
    top_doctors_chart,
)
from services import (
    appointment_service,
    doctor_service,
    health_record_service,
    medicine_service,
    patient_service,
    prescription_service,
    specialty_service,
)
from services.doctor_service import WEEKDAY_NAMES
from services.patient_service import update_own_profile
from services.prescription_pdf_service import generate_prescription_pdf
from utils.calendar_ui import render_calendar
from utils.session import current_user
from utils.ui import render_risk_card

STATUS_BADGE = {
    "pending": "🟡 Pending",
    "confirmed": "🔵 Confirmed",
    "completed": "🟢 Completed",
    "cancelled": "🔴 Cancelled",
}


def render_admin_dashboard() -> None:
    user = current_user()
    active_nav = render_sidebar()

    render_dashboard_header(
        f"Welcome, {user['full_name']} 👋",
        "IPCMS+ system-wide overview.",
    )

    router = {
        "Dashboard": _overview,
        "Doctors": _doctors_tab,
        "Patients": _patients_tab,
        "Appointments": _appointments_tab,
        "Pharmacy": _pharmacy_tab,
        "Prescriptions": _prescriptions_tab,
        "Analytics": _analytics_tab,
        "Specialties": _specialties_tab,
        "Medical Records": _medical_records_tab,
        "Admin AI": lambda: _admin_ai_tab(user),
        "Settings": lambda: _settings_tab(user),
    }
    router.get(active_nav, _overview)()


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
def _overview() -> None:
    with get_session() as session:
        total_patients = session.query(User).filter(User.role == Role.PATIENT.value).count()
        total_doctors = session.query(Doctor).count()
        total_appointments = session.query(Appointment).count()
        active_users = session.query(User).filter(User.is_active.is_(True)).count()

    c1, c2, c3, c4 = st.columns(4)
    for col, (label, value) in zip(
        (c1, c2, c3, c4),
        [
            ("Total Patients", total_patients),
            ("Total Doctors", total_doctors),
            ("Total Appointments", total_appointments),
            ("Active Users", active_users),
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
        st.markdown("##### 📅 Recent Appointments")
        rows = appointment_service.list_appointments()[:8]
        if rows:
            df = pd.DataFrame(
                [
                    {
                        "Date": r["scheduled_date"],
                        "Time": r["start_time"].strftime("%I:%M %p"),
                        "Patient": r["patient_name"],
                        "Doctor": r["doctor_name"],
                        "Status": STATUS_BADGE.get(r["status"], r["status"]),
                    }
                    for r in rows
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.caption("No appointments booked yet.")


# --------------------------------------------------------------------------
# Doctors
# --------------------------------------------------------------------------
def _doctors_tab() -> None:
    tab_list, tab_create = st.tabs(["👨‍⚕️ All Doctors", "➕ Create Doctor"])

    with tab_list:
        search = st.text_input("Search by name or email", key="admin_doctor_search")
        specialties = specialty_service.specialty_options()
        spec_labels = ["All Specialties"] + [name for _, name in specialties]
        spec_choice = st.selectbox("Filter by specialty", spec_labels, key="admin_doctor_spec_filter")
        spec_id = None
        if spec_choice != "All Specialties":
            spec_id = next(sid for sid, name in specialties if name == spec_choice)

        doctors = doctor_service.list_doctors(search=search, specialty_id=spec_id)
        st.caption(f"{len(doctors)} doctor(s) found")

        for doc in doctors:
            status_dot = "🟢" if doc["is_active"] else "🔴"
            with st.expander(f"{status_dot} Dr. {doc['full_name']} — {doc['specialty_name']}"):
                st.write(f"**Account / Login Email:** {doc['email']}")
                st.write(f"**Personal / Contact Email:** {doc['contact_email'] or '— (falls back to login email for SMTP)'}")
                st.write(f"**Phone:** {doc['phone'] or '—'}")
                st.write(f"**Experience:** {doc['experience_years'] or 0} years")
                st.write(f"**Consultation Fee:** ₹{doc['consultation_fee'] or 0:.2f}")
                st.write(f"**Bio:** {doc['bio'] or '—'}")

                with st.form(key=f"edit_doctor_{doc['id']}"):
                    st.markdown("**Edit Profile**")
                    c1, c2 = st.columns(2)
                    with c1:
                        new_name = st.text_input("Full Name", value=doc["full_name"])
                        new_phone = st.text_input("Phone", value=doc["phone"] or "")
                        new_contact_email = st.text_input(
                            "Personal / Contact Email",
                            value=doc["contact_email"] or "",
                            help="Where SMTP-sent notifications go. Leave blank to fall back to the login email.",
                        )
                        new_experience = st.number_input(
                            "Experience (years)", min_value=0, max_value=60,
                            value=doc["experience_years"] or 0,
                        )
                    with c2:
                        spec_names = [name for _, name in specialties]
                        current_idx = 0
                        for i, (sid, name) in enumerate(specialties):
                            if sid == doc["specialty_id"]:
                                current_idx = i
                        new_spec = st.selectbox(
                            "Specialty", spec_names, index=current_idx if spec_names else 0,
                            key=f"spec_select_{doc['id']}",
                        )
                        new_fee = st.number_input(
                            "Consultation Fee (₹)", min_value=0.0,
                            value=float(doc["consultation_fee"] or 0), step=100.0,
                        )
                    new_bio = st.text_area("Bio", value=doc["bio"] or "")

                    saved = st.form_submit_button("Save Changes", use_container_width=True)
                    if saved:
                        new_spec_id = next((sid for sid, name in specialties if name == new_spec), None)
                        result = doctor_service.update_doctor_profile(
                            doc["id"],
                            full_name=new_name,
                            phone=new_phone,
                            specialty_id=new_spec_id,
                            bio=new_bio,
                            experience_years=int(new_experience),
                            consultation_fee=float(new_fee),
                            contact_email=new_contact_email,
                        )
                        st.success(result.message) if result.success else st.error(result.message)
                        if result.success:
                            st.rerun()

                st.markdown("**Weekly Availability**")
                slots = doctor_service.list_slots(doc["id"])
                if slots:
                    for slot in slots:
                        sc1, sc2 = st.columns([5, 1])
                        with sc1:
                            active_tag = "" if slot["is_active"] else " _(inactive)_"
                            st.write(
                                f"{slot['day_name']}: {slot['start_time'].strftime('%I:%M %p')} – "
                                f"{slot['end_time'].strftime('%I:%M %p')}{active_tag}"
                            )
                        with sc2:
                            if st.button("Remove", key=f"rm_slot_{slot['id']}"):
                                doctor_service.remove_slot(slot["id"])
                                st.rerun()
                else:
                    st.caption("No availability slots configured yet.")

                with st.form(key=f"add_slot_{doc['id']}"):
                    ac1, ac2, ac3 = st.columns(3)
                    with ac1:
                        day_name = st.selectbox("Day", WEEKDAY_NAMES, key=f"day_{doc['id']}")
                    with ac2:
                        start = st.time_input("Start", value=time(9, 0), key=f"start_{doc['id']}")
                    with ac3:
                        end = st.time_input("End", value=time(13, 0), key=f"end_{doc['id']}")
                    if st.form_submit_button("Add Slot", use_container_width=True):
                        result = doctor_service.add_slot(
                            doc["id"], WEEKDAY_NAMES.index(day_name), start, end
                        )
                        st.success(result.message) if result.success else st.error(result.message)
                        if result.success:
                            st.rerun()

                st.markdown("---")
                bc1, bc2 = st.columns(2)
                with bc1:
                    if doc["is_active"]:
                        if st.button("🚫 Deactivate", key=f"deact_doc_{doc['id']}", use_container_width=True):
                            doctor_service.set_doctor_active(doc["id"], False)
                            st.rerun()
                    else:
                        if st.button("✅ Activate", key=f"act_doc_{doc['id']}", use_container_width=True):
                            doctor_service.set_doctor_active(doc["id"], True)
                            st.rerun()
                with bc2:
                    if st.button("🗑️ Delete Permanently", key=f"del_doc_{doc['id']}", use_container_width=True):
                        doctor_service.delete_doctor(doc["id"])
                        st.rerun()

    with tab_create:
        with st.container(border=True):
            st.markdown("##### Create a new Doctor account")
            st.caption(
                "The Account/Login Email becomes the doctor's IPCMS login username. Credentials are "
                "emailed via SMTP to the separate Personal/Contact Email instead -- so a hospital-issued "
                "login address and a real personal inbox can differ."
            )
            specialties = specialty_service.specialty_options()
            with st.form("create_doctor_form"):
                c1, c2 = st.columns(2)
                with c1:
                    full_name = st.text_input("Full Name", placeholder="Dr. Aswin Kumar")
                    contact_email = st.text_input(
                        "Doctor Personal / Contact Email",
                        placeholder="aswin.personal@gmail.com",
                        help="Where the welcome email with login credentials is actually sent.",
                    )
                    account_email = st.text_input(
                        "Doctor Account / Official Login Email",
                        placeholder="dr.aswin@ipcms.com",
                        help="This becomes the doctor's login username for the Doctor Portal.",
                    )
                    temp_password = st.text_input("Temporary Password", type="password")
                with c2:
                    if specialties:
                        spec_name = st.selectbox("Specialty", [name for _, name in specialties])
                        spec_id = next(sid for sid, name in specialties if name == spec_name)
                    else:
                        st.warning("No specialties exist yet -- add one under the Specialties tab first.")
                        spec_id = None
                    experience = st.number_input("Experience (years)", min_value=0, max_value=60, value=0)
                    fee = st.number_input("Consultation Fee (₹)", min_value=0.0, value=500.0, step=100.0)
                bio = st.text_area("Bio", placeholder="Short professional bio…")

                if st.form_submit_button("Create Doctor Account", use_container_width=True):
                    result = create_doctor_account(
                        full_name=full_name,
                        email=account_email,
                        temporary_password=temp_password,
                        specialty_id=spec_id,
                        experience_years=int(experience),
                        consultation_fee=float(fee),
                        bio=bio,
                        contact_email=contact_email,
                    )
                    if result.success:
                        # Milestone 4, Part 1: account creation (MySQL) and credential delivery
                        # (SMTP) are reported as two SEPARATE, clearly-labelled outcomes -- a failed
                        # email must never look like a failed account, and vice versa.
                        st.success(f"✅ Doctor account created. Login email: {account_email.strip().lower()}")
                        from services.email_service import send_doctor_credentials_email

                        # Credentials go to the PERSONAL/CONTACT email, never to the account/login
                        # email itself -- falls back to the account email only if left blank.
                        delivery_email = (contact_email or "").strip().lower() or account_email.strip().lower()
                        email_ok, email_msg = send_doctor_credentials_email(
                            doctor_name=full_name.strip(),
                            to_email=delivery_email,
                            username=account_email.strip().lower(),
                            temporary_password=temp_password,
                        )
                        if email_ok:
                            st.success(f"📧 {email_msg}")
                        else:
                            st.warning(f"⚠️ {email_msg} You can share the credentials with the doctor manually.")
                    else:
                        st.error(result.message)


# --------------------------------------------------------------------------
# Patients
# --------------------------------------------------------------------------
def _patients_tab() -> None:
    search = st.text_input("Search patients by name or email", key="admin_patient_search")
    patients = patient_service.list_patients(search=search)
    st.caption(f"{len(patients)} patient(s) found")

    for p in patients:
        status_dot = "🟢" if p["is_active"] else "🔴"
        with st.expander(f"{status_dot} {p['full_name']} — {p['email']}"):
            c1, c2 = st.columns(2)
            with c1:
                st.write(f"**Phone:** {p['phone'] or '—'}")
                st.write(f"**Gender:** {p['gender'] or '—'}")
            with c2:
                st.write(f"**Date of Birth:** {p['dob'] or '—'}")
                st.write(f"**Joined:** {p['created_at'].strftime('%d %b %Y') if p['created_at'] else '—'}")

            history = health_record_service.list_for_patient(p["id"], limit=1)
            if history:
                st.caption(f"Most recent health record: {history[0]['recorded_at'].strftime('%d %b %Y')}")

            if p["is_active"]:
                if st.button("🚫 Deactivate Account", key=f"deact_pat_{p['id']}"):
                    patient_service.set_patient_active(p["id"], False)
                    st.rerun()
            else:
                if st.button("✅ Activate Account", key=f"act_pat_{p['id']}"):
                    patient_service.set_patient_active(p["id"], True)
                    st.rerun()


# --------------------------------------------------------------------------
# Appointments
# --------------------------------------------------------------------------
def _appointments_tab() -> None:
    tab_list, tab_calendar = st.tabs(["📋 All Appointments", "📆 Hospital Calendar"])

    with tab_calendar:
        rows = appointment_service.list_appointments()
        events = [
            {
                "date": a["scheduled_date"],
                "time": a["start_time"],
                "title": f"{a['patient_name']} → Dr. {a['doctor_name']}",
                "subtitle": a["specialty_name"],
                "status": a["status"],
                "id": a["id"],
            }
            for a in rows
        ]
        render_calendar(events, key_prefix="admin_appt")

    with tab_list:
        _appointments_list()


def _appointments_list() -> None:
    status_filter = st.selectbox(
        "Filter by status", ["All", "pending", "confirmed", "completed", "cancelled"],
        key="admin_appt_status_filter",
    )
    status = None if status_filter == "All" else status_filter
    rows = appointment_service.list_appointments(status=status)
    st.caption(f"{len(rows)} appointment(s)")

    for a in rows:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            with c1:
                st.markdown(
                    f"**{a['patient_name']}** with **Dr. {a['doctor_name']}** "
                    f"({a['specialty_name']})  \n"
                    f"📅 {a['scheduled_date']} at {a['start_time'].strftime('%I:%M %p')}"
                    + (f"  \n💬 {a['reason']}" if a["reason"] else "")
                )
            with c2:
                st.markdown(f"**{STATUS_BADGE.get(a['status'], a['status'])}**")

            bc1, bc2, bc3 = st.columns(3)
            with bc1:
                if a["status"] == "pending":
                    if st.button("Confirm", key=f"conf_{a['id']}", use_container_width=True):
                        appointment_service.confirm_appointment(a["id"])
                        st.rerun()
            with bc2:
                if a["status"] == "confirmed":
                    if st.button("Mark Completed", key=f"comp_{a['id']}", use_container_width=True):
                        appointment_service.complete_appointment(a["id"])
                        st.rerun()
            with bc3:
                if a["status"] in ("pending", "confirmed"):
                    if st.button("Cancel", key=f"canc_{a['id']}", use_container_width=True):
                        appointment_service.cancel_appointment(a["id"])
                        st.rerun()


# --------------------------------------------------------------------------
# Analytics
# --------------------------------------------------------------------------
def _analytics_tab() -> None:
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            appointments_per_day_chart(appointment_service.appointments_per_day()),
            use_container_width=True,
        )
    with c2:
        st.plotly_chart(
            status_distribution_chart(appointment_service.status_distribution()),
            use_container_width=True,
        )

    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(
            specialty_breakdown_chart(appointment_service.specialty_breakdown()),
            use_container_width=True,
        )
    with c4:
        st.plotly_chart(
            doctor_performance_chart(appointment_service.doctor_performance()),
            use_container_width=True,
        )

    st.write("")
    st.markdown("##### 💊 Pharmacy & Prescription Analytics")
    summary = medicine_service.stock_summary()
    s1, s2, s3, s4, s5 = st.columns(5)
    for col, (label, value) in zip(
        (s1, s2, s3, s4, s5),
        [
            ("Total Medicines", summary["total_medicines"]),
            ("Stock Units", summary["total_stock_units"]),
            ("Low Stock", summary["low_stock_count"]),
            ("Out of Stock", summary["out_of_stock_count"]),
            ("Prescriptions Issued", prescription_service.prescription_count()),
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
    q1, q2 = st.columns(2)
    with q1:
        st.plotly_chart(
            prescriptions_per_day_chart(prescription_service.prescriptions_per_day()),
            use_container_width=True,
        )
    with q2:
        st.plotly_chart(
            most_prescribed_medicines_chart(prescription_service.most_prescribed_medicines()),
            use_container_width=True,
        )

    q3, q4 = st.columns(2)
    with q3:
        meds = medicine_service.list_medicines(limit=2000)
        cat_counts: dict[str, int] = {}
        for m in meds:
            cat_counts[m["category"]] = cat_counts.get(m["category"], 0) + 1
        st.plotly_chart(
            medicine_category_chart([{"category": k, "count": v} for k, v in cat_counts.items()]),
            use_container_width=True,
        )
    with q4:
        st.plotly_chart(
            top_doctors_chart(prescription_service.top_doctors_by_prescriptions(), title="Top Doctors by Prescriptions"),
            use_container_width=True,
        )

    low = medicine_service.low_stock_medicines()
    if low:
        st.markdown("##### ⚠️ Low Stock Medicines")
        df = pd.DataFrame(
            [{"Medicine": m["name"], "Category": m["category"], "Stock": m["stock"], "Threshold": m["low_stock_threshold"]} for m in low]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)


# --------------------------------------------------------------------------
# Pharmacy (Feature 4: medicine inventory management)
# --------------------------------------------------------------------------
def _medicine_image_display(m: dict) -> None:
    """Shows the medicine's photo if one was uploaded (Milestone 3,
    Section 8/10) -- read-only display, reused by admin/doctor/patient."""
    if m.get("image_url"):
        try:
            st.image(m["image_url"], width=90)
        except Exception:
            pass


def _pharmacy_tab() -> None:
    tab_inventory, tab_add, tab_stock = st.tabs(["📦 Medicine Inventory", "➕ Add Medicine", "📉 Stock Dashboard"])

    with tab_inventory:
        # Milestone 4, Part 9: the old version pulled up to 150 medicines and
        # rendered a full edit form (a dozen+ widgets) for EVERY one of them
        # on every rerun, which is what made this tab slow and cluttered
        # with a large catalogue. Now: search + category + stock + status
        # filters narrow the list first, then it's paginated so at most
        # `_PAGE_SIZE` medicines (and their forms) are ever built at once.
        f1, f2, f3, f4 = st.columns([2.4, 1.4, 1.4, 1.4])
        with f1:
            search = st.text_input("Search medicine", key="admin_pharmacy_search", placeholder="Name, generic, or brand…")
        with f2:
            categories = ["All"] + medicine_service.list_categories()
            category = st.selectbox("Category", categories, key="admin_pharmacy_category")
        with f3:
            stock_filter = st.selectbox("Stock", ["All", "In stock", "Low stock", "Out of stock"], key="admin_pharmacy_stock_filter")
        with f4:
            status_filter = st.selectbox("Status", ["All", "Active", "Inactive"], key="admin_pharmacy_status_filter")
        sort_choice = st.selectbox(
            "Sort by", ["Name (A-Z)", "Stock (low first)", "Price (low first)", "Price (high first)"],
            key="admin_pharmacy_sort",
        )

        all_meds = medicine_service.list_medicines(search=search, category=category, active_only=False, limit=1000)
        if status_filter == "Active":
            all_meds = [m for m in all_meds if m["is_active"]]
        elif status_filter == "Inactive":
            all_meds = [m for m in all_meds if not m["is_active"]]
        if stock_filter == "Low stock":
            all_meds = [m for m in all_meds if 0 < m["stock"] <= m.get("low_stock_threshold", 20)]
        elif stock_filter == "Out of stock":
            all_meds = [m for m in all_meds if m["stock"] <= 0]
        elif stock_filter == "In stock":
            all_meds = [m for m in all_meds if m["stock"] > 0]

        if sort_choice == "Stock (low first)":
            all_meds.sort(key=lambda m: m["stock"])
        elif sort_choice == "Price (low first)":
            all_meds.sort(key=lambda m: m["price"])
        elif sort_choice == "Price (high first)":
            all_meds.sort(key=lambda m: -m["price"])
        else:
            all_meds.sort(key=lambda m: m["name"].lower())

        _PAGE_SIZE = 15
        total = len(all_meds)
        total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
        st.session_state.setdefault("admin_pharmacy_page", 1)
        st.session_state["admin_pharmacy_page"] = min(st.session_state["admin_pharmacy_page"], total_pages)

        cap_col, page_col = st.columns([3, 2])
        with cap_col:
            st.caption(f"{total} medicine(s) found")
        with page_col:
            st.session_state["admin_pharmacy_page"] = st.number_input(
                f"Page (1-{total_pages})", min_value=1, max_value=total_pages,
                value=st.session_state["admin_pharmacy_page"], key="admin_pharmacy_page_input",
            )

        page = st.session_state["admin_pharmacy_page"]
        start = (page - 1) * _PAGE_SIZE
        meds = all_meds[start:start + _PAGE_SIZE]

        for m in meds:
            status_dot = "🟢" if m["is_active"] else "⚪"
            expiry_flag = ""
            if m.get("expiry_date"):
                from datetime import date as _date
                if m["expiry_date"] < _date.today():
                    expiry_flag = " · ⛔ EXPIRED"
                elif (m["expiry_date"] - _date.today()).days <= 60:
                    expiry_flag = " · ⚠️ expiring soon"
            with st.expander(f"{status_dot} {m['name']} — {m['category']} · Stock: {m['stock']} · ₹{m['price']:.2f}{expiry_flag}"):
                img_col, form_col = st.columns([1, 4])
                with img_col:
                    _medicine_image_display(m)
                with form_col:
                    with st.form(key=f"admin_med_edit_{m['id']}"):
                        c1, c2 = st.columns(2)
                        with c1:
                            name = st.text_input("Name", value=m["name"])
                            generic = st.text_input("Generic Name", value=m["generic_name"] or "")
                            brand = st.text_input("Brand Name", value=m.get("brand_name") or "", key=f"brand_{m['id']}")
                            cat_idx = medicine_service.CATEGORIES.index(m["category"]) if m["category"] in medicine_service.CATEGORIES else 0
                            new_category = st.selectbox("Category", medicine_service.CATEGORIES, index=cat_idx, key=f"cat_{m['id']}")
                            form_idx = medicine_service.DOSAGE_FORMS.index(m["dosage_form"]) if m["dosage_form"] in medicine_service.DOSAGE_FORMS else 0
                            dosage_form = st.selectbox("Dosage Form", medicine_service.DOSAGE_FORMS, index=form_idx, key=f"form_{m['id']}")
                        with c2:
                            strength = st.text_input("Strength", value=m["strength"] or "")
                            price = st.number_input("Price (₹)", min_value=0.0, value=float(m["price"]), step=1.0, key=f"price_{m['id']}")
                            stock = st.number_input("Stock", min_value=0, value=int(m["stock"]), key=f"stock_{m['id']}")
                            reorder = st.number_input("Reorder Level", min_value=0, value=int(m["low_stock_threshold"]), key=f"reorder_{m['id']}")
                            manufacturer = st.text_input("Manufacturer", value=m["manufacturer"] or "")
                        expiry = st.date_input("Expiry Date (optional)", value=m.get("expiry_date"), key=f"expiry_{m['id']}")
                        description = st.text_area("Description", value=m["description"] or "")
                        new_image = st.file_uploader("Replace photo (optional)", type=["png", "jpg", "jpeg", "webp"], key=f"img_{m['id']}")

                        bc1, bc2, bc3 = st.columns(3)
                        with bc1:
                            if st.form_submit_button("💾 Save Changes", use_container_width=True):
                                image_path = m.get("image_url")
                                if new_image is not None:
                                    try:
                                        image_path = medicine_service.save_medicine_image(new_image.getvalue(), new_image.name)
                                    except ValueError as exc:
                                        st.error(str(exc))
                                medicine_service.update_medicine(
                                    m["id"], name=name, generic_name=generic, brand_name=brand, category=new_category,
                                    dosage_form=dosage_form, strength=strength, price=float(price),
                                    stock=int(stock), manufacturer=manufacturer, description=description,
                                    image_url=image_path, low_stock_threshold=int(reorder), expiry_date=expiry,
                                )
                                st.success("Medicine updated.")
                                st.rerun()
                        with bc2:
                            if m["is_active"] and st.form_submit_button("🚫 Deactivate", use_container_width=True):
                                medicine_service.delete_medicine(m["id"])
                                st.rerun()
                            elif not m["is_active"] and st.form_submit_button("✅ Restore", use_container_width=True):
                                medicine_service.restore_medicine(m["id"])
                                st.rerun()
                        with bc3:
                            if st.form_submit_button("➕10 Stock", use_container_width=True):
                                medicine_service.adjust_stock(m["id"], 10)
                                st.rerun()

    with tab_add:
        with st.container(border=True):
            st.markdown("##### Add a new medicine to the catalogue")
            with st.form("admin_add_medicine_form"):
                c1, c2 = st.columns(2)
                with c1:
                    name = st.text_input("Medicine Name*", placeholder="e.g. Paracetamol 500 mg")
                    generic_name = st.text_input("Generic Name", placeholder="e.g. Paracetamol")
                    brand_name = st.text_input("Brand Name (optional)", placeholder="e.g. Dolo")
                    category = st.selectbox("Category", medicine_service.CATEGORIES)
                    dosage_form = st.selectbox("Dosage Form", medicine_service.DOSAGE_FORMS)
                with c2:
                    strength = st.text_input("Strength", placeholder="e.g. 500 mg")
                    price = st.number_input("Price (₹)", min_value=0.0, value=20.0, step=1.0)
                    stock = st.number_input("Initial Stock", min_value=0, value=50)
                    reorder = st.number_input("Reorder Level", min_value=0, value=20)
                    manufacturer = st.text_input("Manufacturer (optional)")
                expiry_date = st.date_input("Expiry Date (optional)", value=None)
                description = st.text_area("Description")
                image_file = st.file_uploader("Medicine Photo (optional)", type=["png", "jpg", "jpeg", "webp"])

                if st.form_submit_button("➕ Add Medicine", use_container_width=True):
                    image_path = None
                    if image_file is not None:
                        try:
                            image_path = medicine_service.save_medicine_image(image_file.getvalue(), image_file.name)
                        except ValueError as exc:
                            st.error(str(exc))
                    result = medicine_service.create_medicine(
                        name=name, generic_name=generic_name, brand_name=brand_name, category=category,
                        description=description, dosage_form=dosage_form, strength=strength,
                        price=float(price), stock=int(stock), manufacturer=manufacturer,
                        image_url=image_path, expiry_date=expiry_date,
                    )
                    if result.success and reorder != 20:
                        medicine_service.update_medicine(result.data["id"], low_stock_threshold=int(reorder))
                    st.success(result.message) if result.success else st.error(result.message)
                    if result.success:
                        st.rerun()

    with tab_stock:
        summary = medicine_service.stock_summary()
        s1, s2, s3, s4, s5 = st.columns(5)
        for col, (label, value) in zip(
            (s1, s2, s3, s4, s5),
            [
                ("Total Medicines", summary["total_medicines"]),
                ("Total Stock Units", summary["total_stock_units"]),
                ("Low Stock Items", summary["low_stock_count"]),
                ("Out of Stock", summary["out_of_stock_count"]),
                ("Expiring \u2264 60 Days", summary["expiring_soon_count"]),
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
        low_col, exp_col = st.columns(2)
        with low_col:
            st.markdown("##### ⚠️ Low Stock Warning")
            low = medicine_service.low_stock_medicines()
            if low:
                for m in low:
                    lc1, lc2, lc3 = st.columns([3, 1, 1])
                    with lc1:
                        st.write(f"**{m['name']}** — {m['category']}")
                    with lc2:
                        st.markdown(f"<span style='color:var(--accent-rose);'>Stock: {m['stock']}</span>", unsafe_allow_html=True)
                    with lc3:
                        if st.button("➕20", key=f"restock_{m['id']}", use_container_width=True):
                            medicine_service.adjust_stock(m["id"], 20)
                            st.rerun()
            else:
                st.caption("All medicines are sufficiently stocked. 🎉")

        with exp_col:
            st.markdown("##### ⛔ Expiring Soon (≤ 60 days)")
            expiring = medicine_service.expiring_soon_medicines()
            if expiring:
                for m in expiring:
                    st.write(f"**{m['name']}** — expires {m['expiry_date'].strftime('%d %b %Y')}")
            else:
                st.caption("Nothing expiring in the next 60 days.")


# --------------------------------------------------------------------------
# Prescriptions (Feature 4: system-wide prescription oversight)
# --------------------------------------------------------------------------
def _prescriptions_tab() -> None:
    prescription_service.auto_expire_overdue()

    c1, c2, c3 = st.columns(3)
    with c1:
        search = st.text_input("Search by code or diagnosis", key="admin_rx_search")
    with c2:
        doctors = doctor_service.list_doctors()
        doc_labels = ["All Doctors"] + [f"Dr. {d['full_name']}" for d in doctors]
        doc_choice = st.selectbox("Doctor-wise", doc_labels, key="admin_rx_doctor_filter")
        doctor_id = None
        if doc_choice != "All Doctors":
            doctor_id = doctors[doc_labels.index(doc_choice) - 1]["id"]
    with c3:
        date_range = st.date_input(
            "Date-wise (range, optional)", value=(), key="admin_rx_date_range",
            help="Leave blank to show all dates.",
        )

    date_from = date_to = None
    if isinstance(date_range, tuple) and len(date_range) == 2:
        date_from, date_to = date_range

    rows = prescription_service.list_all(search=search, doctor_id=doctor_id, date_from=date_from, date_to=date_to)
    st.caption(f"{len(rows)} prescription(s)")

    status_colors = {"active": "🟢", "expired": "⚪", "cancelled": "🔴"}
    for rx in rows:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1.4])
            with c1:
                st.markdown(
                    f"**{rx['patient_name']}** with **Dr. {rx['doctor_name']}** ({rx['specialty_name']})  \n"
                    f"🧾 {rx['code']} · 📅 {rx['issued_at'].strftime('%d %b %Y') if rx['issued_at'] else '—'}"
                    + (f"  \n*{rx['diagnosis']}*" if rx["diagnosis"] else "")
                )
            with c2:
                st.markdown(f"{status_colors.get(rx['status'], '⚪')} {rx['status'].title()}")
                try:
                    pdf_bytes = generate_prescription_pdf(rx)
                    st.download_button(
                        "⬇️ PDF", data=pdf_bytes, file_name=f"{rx['code']}.pdf",
                        mime="application/pdf", use_container_width=True, key=f"admin_rx_pdf_{rx['id']}",
                    )
                except Exception as exc:
                    st.caption(f"PDF unavailable ({exc}).")

            with st.expander("View medicines"):
                for item in rx["items"]:
                    st.write(
                        f"**{item['medicine_name']}** — {item.get('dosage') or '-'}, "
                        f"{item.get('frequency') or '-'}, {item.get('duration') or '-'}, Qty {item.get('quantity') or '-'}"
                    )


# --------------------------------------------------------------------------
# Specialties
# --------------------------------------------------------------------------
def _specialties_tab() -> None:
    with st.form("create_specialty_form"):
        st.markdown("##### Add a new specialty")
        c1, c2, c3 = st.columns([2, 3, 1])
        with c1:
            name = st.text_input("Name", placeholder="Cardiology")
        with c2:
            description = st.text_input("Description", placeholder="Heart & vascular system")
        with c3:
            icon = st.text_input("Icon (emoji)", value="🩺")
        if st.form_submit_button("Add Specialty", use_container_width=True):
            result = specialty_service.create_specialty(name, description, icon)
            st.success(result.message) if result.success else st.error(result.message)
            if result.success:
                st.rerun()

    st.write("")
    specialties = specialty_service.list_specialties()
    for s in specialties:
        with st.expander(f"{s['icon'] or '🩺'} {s['name']} — {s['doctor_count']} doctor(s)"):
            with st.form(key=f"edit_spec_{s['id']}"):
                new_name = st.text_input("Name", value=s["name"])
                new_desc = st.text_input("Description", value=s["description"] or "")
                new_icon = st.text_input("Icon", value=s["icon"] or "🩺")
                sc1, sc2 = st.columns(2)
                with sc1:
                    if st.form_submit_button("Save", use_container_width=True):
                        result = specialty_service.update_specialty(s["id"], new_name, new_desc, new_icon)
                        st.success(result.message) if result.success else st.error(result.message)
                        if result.success:
                            st.rerun()
                with sc2:
                    if st.form_submit_button("Delete", use_container_width=True):
                        result = specialty_service.delete_specialty(s["id"])
                        st.success(result.message) if result.success else st.error(result.message)
                        if result.success:
                            st.rerun()


# --------------------------------------------------------------------------
# Medical Records
# --------------------------------------------------------------------------
def _medical_records_tab() -> None:
    search = st.text_input("Search patient by name or email", key="admin_mr_search")
    patients = patient_service.list_patients(search=search) if search else []

    if not search:
        st.caption("Start typing a patient's name or email to search.")
        return

    if not patients:
        st.warning("No matching patients found.")
        return

    names = [f"{p['full_name']} ({p['email']})" for p in patients]
    choice = st.selectbox("Select patient", names, key="admin_mr_patient_select")
    patient = patients[names.index(choice)]

    with st.container(border=True):
        st.markdown(f"##### 🗂️ Add Health Record — {patient['full_name']}")
        with st.form("admin_add_health_record"):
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
                    patient_id=patient["id"],
                    doctor_id=None,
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
    records = health_record_service.list_for_patient(patient["id"])

    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.markdown("##### History")
            if records:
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
                            "Recorded By": r["doctor_name"],
                        }
                        for r in records
                    ]
                )
                st.dataframe(df, use_container_width=True, hide_index=True)
            else:
                st.caption("No records yet for this patient.")

    with right:
        with st.container(border=True):
            st.markdown("##### 🧠 AI Risk Screening")
            try:
                from machine_learning.risk_model import predict_risk_from_latest

                risk = predict_risk_from_latest(patient["id"])
            except Exception:
                risk = None
            if risk:
                render_risk_card(risk)
            else:
                st.caption("Not enough data to screen yet.")

            st.write("")
            st.markdown("##### 📄 Report")
            try:
                from services.report_service import generate_patient_report_pdf

                pdf_bytes = generate_patient_report_pdf(patient["id"])
                st.download_button(
                    "⬇️ Download PDF Report",
                    data=pdf_bytes,
                    file_name=f"health_report_{patient['id']}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key=f"admin_report_{patient['id']}",
                )
            except Exception as exc:
                st.caption(f"Report unavailable right now ({exc}).")


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
# Admin AI -- Personalized AI Hospital Assistant (Phase 3.5, Task 9)
# --------------------------------------------------------------------------
_ADMIN_QUICK_ACTIONS = [
    ("📊 Hospital Stats", "Give me the overall hospital statistics."),
    ("📅 Today", "How many appointments are today?"),
    ("🏆 Top Doctors", "Who are the top performing doctors?"),
    ("💰 Revenue", "Show me revenue analytics."),
    ("🩺 Popular Specialty", "What is the most popular specialty?"),
]


def _admin_ai_tab(user: dict) -> None:
    from ai.agent import ask_admin
    from ai.groq_client import is_ai_available
    from services import chat_service
    from utils.chat_extras import chat_input_with_attachment, render_language_selector, render_speaker_button
    from utils.ui import render_chat_history, render_chat_welcome, render_quick_actions, render_typing_indicator

    hdr_title, hdr_lang = st.columns([5, 1.4])
    with hdr_title:
        st.markdown("##### 🤖 Admin AI")
    with hdr_lang:
        render_language_selector(key_prefix="adm_chat")
    st.caption(
        "Ask for system-wide, aggregate statistics -- patients, doctors, appointments, revenue and "
        "specialty breakdowns -- plus pharmacy inventory management, straight from the live hospital "
        "database. No individual patient prescriptions, reports, or health details are exposed here."
    )

    if not is_ai_available():
        st.warning(
            "The AI Assistant isn't configured yet. Add a `GROQ_API_KEY` to the `.env` file -- see "
            "README.md \"Phase 3 Setup\"."
        )
        return

    history = chat_service.get_history(user["id"])
    first_name = user["full_name"].split()[0]

    if not history:
        render_chat_welcome(
            "Admin AI",
            "Try a quick action below, or ask things like \"how many pending appointments?\", "
            "\"show low-stock medicines\", or \"update Paracetamol stock to 100\".",
            first_name,
            ["Hospital statistics", "Pharmacy statistics", "Low-stock medicines", "Top doctors"],
        )
    render_chat_history(history, key_prefix="adm_chat")

    # Note: allow_upload=False -- admins have no legitimate reason to
    # handle a patient's uploaded medical document (Section 30 privacy).
    quick_prompt = render_quick_actions(_ADMIN_QUICK_ACTIONS, key_prefix="adm_qa")

    extras = chat_input_with_attachment(
        "Ask Admin AI about hospital-wide stats or pharmacy inventory…",
        key_prefix="adm_chat",
        allow_upload=False,
    )
    prompt = quick_prompt or extras["prompt"]

    if prompt:
        chat_service.save_message(user["id"], "user", prompt)
        with st.chat_message("user", avatar="🧑"):
            st.markdown(prompt)
        with st.chat_message("assistant", avatar="🤖"):
            placeholder = st.empty()
            render_typing_indicator(placeholder, "Crunching hospital numbers")
            from utils.chat_extras import apply_response_language
            reply, _signals = ask_admin(user, apply_response_language(prompt, extras["language"]), history)
            placeholder.markdown(reply)
            render_speaker_button(reply, extras["language"], widget_key="adm_chat_reply_new")
        chat_service.save_message(user["id"], "assistant", reply)
        st.rerun()

    if history:
        if st.button("🗑️ Clear Conversation", key="clear_admin_chat"):
            chat_service.clear_history(user["id"])
            st.rerun()


# --------------------------------------------------------------------------
def _settings_tab(user: dict) -> None:
    with st.container(border=True):
        st.markdown("##### ⚙️ Account Settings")
        with st.form("admin_settings_form"):
            full_name = st.text_input("Full Name", value=user["full_name"])
            phone = st.text_input("Phone", value=user.get("phone") or "")
            st.text_input("Email", value=user["email"], disabled=True)
            if st.form_submit_button("Save Changes", use_container_width=True):
                result = update_own_profile(user["id"], full_name=full_name, phone=phone)
                if result.success:
                    st.success(result.message)
                    user["full_name"] = full_name
                    user["phone"] = phone
                    st.session_state["user"] = user
                else:
                    st.error(result.message)