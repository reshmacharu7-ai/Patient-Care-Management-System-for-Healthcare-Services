"""
utils/report_renderer.py
----------------------------
Milestone 3, Section 25: "One Unified Report System" -- a single HTML
report engine shared by the Prescription report and the Patient Health
report, instead of two disconnected implementations. Both PDF (via
fpdf2, in services/prescription_pdf_service.py and
services/report_service.py) and this HTML renderer read from the exact
same dicts returned by the services layer, so the two formats can never
drift apart.

Charts are rendered with matplotlib, PNG, base64-embedded directly in
the HTML -- no extra dependency beyond matplotlib itself, and the HTML
is a single self-contained file that downloads/prints cleanly.

matplotlib is OPTIONAL. If it isn't installed, this module still
imports and every report still renders fully -- charts are simply
replaced with a "no chart available" note instead of crashing the
whole Pharmacy / SmartCare AI page (the exact failure mode this guard
fixes: `ModuleNotFoundError: No module named 'matplotlib'`). Run
`pip install matplotlib` (already listed in requirements.txt) to get
the trend sparklines.
"""

from __future__ import annotations

import base64
import io
from datetime import date

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _HAS_MATPLOTLIB = True
except ImportError:
    plt = None
    _HAS_MATPLOTLIB = False

BRAND = "#22D3EE"
DARK = "#0B1B2B"
MUTED = "#66798F"
ACCENT = "#8B5CF6"
ROSE = "#FB7185"
GREEN = "#34D399"


