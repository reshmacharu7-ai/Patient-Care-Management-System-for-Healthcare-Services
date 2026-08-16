"""
dashboard/common.py
--------------------
Shared chrome for every dashboard: the glass sidebar (role-specific
nav items + the Phase 3 Large Text Mode accessibility toggle) and the
welcome header.
"""

from __future__ import annotations

import streamlit as st

from utils.session import current_user, log_out_user
from utils.ui import ecg_pulse_svg, role_pill

NAV_ITEMS = {
    "patient": [
        ("🏠", "Dashboard"), ("❤️", "My Health"), ("📅", "Appointments"),
        ("💊", "Pharmacy"), ("👨‍⚕️", "Doctors"), ("🤖", "SmartCare AI"), ("⚙️", "Settings"),
    ],
    "doctor": [
        ("🏠", "Dashboard"), ("📅", "Appointments"), ("💊", "Prescription"),
        ("🗂️", "Patient Records"), ("📊", "Analytics"), ("🤖", "Doctor Insight AI"), ("⚙️", "Settings"),
    ],
    "admin": [
        ("🏠", "Dashboard"), ("👨‍⚕️", "Doctors"), ("🧑‍🤝‍🧑", "Patients"),
        ("📅", "Appointments"), ("💊", "Pharmacy"), ("📋", "Prescriptions"), ("📊", "Analytics"), ("🩺", "Specialties"),
        ("🗂️", "Medical Records"), ("🤖", "Admin AI"), ("⚙️", "Settings"),
    ],
}


def render_sidebar() -> str:
    """Renders the sidebar for the current user's role and returns the
    currently selected nav label."""
    user = current_user()
    role = user["role"]

    with st.sidebar:
        st.markdown(
            f"""
            <div style="padding:0.6rem 0 1rem 0;">
                <div style="font-family:var(--font-display); font-weight:700; font-size:1.25rem;">
                    PCMS<span class="gradient-text">+</span>
                </div>
                <div style="font-size:0.7rem; color:var(--text-muted); line-height:1.2; margin-top:0.1rem;">
                    Integrated Patient Care Management System
                </div>
                <div style="margin-top:0.5rem;">{role_pill(role)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div style="color:var(--text-muted); font-size:0.9rem;">Signed in as</div>'
            f'<div style="font-weight:600;">{user["full_name"]}</div>',
            unsafe_allow_html=True,
        )
        st.markdown('<hr class="divider-soft" />', unsafe_allow_html=True)

        selected = None
        for icon, label in NAV_ITEMS[role]:
            if st.button(f"{icon}  {label}", key=f"nav_{role}_{label}", use_container_width=True):
                selected = label
                st.session_state[f"{role}_active_nav"] = label

        active = st.session_state.get(f"{role}_active_nav", NAV_ITEMS[role][0][1])

        st.markdown('<hr class="divider-soft" />', unsafe_allow_html=True)
        st.checkbox(
            "🔎 Large Text Mode",
            key="large_text",
            help="Increases text size app-wide -- helpful for low-vision or senior users.",
        )

        st.markdown('<hr class="divider-soft" />', unsafe_allow_html=True)
        if st.button("🚪  Logout", key=f"logout_{role}", use_container_width=True):
            log_out_user()
            st.rerun()

    return selected or active


def render_dashboard_header(title: str, subtitle: str) -> None:
    st.markdown(f'<h2>{title}</h2>', unsafe_allow_html=True)
    st.markdown(f'<div style="color:var(--text-muted);">{subtitle}</div>', unsafe_allow_html=True)
    st.markdown(ecg_pulse_svg(60), unsafe_allow_html=True)


def coming_soon_card(feature_name: str) -> None:
    st.markdown(
        f"""
        <div class="glass-card">
            <div style="font-family:var(--font-display); font-weight:600; font-size:1.1rem;">
                🚧 {feature_name}
            </div>
            <div style="color:var(--text-muted); margin-top:0.4rem;">
                This feature is wired to the database and will be fully built out in Phase 2.
                The navigation, session and role-based access controls you see here are already final.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
