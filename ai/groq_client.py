"""
ai/groq_client.py
--------------------
Thin, cached wrapper around the Groq chat-completions API (OpenAI-
compatible). Every AI feature in the app (SmartCare AI for patients,
Doctor Insight AI for doctors) goes through get_chat_reply() so there
is exactly one place that knows how to talk to Groq, handle a missing
API key, and handle request failures gracefully.
"""

from __future__ import annotations

import logging

import streamlit as st

from config.settings import AI_CONFIG

logger = logging.getLogger(__name__)


@st.cache_resource(show_spinner=False)
def _get_client():
    from groq import Groq  # imported lazily so the app still runs without the package during setup

    if not AI_CONFIG.is_configured:
        return None
    return Groq(api_key=AI_CONFIG.groq_api_key)


def is_ai_available() -> bool:
    return AI_CONFIG.is_configured


def get_chat_reply(messages: list[dict], temperature: float = 0.4, max_tokens: int = 700) -> str:
    """messages: list of {"role": "system"|"user"|"assistant", "content": str}.
    Returns the assistant's reply text, or a friendly error string --
    never raises, so a flaky network call never crashes a dashboard."""
    if not AI_CONFIG.is_configured:
        return (
            "The AI Assistant isn't configured yet. Add a `GROQ_API_KEY` to your `.env` "
            "file (see README.md -> Phase 3 Setup) and restart the app to enable this feature."
        )

    client = _get_client()
    if client is None:
        return "AI Assistant is temporarily unavailable. Please try again shortly."

    try:
        response = client.chat.completions.create(
            model=AI_CONFIG.groq_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        logger.error("Groq API call failed: %s", exc)
        return (
            "I couldn't reach the AI service just now. This is usually a temporary network "
            f"issue or an invalid API key. (Details: {exc})"
        )


def get_tool_completion(
    messages: list[dict], tools: "list[dict] | None" = None, temperature: float = 0.2, max_tokens: int = 900
):
    """Phase 3.5 -- Groq's OpenAI-compatible tool/function-calling entry point.

    Unlike get_chat_reply(), this returns the raw response message object
    (not just text) so the caller can inspect `.tool_calls`. This is the
    ONLY place the app asks Groq to pick from a menu of predefined Python
    functions -- the model never sees the database and never writes SQL.

    If `tools` is empty/None, the request is sent WITHOUT a tools param at
    all (rather than an empty list, which some providers reject) -- this
    is how ai/agent.py forces a final, tool-free "salvage" answer once a
    conversation has already gathered enough tool results.

    Returns (message, error). `message` has `.content` and `.tool_calls`
    (mirroring the OpenAI/Groq SDK shape); `error` is a friendly string to
    show the user if the call failed, otherwise None. Never raises.
    """
    if not AI_CONFIG.is_configured:
        return None, (
            "The AI Assistant isn't configured yet. Add a `GROQ_API_KEY` to your `.env` "
            "file (see README.md -> Phase 3 Setup) and restart the app to enable this feature."
        )

    client = _get_client()
    if client is None:
        return None, "AI Assistant is temporarily unavailable. Please try again shortly."

    kwargs = dict(model=AI_CONFIG.groq_model, messages=messages, temperature=temperature, max_tokens=max_tokens)
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    try:
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message, None
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        logger.error("Groq tool-calling call failed: %s", exc)
        is_rate_limit = "429" in str(exc) or "rate_limit" in str(exc).lower()
        if is_rate_limit:
            return None, (
                "The AI service is getting a lot of requests right now (Groq's free-tier rate limit). "
                "Please wait about 20-30 seconds and try again."
            )
        return None, f"I couldn't reach the AI service just now. (Details: {exc})"
