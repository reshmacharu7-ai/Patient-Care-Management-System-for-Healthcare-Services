"""
utils/session.py
-----------------
Thin wrapper around st.session_state so the rest of the app never
touches raw session-state keys directly. This is what gives us
role-based routing: exactly one of "admin" / "doctor" / "patient"
dashboards renders, based on the logged-in user's role.
"""

from __future__ import annotations

from typing import Optional

import streamlit as st

_DEFAULTS = {
    "page": "landing",       # landing | login | register | dashboard
    "auth_role_tab": "patient",  # which login/register tab is active
    "user": None,             # dict of the logged-in user, or None
}


def init_session_state() -> None:
    for key, default in _DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = default


def go_to(page: str) -> None:
    st.session_state["page"] = page


def log_in_user(user: dict) -> None:
    st.session_state["user"] = user
    st.session_state["page"] = "dashboard"


def log_out_user() -> None:
    st.session_state["user"] = None
    st.session_state["page"] = "landing"


def current_user() -> Optional[dict]:
    return st.session_state.get("user")


def is_authenticated() -> bool:
    return current_user() is not None


def current_role() -> Optional[str]:
    user = current_user()
    return user["role"] if user else None
