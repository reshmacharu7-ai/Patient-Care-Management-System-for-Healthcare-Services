"""
utils/ui.py
-----------
Small, reusable Streamlit UI helpers so pages stay readable. Every
function here just returns/writes markup -- no business logic.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

CSS_PATH = Path(__file__).resolve().parent.parent / "assets" / "css" / "style.css"


def load_css() -> None:
    """Injects the global glassmorphism stylesheet once per render."""
    css_text = CSS_PATH.read_text(encoding="utf-8")
    st.markdown(f"<style>{css_text}</style>", unsafe_allow_html=True)


def ecg_pulse_svg(height: int = 90) -> str:
    """Returns the markup for the animated ECG signature line used on
    the hero section and dashboard headers."""
    return f"""
    <div class="ecg-wrap" style="height:{height}px;">
      <svg viewBox="0 0 1200 90" preserveAspectRatio="none" width="100%" height="100%">
        <polyline class="ecg-line" points="
          0,45 90,45 110,45 125,15 140,75 155,10 170,80 185,45 220,45
          320,45 340,45 355,15 370,75 385,10 400,80 415,45 450,45
          550,45 570,45 585,15 600,75 615,10 630,80 645,45 680,45
          780,45 800,45 815,15 830,75 845,10 860,80 875,45 910,45
          1010,45 1030,45 1045,15 1060,75 1075,10 1090,80 1105,45 1200,45
        "/>
      </svg>
    </div>
    """


def glass_card_open(extra_style: str = "") -> None:
    st.markdown(f'<div class="glass-card" style="{extra_style}">', unsafe_allow_html=True)


def glass_card_close() -> None:
    st.markdown("</div>", unsafe_allow_html=True)


def stat_card(value: str, label: str) -> str:
    return f"""
    <div class="glass-card stat-card">
      <div class="stat-value">{value}</div>
      <div class="stat-label">{label}</div>
    </div>
    """


def role_pill(role: str) -> str:
    colors = {"admin": "#8B5CF6", "doctor": "#22D3EE", "patient": "#34D399"}
    color = colors.get(role, "#8FA1B8")
    return (
        f'<span class="role-pill" style="color:{color};">'
        f'{role.upper()}</span>'
    )


def soft_divider() -> None:
    st.markdown('<hr class="divider-soft" />', unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Phase 3: accessibility (large-text mode for low-vision / senior users)
# --------------------------------------------------------------------------
def apply_accessibility_mode() -> None:
    """Reads st.session_state['large_text'] (set from the sidebar toggle in
    dashboard/common.py) and, if enabled, bumps the root font size app-wide.
    Safe to call on every page render -- it's a no-op when the flag is off."""
    if st.session_state.get("large_text"):
        st.markdown(
            "<style>html { font-size: 20px !important; } "
            "[data-testid='stChatMessage'] p { font-size: 1.15rem !important; }</style>",
            unsafe_allow_html=True,
        )


# --------------------------------------------------------------------------
# Phase 3: risk badge + AI/report widgets
# --------------------------------------------------------------------------
def risk_badge_html(risk_level: str, risk_score: float) -> str:
    css_class = {"Low": "risk-low", "Moderate": "risk-moderate", "High": "risk-high"}.get(
        risk_level, "risk-moderate"
    )
    return f'<span class="risk-badge {css_class}">⚡ {risk_level} Risk &middot; {risk_score}/100</span>'


def render_risk_card(risk: dict) -> None:
    from ai.prompts import RISK_MODEL_DISCLAIMER

    st.markdown(risk_badge_html(risk["risk_level"], risk["risk_score"]), unsafe_allow_html=True)
    if risk["top_factors"]:
        st.write("**Contributing factors:** " + ", ".join(risk["top_factors"]))
    else:
        st.write("**Contributing factors:** none flagged -- all tracked vitals are within normal range.")
    st.caption(f"🧠 {RISK_MODEL_DISCLAIMER}")


