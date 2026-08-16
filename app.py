"""
app.py
------
IPCMS+ -- main entry point.

Run with:
    streamlit run app.py

This file only does routing: it initialises the DB, initialises
session state, loads the global stylesheet, and then renders exactly
one screen based on st.session_state["page"] / the logged-in user's
role. All real page content lives in views/ and dashboard/.
"""

from __future__ import annotations

import streamlit as st

from config.settings import APP_CONFIG
from database.db import init_database
from utils.session import current_role, init_session_state, is_authenticated
from utils.ui import apply_accessibility_mode, load_css

st.set_page_config(
    page_title=APP_CONFIG.app_name,
    page_icon="❤️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def bootstrap() -> None:
    init_session_state()
    load_css()
    apply_accessibility_mode()
    try:
        init_database()
    except Exception as exc:
        st.error(
            "Could not connect to MySQL. Check your `.env` file "
            "(DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD) "
            f"and confirm the server is running.\n\nDetails: {exc}"
        )
        st.stop()


def route() -> None:
    # Logged-in users always go to their role's dashboard, regardless
    # of what "page" happens to say -- this is what makes role-based
    # routing airtight against stale session state.
    if is_authenticated():
        role = current_role()
        if role == "admin":
            from dashboard.admin import render_admin_dashboard
            render_admin_dashboard()
        elif role == "doctor":
            from dashboard.doctor import render_doctor_dashboard
            render_doctor_dashboard()
        else:
            from dashboard.patient import render_patient_dashboard
            render_patient_dashboard()
        return

    page = st.session_state["page"]
    if page == "login":
        from views.auth import render_login_page
        render_login_page()
    elif page == "register":
        from views.auth import render_register_page
        render_register_page()
    else:
        from views.landing import render_landing_page
        render_landing_page()


def main() -> None:
    bootstrap()
    route()


if __name__ == "__main__":
    main()
