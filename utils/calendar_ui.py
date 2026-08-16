"""
utils/calendar_ui.py
----------------------
Feature 6: a real Month / Week / Day appointment calendar, shared by
the Patient, Doctor and Admin portals (each just passes in a
differently-filtered event list). Pure HTML/CSS rendered through
st.markdown so it uses the app's existing glassmorphism theme
(assets/css/style.css) instead of pulling in a separate component
library.

Each event dict:
    {
        "date": date,
        "time": time | None,
        "title": str,        # e.g. "Dr. Rao" or patient name
        "subtitle": str,     # e.g. specialty
        "status": str,       # pending/confirmed/completed/cancelled
        "id": Any,
    }
"""

from __future__ import annotations

import calendar as _cal
from datetime import date, timedelta

import streamlit as st

STATUS_COLORS = {
    "pending": "#F59E0B",
    "confirmed": "#22D3EE",
    "completed": "#34D399",
    "cancelled": "#FB7185",
}

_WEEKDAY_HEADERS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]


def _status_dot(status: str) -> str:
    color = STATUS_COLORS.get(status, "#8FA1B8")
    return f'<span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:{color};margin-right:4px;"></span>'


def _event_chip(ev: dict) -> str:
    color = STATUS_COLORS.get(ev.get("status"), "#8FA1B8")
    time_str = ev["time"].strftime("%H:%M") if ev.get("time") else ""
    title = ev.get("title", "")
    return (
        f'<div style="background:{color}22; border-left:3px solid {color}; '
        f'border-radius:4px; padding:2px 5px; margin-bottom:3px; font-size:0.72rem; '
        f'color:#E8EEF7; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" '
        f'title="{title}">'
        f'<b>{time_str}</b> {title}</div>'
    )


def render_calendar(events: list[dict], key_prefix: str) -> None:
    """Renders the full Month/Week/Day calendar widget. Navigation is
    driven by st.session_state so it survives Streamlit reruns."""
    view_key = f"{key_prefix}_cal_view"
    date_key = f"{key_prefix}_cal_date"

    st.session_state.setdefault(view_key, "Month")
    st.session_state.setdefault(date_key, date.today())

    # ---- Toolbar: prev / next / today + view switch ----
    nav1, nav2, nav3, nav4 = st.columns([1, 1, 1.4, 2])
    with nav1:
        if st.button("◀", key=f"{key_prefix}_cal_prev", use_container_width=True):
            st.session_state[date_key] = _shift(st.session_state[date_key], st.session_state[view_key], -1)
    with nav2:
        if st.button("▶", key=f"{key_prefix}_cal_next", use_container_width=True):
            st.session_state[date_key] = _shift(st.session_state[date_key], st.session_state[view_key], 1)
    with nav3:
        if st.button("Today", key=f"{key_prefix}_cal_today", use_container_width=True):
            st.session_state[date_key] = date.today()
    with nav4:
        st.session_state[view_key] = st.selectbox(
            "View", ["Month", "Week", "Day"],
            index=["Month", "Week", "Day"].index(st.session_state[view_key]),
            key=f"{key_prefix}_cal_view_select", label_visibility="collapsed",
        )

    current = st.session_state[date_key]
    view = st.session_state[view_key]
    events_by_date: dict[date, list[dict]] = {}
    for ev in events:
        events_by_date.setdefault(ev["date"], []).append(ev)
    for day_events in events_by_date.values():
        day_events.sort(key=lambda e: e.get("time") or date.min)

    if view == "Month":
        _render_month(current, events_by_date, key_prefix)
    elif view == "Week":
        _render_week(current, events_by_date, key_prefix)
    else:
        _render_day(current, events_by_date)


def _shift(current: date, view: str, direction: int) -> date:
    if view == "Month":
        month = current.month + direction
        year = current.year
        if month < 1:
            month, year = 12, year - 1
        elif month > 12:
            month, year = 1, year + 1
        day = min(current.day, _cal.monthrange(year, month)[1])
        return date(year, month, day)
    if view == "Week":
        return current + timedelta(weeks=direction)
    return current + timedelta(days=direction)