def render_chat_history(history: list[dict], assistant_avatar: str = "🤖", key_prefix: "str | None" = None) -> None:
    """Replays saved chat turns. When `key_prefix` is given (the chat
    tab's own key prefix, e.g. "pat_chat"), every ASSISTANT message also
    gets its own independent 🔊 Play/⏹ Stop speaker control (Milestone 4
    UI pass) -- not just the newest reply -- reading the currently
    selected chat language from that same `{key_prefix}_voice_lang`
    session key the language selector already writes to."""
    from utils.chat_extras import render_speaker_button

    lang = st.session_state.get(f"{key_prefix}_voice_lang", "en") if key_prefix else "en"
    for i, msg in enumerate(history):
        avatar = assistant_avatar if msg["role"] == "assistant" else "🧑"
        with st.chat_message(msg["role"], avatar=avatar):
            render_chat_attachment(msg.get("attachment_name"), msg.get("attachment_path"), msg.get("attachment_type"))
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and key_prefix:
                render_speaker_button(msg["content"], lang, widget_key=f"{key_prefix}_hist_{i}")


def render_chat_attachment(name: "str | None", path: "str | None", kind: "str | None") -> None:
    """Milestone 4 (Part 3): shows the file a chat message was sent with,
    so it stays visually attached to that turn forever -- across reruns,
    refreshes, and re-logins -- instead of only living in the upload
    widget's ephemeral buffer for one render."""
    if not name:
        return
    from pathlib import Path

    full_path = None
    if path:
        candidate = Path(__file__).resolve().parent.parent / path
        if candidate.exists():
            full_path = candidate

    if kind == "image" and full_path is not None:
        st.image(str(full_path), caption=f"📎 {name}", width=240)
    elif full_path is not None:
        st.markdown(f'<div class="chat-attachment-chip">📎 <b>{name}</b> (uploaded file)</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="chat-attachment-chip">📎 <b>{name}</b></div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Phase 3.5: Personalized AI Hospital Assistant -- chat UX helpers
# --------------------------------------------------------------------------
def time_based_greeting() -> str:
    from datetime import datetime

    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def render_chat_welcome(title: str, subtitle: str, name: str, examples: list[str]) -> None:
    """Animated glassmorphism welcome card shown before the first message
    in a chat tab (Task 11: animated welcome screen + time-based greeting)."""
    example_html = "".join(f'<div class="chat-example-chip">💬 {e}</div>' for e in examples)
    st.markdown(
        f"""
        <div class="chat-welcome-card">
          <div class="chat-welcome-icon">💓</div>
          <div class="chat-welcome-title">{time_based_greeting()}, {name} 👋</div>
          <div class="chat-welcome-sub">{title}</div>
          <div class="chat-welcome-desc">{subtitle}</div>
          <div class="chat-example-row">{example_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_quick_actions(actions: list[tuple[str, str]], key_prefix: str) -> "str | None":
    """Renders a row of quick-action chip buttons. `actions` is a list of
    (label_with_emoji, prompt_to_send) pairs. Returns the prompt text of
    whichever chip was clicked this run, or None (Task 12)."""
    st.markdown('<div class="chat-quick-actions-label">Quick actions</div>', unsafe_allow_html=True)
    cols = st.columns(len(actions))
    clicked_prompt = None
    for col, (label, prompt) in zip(cols, actions):
        with col:
            if st.button(label, key=f"{key_prefix}_{label}", use_container_width=True):
                clicked_prompt = prompt
    return clicked_prompt


def render_typing_indicator(placeholder, label: str = "Thinking") -> None:
    """Renders an animated three-dot 'typing' indicator into an
    st.empty() placeholder while the assistant is generating a reply."""
    placeholder.markdown(
        f"""
        <div class="typing-indicator">
          <span class="typing-label">{label}</span>
          <span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_booking_nudge(active: bool) -> None:
    """Small pulse-glow banner shown above the booking widget so it's
    obviously connected to what the assistant just said."""
    if active:
        st.markdown(
            '<div class="chat-booking-nudge">🩺 Let\'s get you booked in — fill out the steps below.</div>',
            unsafe_allow_html=True,
        )
