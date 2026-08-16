"""
machine_learning/risk_model.py
---------------------------------
A small, self-contained cardiac risk-screening model for the Phase 3
"AI / ML" requirement. There is no public patient dataset wired into
this project, so the model is trained at process start on a
medically-plausible SYNTHETIC dataset generated from clinical normal
ranges (a common, honest approach for a student project): each
synthetic patient's risk label is derived from how far their vitals
sit outside normal ranges, plus noise, and a scikit-learn Logistic
Regression pipeline is fit on top of that.

This is a decision-support DEMO, not a validated diagnostic tool --
see ai.prompts.RISK_MODEL_DISCLAIMER, which is shown next to every
score in the UI.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import streamlit as st

FEATURE_ORDER = (
    "heart_rate", "systolic_bp", "troponin", "ejection_fraction", "cardiac_output", "pulse_oximetry", "age",
)

NORMAL_RANGES = {
    "heart_rate": (60, 100),
    "systolic_bp": (90, 130),
    "troponin": (0.0, 0.04),
    "ejection_fraction": (50, 70),
    "cardiac_output": (4.0, 8.0),
    "pulse_oximetry": (95, 100),
}

FRIENDLY_NAMES = {
    "heart_rate": "Heart Rate",
    "systolic_bp": "Systolic BP",
    "troponin": "Troponin",
    "ejection_fraction": "Ejection Fraction",
    "cardiac_output": "Cardiac Output",
    "pulse_oximetry": "SpO2",
}


def _generate_synthetic_dataset(n: int = 4000, seed: int = 42):
    rng = np.random.default_rng(seed)

    age = rng.integers(18, 90, n).astype(float)
    heart_rate = rng.normal(75, 15, n).clip(40, 180)
    systolic_bp = rng.normal(122, 18, n).clip(80, 220)
    troponin = rng.exponential(0.05, n).clip(0, 5)
    ejection_fraction = rng.normal(58, 12, n).clip(15, 80)
    cardiac_output = rng.normal(5.2, 1.1, n).clip(2, 9)
    pulse_ox = rng.normal(97, 2.5, n).clip(80, 100)

    severity = (
        0.02 * np.clip(heart_rate - 70, 0, None)
        + 0.03 * np.clip(systolic_bp - 130, 0, None)
        + 8.0 * np.clip(troponin - 0.04, 0, None)
        + 0.05 * np.clip(50 - ejection_fraction, 0, None)
        + 0.4 * np.clip(5.0 - cardiac_output, 0, None)
        + 0.3 * np.clip(95 - pulse_ox, 0, None)
        + 0.02 * np.clip(age - 50, 0, None)
    )
    noise = rng.normal(0, 0.35, n)
    label = ((severity + noise) > np.percentile(severity, 65)).astype(int)

    X = np.column_stack([heart_rate, systolic_bp, troponin, ejection_fraction, cardiac_output, pulse_ox, age])
    return X, label


@st.cache_resource(show_spinner=False)
def _get_model():
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    X, y = _generate_synthetic_dataset()
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    model.fit(X, y)
    return model


def _parse_systolic(blood_pressure: Optional[str]) -> float:
    try:
        return float(str(blood_pressure).split("/")[0].strip())
    except (ValueError, AttributeError, IndexError):
        return 122.0


def predict_risk(
    heart_rate: Optional[float] = None,
    blood_pressure: Optional[str] = None,
    troponin: Optional[float] = None,
    ejection_fraction: Optional[float] = None,
    cardiac_output: Optional[float] = None,
    pulse_oximetry: Optional[float] = None,
    age: Optional[float] = None,
) -> dict:
    """Returns {risk_score (0-100), risk_level, top_factors: [str]}."""
    values = {
        "heart_rate": heart_rate if heart_rate is not None else 75,
        "systolic_bp": _parse_systolic(blood_pressure) if blood_pressure else 122.0,
        "troponin": troponin if troponin is not None else 0.02,
        "ejection_fraction": ejection_fraction if ejection_fraction is not None else 60,
        "cardiac_output": cardiac_output if cardiac_output is not None else 5.2,
        "pulse_oximetry": pulse_oximetry if pulse_oximetry is not None else 97,
        "age": age if age is not None else 50,
    }

    model = _get_model()
    X = np.array([[values[f] for f in FEATURE_ORDER]])
    proba = float(model.predict_proba(X)[0][1])
    risk_score = round(proba * 100, 1)

    if risk_score < 33:
        level = "Low"
    elif risk_score < 66:
        level = "Moderate"
    else:
        level = "High"

    factors = []
    for key, (lo, hi) in NORMAL_RANGES.items():
        if values[key] < lo or values[key] > hi:
            factors.append(FRIENDLY_NAMES[key])

    return {"risk_score": risk_score, "risk_level": level, "top_factors": factors}


def predict_risk_from_latest(patient_id: int) -> Optional[dict]:
    """Convenience wrapper: pulls the patient's latest health record
    (and age, if known) and scores it. Returns None if there's no
    record to score yet."""
    from services.health_record_service import latest_for_patient
    from services.patient_service import get_patient

    latest = latest_for_patient(patient_id)
    if not latest:
        return None

    patient = get_patient(patient_id)
    age = None
    if patient and patient.get("dob"):
        from datetime import date

        dob = patient["dob"]
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    return predict_risk(
        heart_rate=latest["heart_rate"],
        blood_pressure=latest["blood_pressure"],
        troponin=latest["troponin"],
        ejection_fraction=latest["ejection_fraction"],
        cardiac_output=latest["cardiac_output"],
        pulse_oximetry=latest["pulse_oximetry"],
        age=age,
    )
