"""
graphs/analytics_charts.py
-----------------------------
Plotly figures for the Admin and Doctor "Analytics" tabs: appointment
volume over time, status distribution, specialty breakdown, and
doctor performance leaderboard. Inputs are the plain-dict lists
returned by services/appointment_service.py's analytics functions.
"""

from __future__ import annotations

import plotly.graph_objects as go

PAPER_BG = "rgba(0,0,0,0)"
PLOT_BG = "rgba(0,0,0,0)"
GRID_COLOR = "rgba(255,255,255,0.08)"
TEXT_COLOR = "#C7D2E0"

PALETTE = ["#22D3EE", "#8B5CF6", "#34D399", "#F59E0B", "#F472B6", "#60A5FA", "#F87171"]

STATUS_COLORS = {
    "pending": "#F59E0B",
    "confirmed": "#22D3EE",
    "completed": "#34D399",
    "cancelled": "#F87171",
}


def _base_layout(title: str, **overrides) -> dict:
    layout = dict(
        title=dict(text=title, font=dict(size=15, color=TEXT_COLOR, family="Inter, sans-serif")),
        paper_bgcolor=PAPER_BG,
        plot_bgcolor=PLOT_BG,
        font=dict(color=TEXT_COLOR, family="Inter, sans-serif"),
        margin=dict(l=40, r=20, t=50, b=40),
        height=340,
    )
    layout.update(overrides)
    return layout


def appointments_per_day_chart(data: list[dict]) -> go.Figure:
    x = [d["date"] for d in data]
    y = [d["count"] for d in data]

    fig = go.Figure(
        go.Bar(x=x, y=y, marker=dict(color="#22D3EE", line=dict(width=0)), name="Appointments")
    )
    fig.update_layout(
        **_base_layout(
            "Appointments per Day",
            xaxis=dict(gridcolor=GRID_COLOR, title="Date"),
            yaxis=dict(gridcolor=GRID_COLOR, title="Appointments"),
        )
    )
    return fig


def status_distribution_chart(data: list[dict]) -> go.Figure:
    if not data:
        fig = go.Figure()
        fig.update_layout(**_base_layout("Appointment Status"))
        fig.add_annotation(text="No appointments yet", showarrow=False, font=dict(color=TEXT_COLOR))
        return fig

    labels = [d["status"].title() for d in data]
    values = [d["count"] for d in data]
    colors = [STATUS_COLORS.get(d["status"], "#8FA1B8") for d in data]

    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.55,
            marker=dict(colors=colors, line=dict(color="#0B1220", width=2)),
            textfont=dict(color="#0B1220", size=13),
        )
    )
    fig.update_layout(**_base_layout("Appointment Status Distribution"))
    return fig


def specialty_breakdown_chart(data: list[dict]) -> go.Figure:
    if not data:
        fig = go.Figure()
        fig.update_layout(**_base_layout("Appointments by Specialty"))
        fig.add_annotation(text="No data yet", showarrow=False, font=dict(color=TEXT_COLOR))
        return fig

    data = sorted(data, key=lambda d: d["count"], reverse=True)
    labels = [d["specialty"] for d in data]
    values = [d["count"] for d in data]

    fig = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker=dict(color=PALETTE * (len(labels) // len(PALETTE) + 1)),
        )
    )
    fig.update_layout(
        **_base_layout(
            "Appointments by Specialty",
            xaxis=dict(gridcolor=GRID_COLOR, title="Appointments"),
            yaxis=dict(gridcolor=GRID_COLOR, autorange="reversed"),
        )
    )
    return fig


def doctor_performance_chart(data: list[dict]) -> go.Figure:
    if not data:
        fig = go.Figure()
        fig.update_layout(**_base_layout("Doctor Performance (Completed Appointments)"))
        fig.add_annotation(text="No completed appointments yet", showarrow=False, font=dict(color=TEXT_COLOR))
        return fig

    labels = [d["doctor_name"] for d in data]
    values = [d["completed"] for d in data]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            marker=dict(color="#8B5CF6"),
        )
    )
    fig.update_layout(
        **_base_layout(
            "Doctor Performance (Completed Appointments)",
            xaxis=dict(gridcolor=GRID_COLOR),
            yaxis=dict(gridcolor=GRID_COLOR, title="Completed"),
        )
    )
    return fig


# --------------------------------------------------------------------------
# Feature 7 / Feature 8: Prescription + Pharmacy analytics
# --------------------------------------------------------------------------
def prescriptions_per_day_chart(data: list[dict]) -> go.Figure:
    x = [d["date"] for d in data]
    y = [d["count"] for d in data]
    fig = go.Figure(go.Bar(x=x, y=y, marker=dict(color="#8B5CF6"), name="Prescriptions"))
    fig.update_layout(
        **_base_layout(
            "Prescriptions per Day",
            xaxis=dict(gridcolor=GRID_COLOR, title="Date"),
            yaxis=dict(gridcolor=GRID_COLOR, title="Prescriptions"),
        )
    )
    return fig


def most_prescribed_medicines_chart(data: list[dict]) -> go.Figure:
    if not data:
        fig = go.Figure()
        fig.update_layout(**_base_layout("Most Prescribed Medicines"))
        fig.add_annotation(text="No prescriptions yet", showarrow=False, font=dict(color=TEXT_COLOR))
        return fig
    data = sorted(data, key=lambda d: d["count"])
    labels = [d["medicine_name"] for d in data]
    values = [d["count"] for d in data]
    fig = go.Figure(
        go.Bar(x=values, y=labels, orientation="h", marker=dict(color=PALETTE * (len(labels) // len(PALETTE) + 1)))
    )
    fig.update_layout(
        **_base_layout(
            "Most Prescribed Medicines",
            xaxis=dict(gridcolor=GRID_COLOR, title="Times Prescribed"),
            yaxis=dict(gridcolor=GRID_COLOR),
            height=max(340, 28 * len(labels)),
        )
    )
    return fig


def medicine_category_chart(data: list[dict]) -> go.Figure:
    """data: list of {"category": str, "count": int} -- e.g. medicine stock by category."""
    if not data:
        fig = go.Figure()
        fig.update_layout(**_base_layout("Medicine Stock by Category"))
        fig.add_annotation(text="No medicines yet", showarrow=False, font=dict(color=TEXT_COLOR))
        return fig
    labels = [d["category"] for d in data]
    values = [d["count"] for d in data]
    fig = go.Figure(
        go.Pie(labels=labels, values=values, hole=0.5, marker=dict(colors=PALETTE * (len(labels) // len(PALETTE) + 1)))
    )
    fig.update_layout(**_base_layout("Medicine Stock by Category"))
    return fig


def top_doctors_chart(data: list[dict], value_key: str = "count", title: str = "Top Doctors") -> go.Figure:
    if not data:
        fig = go.Figure()
        fig.update_layout(**_base_layout(title))
        fig.add_annotation(text="No data yet", showarrow=False, font=dict(color=TEXT_COLOR))
        return fig
    labels = [d["doctor_name"] for d in data]
    values = [d[value_key] for d in data]
    fig = go.Figure(go.Bar(x=labels, y=values, marker=dict(color="#22D3EE")))
    fig.update_layout(**_base_layout(title, xaxis=dict(gridcolor=GRID_COLOR), yaxis=dict(gridcolor=GRID_COLOR)))
    return fig
