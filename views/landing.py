"""
views/landing.py
------------------
The public marketing/landing screen shown to signed-out visitors
(st.session_state["page"] == "landing"). Uses the hero/stat-card CSS
classes already defined in assets/css/style.css -- this file was
missing from the project export, which is why `streamlit run app.py`
raised `ModuleNotFoundError: No module named 'views'`.
"""

from __future__ import annotations

import streamlit as st

from config.settings import APP_CONFIG
from database.models import Role
from services import doctor_service, specialty_service
from utils.session import go_to
from utils.ui import ecg_pulse_svg

_FEATURES = [
    ("❤️", "Live Cardiac Vitals", "Heart rate, BP, SpO₂, ejection fraction and more, tracked over time with trend graphs."),
    ("🧠", "AI Risk Screening", "A cardiac risk model flags concerning trends early, right alongside your real records."),
    ("📅", "Smart Scheduling", "Book by specialty, doctor and open slot, with conflict-safe real-time availability."),
    ("💊", "E-Prescriptions", "Doctors issue digital prescriptions with a 500+ medicine catalogue and instant PDF export."),
    ("📆", "Real Calendars", "Month/Week/Day appointment calendars for patients, doctors and administrators."),
    ("🤖", "AI Assistants", "SmartCare AI and Doctor Insight AI answer questions straight from your live hospital data."),
]


def _safe_count(fn, *args, **kwargs) -> int:
    try:
        return len(fn(*args, **kwargs))
    except Exception:
        return 0


def render_landing_page() -> None:
    st.markdown('<div class="hero-wrap">', unsafe_allow_html=True)
    st.markdown('<div class="hero-eyebrow">PCMS+ · Integrated Patient Care Management System</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="hero-title">Smarter care, <span class="gradient-text">powered by data</span>.</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="hero-sub">One platform for patients, doctors and administrators -- live vitals, '
        'AI risk screening, appointment scheduling, e-prescriptions and hospital-wide analytics, all in '
        'one place.</div>',
        unsafe_allow_html=True,
    )
    st.markdown(ecg_pulse_svg(80), unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns([1, 1, 3])
    with c1:
        if st.button("🔐 Log In", use_container_width=True, type="primary"):
            go_to("login")
            st.rerun()
    with c2:
        if st.button("📝 Register", use_container_width=True):
            go_to("register")
            st.rerun()

    st.write("")
    doctor_count = _safe_count(doctor_service.list_doctors, only_active=True)
    specialty_count = _safe_count(specialty_service.list_specialties)
    s1, s2, s3, s4 = st.columns(4)
    for col, (value, label) in zip(
        (s1, s2, s3, s4),
        [
            (str(doctor_count), "Active Doctors"),
            (str(specialty_count), "Specialties"),
            ("531+", "Medicines in Pharmacy"),
            ("24/7", "AI Assistant Access"),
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
    st.markdown("### What's inside")
    rows = [_FEATURES[i:i + 3] for i in range(0, len(_FEATURES), 3)]
    for row in rows:
        cols = st.columns(len(row))
        for col, (icon, title, desc) in zip(cols, row):
            with col:
                st.markdown(
                    f"""<div class="glass-card" style="padding:1.1rem; height:100%;">
                        <div class="feature-icon">{icon}</div>
                        <div style="font-weight:700; font-family:var(--font-display); margin:0.3rem 0;">{title}</div>
                        <div style="color:var(--text-muted); font-size:0.9rem;">{desc}</div>
                    </div>""",
                    unsafe_allow_html=True,
                )
        st.write("")

    st.write("")
    st.caption(
        f"{APP_CONFIG.app_name} -- {APP_CONFIG.app_tagline}. "
        f"New here? Patients and Administrators can register directly; Doctor accounts "
        f"are created by an existing Administrator."
    )