def _age_from_dob(dob) -> "int | None":
    if not dob:
        return None
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def chart_png_base64(records: list[dict], field: str, label: str, color: str = BRAND) -> "str | None":
    """Small trend sparkline for one vital across the patient's recorded
    history. Returns None (never a fabricated chart) if there isn't at
    least 2 data points for this field, OR if matplotlib isn't
    installed -- the caller shows 'No data available' / 'not enough
    data' instead, per the brief's explicit no-invented-data rule."""
    if not _HAS_MATPLOTLIB:
        return None
    points = [(r["recorded_at"], r[field]) for r in records if r.get(field) is not None and r.get("recorded_at")]
    points.sort(key=lambda p: p[0])
    if len(points) < 2:
        return None

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    fig, ax = plt.subplots(figsize=(5.2, 1.9), dpi=150)
    ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=3.5)
    ax.fill_between(xs, ys, min(ys) - (max(ys) - min(ys) or 1) * 0.15, color=color, alpha=0.08)
    ax.set_title(label, fontsize=10, fontweight="bold", color="#1B2733", loc="left")
    ax.tick_params(axis="both", labelsize=7, colors="#5A6B7D")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color("#D9E2EC")
    fig.autofmt_xdate(rotation=25)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _shell(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
    background: #F4F7FA; color: #1B2733; margin: 0; padding: 24px;
  }}
  .sheet {{
    max-width: 880px; margin: 0 auto; background: #FFFFFF; border-radius: 14px;
    box-shadow: 0 2px 18px rgba(20,30,48,0.08); overflow: hidden; border: 1px solid #E4EAF0;
  }}
  .hdr {{
    background: linear-gradient(120deg, {DARK}, #16324A);
    color: #fff; padding: 22px 28px;
  }}
  .hdr .brand {{ font-size: 22px; font-weight: 800; letter-spacing: .3px; }}
  .hdr .brand span {{ color: {BRAND}; }}
  .hdr .sub {{ font-size: 12.5px; color: #B9C7D6; margin-top: 2px; }}
  .hdr .doctag {{ display:inline-block; margin-top:10px; font-size:11px; font-weight:700;
                  background:rgba(255,255,255,0.12); padding:4px 10px; border-radius:20px; letter-spacing:.5px; }}
  .body {{ padding: 26px 28px; }}
  .section {{ margin-bottom: 22px; }}
  .section h3 {{
    font-size: 13px; text-transform: uppercase; letter-spacing: .6px; color: {ACCENT};
    border-bottom: 2px solid #EEF2F7; padding-bottom: 6px; margin: 0 0 12px 0;
  }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px 24px; font-size: 13.5px; }}
  .grid .lbl {{ color: {MUTED}; }}
  .grid .val {{ font-weight: 600; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.8px; }}
  th {{ background: {DARK}; color: #fff; text-align: left; padding: 8px 10px; font-size: 11.5px; }}
  td {{ padding: 8px 10px; border-bottom: 1px solid #EEF2F7; }}
  tr:nth-child(even) td {{ background: #F8FAFC; }}
  .pill {{ display:inline-block; padding:2px 9px; border-radius:20px; font-size:11px; font-weight:700; }}
  .pill.active {{ background:#DCFCE7; color:#15803D; }}
  .pill.expired {{ background:#F1F5F9; color:#64748B; }}
  .pill.cancelled {{ background:#FEE2E2; color:#B91C1C; }}
  .advice {{ background:#F5F3FF; border-left:4px solid {ACCENT}; padding: 12px 14px; border-radius: 6px; font-size:13.5px; }}
  .charts {{ display:grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
  .charts img {{ width:100%; border:1px solid #EEF2F7; border-radius:8px; background:#fff; }}
  .nodata {{ color: {MUTED}; font-style: italic; font-size: 12.5px; }}
  .foot {{ padding: 14px 28px 22px; color: {MUTED}; font-size: 11px; text-align:center; }}
  @media print {{ body {{ background:#fff; padding:0; }} .sheet {{ box-shadow:none; border:none; }} }}
</style>
</head>
<body>
  <div class="sheet">
    {body}
    <div class="foot">Generated by IPCMS+ &mdash; Integrated Patient Care Management System. For clinical decisions, consult a licensed physician.</div>
  </div>
</body>
</html>"""


# --------------------------------------------------------------------------
# Prescription report
# --------------------------------------------------------------------------
def prescription_html(rx: dict) -> str:
    age = _age_from_dob(rx.get("patient_dob"))
    status_class = {"active": "active", "expired": "expired", "cancelled": "cancelled"}.get(rx.get("status"), "expired")

    rows = "".join(
        f"""<tr>
            <td><b>{it['medicine_name']}</b></td>
            <td>{it.get('dosage') or '-'}</td>
            <td>{it.get('frequency') or '-'}</td>
            <td>{it.get('duration') or '-'}</td>
            <td>{it.get('quantity') or '-'}</td>
            <td>{it.get('timing') or '-'}</td>
            <td>{it.get('instructions') or '-'}</td>
        </tr>"""
        for it in rx.get("items", [])
    )
    if not rows:
        rows = '<tr><td colspan="7" class="nodata">No medicines on this prescription.</td></tr>'

    advice_html = ""
    if rx.get("advice"):
        advice_text = rx["advice"]
        advice_html = (
            '<div class="section"><h3>Doctor\u2019s Advice</h3>'
            f'<div class="advice">{advice_text}</div></div>'
        )

    notes_html = ""
    if rx.get("doctor_notes"):
        notes_text = rx["doctor_notes"]
        notes_html = f'<div class="section"><h3>Additional Notes</h3><div>{notes_text}</div></div>'

    body = f"""
    <div class="hdr">
      <div class="brand">IPCMS<span>+</span></div>
      <div class="sub">Integrated Patient Care Management System &mdash; Electronic Prescription</div>
      <div class="doctag">{(rx.get('status') or 'active').upper()}</div>
    </div>
    <div class="body">
      <div class="section grid">
        <div><span class="lbl">Prescription ID:</span> <span class="val">{rx.get('code') or '-'}</span></div>
        <div><span class="lbl">Date:</span> <span class="val">{rx['issued_at'].strftime('%d %b %Y') if rx.get('issued_at') else '-'}</span></div>
        <div><span class="lbl">Patient:</span> <span class="val">{rx.get('patient_name', '-')}</span></div>
        <div><span class="lbl">Doctor:</span> <span class="val">Dr. {rx.get('doctor_name', '-')} ({rx.get('specialty_name') or 'General'})</span></div>
        <div><span class="lbl">Gender / Age:</span> <span class="val">{rx.get('patient_gender') or '-'} / {age if age is not None else '-'}</span></div>
        <div><span class="lbl">Valid Until:</span> <span class="val">{rx['valid_until'].strftime('%d %b %Y') if rx.get('valid_until') else '-'}</span></div>
        <div><span class="lbl">Phone:</span> <span class="val">{rx.get('patient_phone') or '-'}</span></div>
      </div>

      <div class="section">
        <h3>Diagnosis</h3>
        <div>{rx.get('diagnosis') or '<span class="nodata">Not recorded.</span>'}</div>
      </div>

      <div class="section">
        <h3>Medication</h3>
        <table>
          <tr><th>Medicine</th><th>Dosage</th><th>Frequency</th><th>Duration</th><th>Qty</th><th>Timing</th><th>Instructions</th></tr>
          {rows}
        </table>
      </div>

      {advice_html}
      {notes_html}
    </div>
    """
    return _shell(f"Prescription {rx.get('code') or ''} — IPCMS+", body)


# --------------------------------------------------------------------------
# Patient health report
# --------------------------------------------------------------------------
def health_report_html(
    patient: dict,
    records: list[dict],
    prescriptions: "list[dict] | None" = None,
    appointments: "list[dict] | None" = None,
    risk: "dict | None" = None,
) -> str:
    prescriptions = prescriptions or []
    appointments = appointments or []
    age = _age_from_dob(patient.get("dob"))
    latest = records[0] if records else {}

    vitals_grid = "".join(
        f'<div><span class="lbl">{label}:</span> <span class="val">{latest.get(field) if latest.get(field) is not None else "No data available"}{unit}</span></div>'
        for label, field, unit in [
            ("Heart Rate", "heart_rate", " bpm"), ("Blood Pressure", "blood_pressure", ""),
            ("SpO\u2082", "pulse_oximetry", "%"), ("Ejection Fraction", "ejection_fraction", "%"),
            ("Troponin", "troponin", ""), ("Cardiac Output", "cardiac_output", " L/min"),
        ]
    )

    charts_html = ""
    for field, label, color in [
        ("heart_rate", "Heart Rate Trend (bpm)", BRAND), ("pulse_oximetry", "SpO\u2082 Trend (%)", GREEN),
        ("ejection_fraction", "Ejection Fraction Trend (%)", ACCENT),
    ]:
        png = chart_png_base64(records, field, label, color)
        if png:
            charts_html += f'<img src="data:image/png;base64,{png}" alt="{label}">'
    if not charts_html:
        if not _HAS_MATPLOTLIB:
            charts_html = '<div class="nodata">Chart rendering needs the matplotlib package (pip install matplotlib) -- the rest of this report is unaffected.</div>'
        else:
            charts_html = '<div class="nodata">Not enough historical data yet to plot a trend (need 2+ recorded visits).</div>'

    history_rows = "".join(
        f"""<tr>
            <td>{r['recorded_at'].strftime('%d %b %Y') if r.get('recorded_at') else '-'}</td>
            <td>{r.get('heart_rate') if r.get('heart_rate') is not None else '-'}</td>
            <td>{r.get('blood_pressure') or '-'}</td>
            <td>{r.get('pulse_oximetry') if r.get('pulse_oximetry') is not None else '-'}</td>
            <td>{r.get('ejection_fraction') if r.get('ejection_fraction') is not None else '-'}</td>
            <td>{(r.get('diagnosis') or '-')[:60]}</td>
        </tr>"""
        for r in records
    ) or '<tr><td colspan="6" class="nodata">No health records on file.</td></tr>'

    rx_rows = "".join(
        f"""<tr>
            <td>{p['code']}</td><td>{p['issued_at'].strftime('%d %b %Y') if p.get('issued_at') else '-'}</td>
            <td>Dr. {p.get('doctor_name','-')}</td><td>{p.get('diagnosis') or '-'}</td>
            <td>{', '.join(i['medicine_name'] for i in p.get('items', [])) or '-'}</td>
            <td><span class="pill {p.get('status','expired')}">{(p.get('status') or '-').title()}</span></td>
        </tr>"""
        for p in prescriptions
    ) or '<tr><td colspan="6" class="nodata">No prescriptions on file.</td></tr>'

    appt_rows = "".join(
        f"""<tr>
            <td>{a['scheduled_date'].strftime('%d %b %Y') if a.get('scheduled_date') else '-'}</td>
            <td>Dr. {a.get('doctor_name','-')}</td><td>{a.get('specialty_name') or '-'}</td>
            <td>{(a.get('status') or '-').title()}</td>
        </tr>"""
        for a in appointments[:10]
    ) or '<tr><td colspan="4" class="nodata">No appointments on file.</td></tr>'

    risk_html = ""
    if risk:
        risk_html = f"""
        <div class="section">
          <h3>ML Risk Screening</h3>
          <div>Risk level: <b>{risk['risk_level']}</b> &mdash; Score {risk['risk_score']}/100</div>
          <div class="nodata">Screening model trained on synthetic data for this student project &mdash; a decision-support demo, not a validated diagnostic tool.</div>
        </div>"""

    body = f"""
    <div class="hdr">
      <div class="brand">IPCMS<span>+</span></div>
      <div class="sub">Integrated Patient Care Management System &mdash; Patient Health Report</div>
    </div>
    <div class="body">
      <div class="section grid">
        <div><span class="lbl">Name:</span> <span class="val">{patient.get('full_name','-')}</span></div>
        <div><span class="lbl">Patient ID:</span> <span class="val">#{patient.get('id',0):05d}</span></div>
        <div><span class="lbl">Gender / Age:</span> <span class="val">{patient.get('gender') or '-'} / {age if age is not None else '-'}</span></div>
        <div><span class="lbl">Phone:</span> <span class="val">{patient.get('phone') or '-'}</span></div>
      </div>

      <div class="section">
        <h3>Latest Vitals</h3>
        <div class="grid">{vitals_grid}</div>
      </div>

      <div class="section">
        <h3>Health Trends</h3>
        <div class="charts">{charts_html}</div>
      </div>

      {risk_html}

      <div class="section">
        <h3>Health Record History</h3>
        <table><tr><th>Date</th><th>HR</th><th>BP</th><th>SpO\u2082</th><th>EF%</th><th>Diagnosis</th></tr>{history_rows}</table>
      </div>

      <div class="section">
        <h3>Prescription History</h3>
        <table><tr><th>Code</th><th>Date</th><th>Doctor</th><th>Diagnosis</th><th>Medicines</th><th>Status</th></tr>{rx_rows}</table>
      </div>

      <div class="section">
        <h3>Appointment History</h3>
        <table><tr><th>Date</th><th>Doctor</th><th>Specialty</th><th>Status</th></tr>{appt_rows}</table>
      </div>
    </div>
    """
    return _shell(f"Health Report — {patient.get('full_name','')} — IPCMS+", body)


def render_preview(html: str, height: int = 720) -> None:
    """Renders the report as a real visual preview inside Streamlit --
    never dumps raw HTML source to the user."""
    import streamlit.components.v1 as components

    components.html(html, height=height, scrolling=True)