"""
views/auth.py
--------------
Login and self-registration screens (st.session_state["page"] ==
"login" / "register"). Missing from the original project export --
see views/landing.py docstring for why that broke `streamlit run`.

Login supports all three roles (Patient / Doctor / Administrator).
Registration only supports Patient / Administrator, matching
authentication.auth_service.SELF_REGISTERABLE_ROLES -- Doctor accounts
are created by an Administrator from inside the Admin Dashboard.
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from authentication.auth_service import register_user, authenticate_user
from database.models import Role
from utils.session import go_to, log_in_user
from utils.ui import ecg_pulse_svg

_LOGIN_ROLES = [Role.PATIENT.value, Role.DOCTOR.value, Role.ADMIN.value]
_ROLE_LABELS = {"patient": "🧑 Patient", "doctor": "👨‍⚕️ Doctor", "admin": "🛡️ Administrator"}


def _back_to_landing() -> None:
    if st.button("← Back to Home", key="auth_back_home"):
        go_to("landing")
        st.rerun()


def _header(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="hero-eyebrow">PCMS+</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="hero-title" style="font-size:2.1rem;">{title}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="hero-sub">{subtitle}</div>', unsafe_allow_html=True)
    st.markdown(ecg_pulse_svg(50), unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------
def render_login_page() -> None:
    _back_to_landing()
    _header("Welcome back", "Log in to your IPCMS+ account.")

    tabs = st.tabs([_ROLE_LABELS[r] for r in _LOGIN_ROLES])
    for role, tab in zip(_LOGIN_ROLES, tabs):
        with tab:
            with st.container(border=True):
                with st.form(key=f"login_form_{role}"):
                    email = st.text_input("Email", key=f"login_email_{role}")
                    password = st.text_input("Password", type="password", key=f"login_password_{role}")
                    submitted = st.form_submit_button(f"Log in as {role.capitalize()}", use_container_width=True)

                    if submitted:
                        result = authenticate_user(email, password, expected_role=role)
                        if result.success:
                            st.success(result.message)
                            log_in_user(result.user)
                            st.rerun()
                        else:
                            st.error(result.message)

            if role != Role.DOCTOR.value:
                st.caption("Don't have an account?")
                if st.button(f"Register as {role.capitalize()}", key=f"go_register_{role}"):
                    st.session_state["auth_role_tab"] = role
                    go_to("register")
                    st.rerun()
            else:
                st.caption(
                    "Doctor accounts are created by an administrator -- ask your hospital "
                    "administrator to set up your login from the Admin Dashboard."
                )


# --------------------------------------------------------------------------
# Register
# --------------------------------------------------------------------------
def render_register_page() -> None:
    _back_to_landing()
    _header("Create your account", "Join IPCMS+ as a Patient or Administrator.")

    default_role = st.session_state.get("auth_role_tab", "patient")
    roles = ["patient", "admin"]
    tabs = st.tabs([_ROLE_LABELS[r] for r in roles])

    for role, tab in zip(roles, tabs):
        with tab:
            with st.container(border=True):
                with st.form(key=f"register_form_{role}"):
                    c1, c2 = st.columns(2)
                    with c1:
                        full_name = st.text_input("Full Name", key=f"reg_name_{role}")
                        email = st.text_input("Email", key=f"reg_email_{role}")
                        confirm_email = st.text_input("Confirm Email", key=f"reg_confirm_email_{role}")
                        phone = st.text_input("Phone (optional)", key=f"reg_phone_{role}")
                    with c2:
                        password = st.text_input("Password", type="password", key=f"reg_password_{role}")
                        confirm_password = st.text_input("Confirm Password", type="password", key=f"reg_confirm_password_{role}")
                        gender = st.selectbox(
                            "Gender", ["Prefer not to say", "Female", "Male", "Other"], key=f"reg_gender_{role}"
                        )
                        dob = st.date_input(
                            "Date of Birth", value=date(1995, 1, 1),
                            min_value=date(1920, 1, 1), max_value=date.today(), key=f"reg_dob_{role}",
                        )

                    st.caption("Password must be at least 8 characters with an uppercase letter, a number, and a symbol.")
                    submitted = st.form_submit_button(f"Create {role.capitalize()} Account", use_container_width=True)

                    if submitted:
                        result = register_user(
                            full_name=full_name, email=email, confirm_email=confirm_email,
                            password=password, confirm_password=confirm_password, role=role,
                            phone=phone, dob=dob, gender="" if gender == "Prefer not to say" else gender,
                        )
                        if result.success:
                            st.success(f"✅ {result.message}")
                            st.session_state["auth_role_tab"] = role
                            go_to("login")
                            st.rerun()
                        else:
                            st.error(result.message)

    st.caption("Already have an account?")
    if st.button("Log in instead", key="go_login_from_register"):
        go_to("login")
        st.rerun()
