"""
graphs/health_charts.py
--------------------------
Plotly figures for a single patient's vitals over time. Every function
takes the plain-dict trend data returned by
services.health_record_service.trend_data() and returns a
plotly.graph_objects.Figure styled to match the dark glassmorphism
theme -- render with st.plotly_chart(fig, use_container_width=True).
"""

from __future__ import annotations

import plotly.graph_objects as go

PAPER_BG = "rgba(0,0,0,0)"
PLOT_BG = "rgba(0,0,0,0)"
GRID_COLOR = "rgba(255,255,255,0.08)"
TEXT_COLOR = "#C7D2E0"
LINE_COLOR = "#22D3EE"
FILL_COLOR = "rgba(34, 211, 238, 0.12)"

FIELD_LABELS = {
    "heart_rate": ("Heart Rate", "bpm"),
    "troponin": ("Troponin", "ng/mL"),
    "ejection_fraction": ("Ejection Fraction", "%"),
    "cardiac_output": ("Cardiac Output", "L/min"),
    "pulse_oximetry": ("SpO₂", "%"),
}


def _base_layout(title: str, y_label: str) -> dict:
    return dict(
        title=dict(text=title, font=dict(size=15, color=TEXT_COLOR, family="Inter, sans-serif")),
        paper_bgcolor=PAPER_BG,
        plot_bgcolor=PLOT_BG,
        font=dict(color=TEXT_COLOR, family="Inter, sans-serif"),
        margin=dict(l=40, r=20, t=50, b=40),
        xaxis=dict(gridcolor=GRID_COLOR, showgrid=True, title="Date"),
        yaxis=dict(gridcolor=GRID_COLOR, showgrid=True, title=y_label),
        height=320,
        hovermode="x unified",
    )


def vitals_trend_chart(trend: list[dict], field: str) -> go.Figure:
    """Single-metric trend line for one vital field."""
    label, unit = FIELD_LABELS.get(field, (field.replace("_", " ").title(), ""))

    fig = go.Figure()
    if not trend:
        fig.update_layout(**_base_layout(f"{label} Trend", unit))
        fig.add_annotation(
            text="No readings recorded yet",
            showarrow=False,
            font=dict(color=TEXT_COLOR, size=13),
        )
        return fig

    x = [r["recorded_at"] for r in trend]
    y = [r["value"] for r in trend]

    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="lines+markers",
            line=dict(color=LINE_COLOR, width=3, shape="spline"),
            marker=dict(size=7, color=LINE_COLOR, line=dict(width=1, color="#0B1220")),
            fill="tozeroy",
            fillcolor=FILL_COLOR,
            name=label,
        )
    )
    fig.update_layout(**_base_layout(f"{label} Trend", unit))
    return fig


def vitals_overview_grid(trend_by_field: dict[str, list[dict]]) -> go.Figure:
    """Combined small-multiples figure (2x3 grid) for a quick glance at
    all tracked vitals at once. `trend_by_field` maps field -> trend list."""
    from plotly.subplots import make_subplots

    fields = list(FIELD_LABELS.keys())
    fig = make_subplots(
        rows=2,
        cols=3,
        subplot_titles=[FIELD_LABELS[f][0] for f in fields],
    )

    for i, field in enumerate(fields):
        row, col = divmod(i, 3)
        trend = trend_by_field.get(field, [])
        x = [r["recorded_at"] for r in trend]
        y = [r["value"] for r in trend]
        fig.add_trace(
            go.Scatter(
                x=x,
                y=y,
                mode="lines+markers",
                line=dict(color=LINE_COLOR, width=2),
                marker=dict(size=5, color=LINE_COLOR),
                showlegend=False,
            ),
            row=row + 1,
            col=col + 1,
        )

    fig.update_layout(
        paper_bgcolor=PAPER_BG,
        plot_bgcolor=PLOT_BG,
        font=dict(color=TEXT_COLOR, family="Inter, sans-serif", size=11),
        height=440,
        margin=dict(l=30, r=20, t=40, b=30),
    )
    fig.update_xaxes(gridcolor=GRID_COLOR, showgrid=True)
    fig.update_yaxes(gridcolor=GRID_COLOR, showgrid=True)
    return fig