def _render_month(current: date, events_by_date: dict, key_prefix: str) -> None:
    st.markdown(
        f'<div style="text-align:center; font-family:var(--font-display); '
        f'font-size:1.3rem; font-weight:700; margin:0.4rem 0;">{current.strftime("%B %Y")}</div>',
        unsafe_allow_html=True,
    )

    cal = _cal.Calendar(firstweekday=6)  # Sunday first, matches reference image
    weeks = cal.monthdatescalendar(current.year, current.month)

    header_cols = st.columns(7)
    for col, name in zip(header_cols, _WEEKDAY_HEADERS):
        col.markdown(
            f'<div style="text-align:center; color:var(--text-muted); font-size:0.75rem; font-weight:700;">{name}</div>',
            unsafe_allow_html=True,
        )

    for week in weeks:
        cols = st.columns(7)
        for col, day in zip(cols, week):
            is_today = day == date.today()
            in_month = day.month == current.month
            day_events = events_by_date.get(day, [])
            chips = "".join(_event_chip(e) for e in day_events[:3])
            more = f'<div style="font-size:0.68rem; color:var(--text-muted);">+{len(day_events)-3} more</div>' if len(day_events) > 3 else ""
            opacity = "1" if in_month else "0.35"
            border = "2px solid var(--accent-cyan)" if is_today else "1px solid rgba(255,255,255,0.06)"
            col.markdown(
                f'<div style="min-height:92px; border:{border}; border-radius:8px; padding:4px; '
                f'margin-bottom:4px; opacity:{opacity}; background:rgba(255,255,255,0.02);">'
                f'<div style="font-size:0.8rem; font-weight:700; color:{"var(--accent-cyan)" if is_today else "#E8EEF7"};">{day.day}</div>'
                f'{chips}{more}</div>',
                unsafe_allow_html=True,
            )

    _render_legend()


def _render_week(current: date, events_by_date: dict, key_prefix: str) -> None:
    start = current - timedelta(days=(current.weekday() + 1) % 7)  # back up to Sunday
    days = [start + timedelta(days=i) for i in range(7)]

    st.markdown(
        f'<div style="text-align:center; font-family:var(--font-display); font-size:1.15rem; '
        f'font-weight:700; margin:0.4rem 0;">{days[0].strftime("%d %b")} – {days[-1].strftime("%d %b %Y")}</div>',
        unsafe_allow_html=True,
    )

    cols = st.columns(7)
    for col, day in zip(cols, days):
        is_today = day == date.today()
        day_events = events_by_date.get(day, [])
        chips = "".join(_event_chip(e) for e in day_events) or '<div style="font-size:0.7rem; color:var(--text-muted);">No appointments</div>'
        border = "2px solid var(--accent-cyan)" if is_today else "1px solid rgba(255,255,255,0.06)"
        col.markdown(
            f'<div style="min-height:160px; border:{border}; border-radius:8px; padding:5px; '
            f'background:rgba(255,255,255,0.02);">'
            f'<div style="text-align:center; font-size:0.72rem; color:var(--text-muted); font-weight:700;">{_WEEKDAY_HEADERS[(day.weekday()+1)%7]}</div>'
            f'<div style="text-align:center; font-size:0.95rem; font-weight:700; margin-bottom:6px; color:{"var(--accent-cyan)" if is_today else "#E8EEF7"};">{day.day}</div>'
            f'{chips}</div>',
            unsafe_allow_html=True,
        )

    _render_legend()


def _render_day(current: date, events_by_date: dict) -> None:
    st.markdown(
        f'<div style="text-align:center; font-family:var(--font-display); font-size:1.2rem; '
        f'font-weight:700; margin:0.4rem 0;">{current.strftime("%A, %d %B %Y")}</div>',
        unsafe_allow_html=True,
    )
    day_events = events_by_date.get(current, [])
    if not day_events:
        st.info("No appointments scheduled for this day.")
        return
    for ev in day_events:
        color = STATUS_COLORS.get(ev.get("status"), "#8FA1B8")
        time_str = ev["time"].strftime("%I:%M %p") if ev.get("time") else "—"
        with st.container(border=True):
            st.markdown(
                f'{_status_dot(ev.get("status",""))}**{time_str}** — **{ev.get("title","")}**'
                + (f"  \n_{ev.get('subtitle','')}_" if ev.get("subtitle") else "")
                + f"  \n<span style='color:{color}; font-size:0.85rem;'>{(ev.get('status') or '').title()}</span>",
                unsafe_allow_html=True,
            )
    _render_legend()


def _render_legend() -> None:
    st.markdown(
        "".join(
            f'<span style="display:inline-flex; align-items:center; margin-right:14px; font-size:0.78rem; color:var(--text-muted);">'
            f'<span style="width:8px;height:8px;border-radius:50%;background:{color};display:inline-block;margin-right:4px;"></span>{status.title()}</span>'
            for status, color in STATUS_COLORS.items()
        ),
        unsafe_allow_html=True,
    )
