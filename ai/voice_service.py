"""
ai/voice_service.py
----------------------
Milestone 3: voice input/output for the chatbot (Sections 24-26 of the
brief), in English, Tamil, and Hindi.

Speech-to-text: reuses the SAME Groq API key/client the chatbot already
uses (ai/groq_client.py) -- Groq hosts OpenAI-compatible Whisper models,
so no second AI provider or API key is introduced.

Text-to-speech: uses gTTS (Google Translate's TTS endpoint). It's a thin,
dependency-light choice that reliably supports English/Tamil/Hindi and
needs no local model download -- the tradeoff is it requires internet
access at speak-time, same as the chatbot's Groq calls already do.

Both functions return (ok, payload_or_error) tuples and never raise --
a flaky network call here must not crash the chat tab.
"""

from __future__ import annotations

import io
import logging

import streamlit as st

from config.settings import AI_CONFIG

logger = logging.getLogger(__name__)

# Shown in the language selector on every chat tab (Section 26).
# "Auto-detect" omits the language hint entirely so Groq Whisper
# detects the spoken language itself -- handy when a user code-switches
# between English and Tamil/Hindi mid-sentence.
LANGUAGE_OPTIONS: dict[str, str] = {
    "Auto-detect": "",
    "English": "en",
    "தமிழ் (Tamil)": "ta",
    "हिन्दी (Hindi)": "hi",
}

# Groq's Whisper transcription endpoint accepts an ISO-639-1 language hint.
_WHISPER_MODEL = "whisper-large-v3-turbo"


def _client():
    from ai.groq_client import _get_client  # reuse the single cached Groq client

    return _get_client()


def transcribe_audio(audio_bytes: bytes, language: str = "en", filename: str = "speech.wav") -> tuple[bool, str]:
    """Speech -> text. `language` is an ISO-639-1 code ('en'/'ta'/'hi'),
    or '' for auto-detect. Returns (True, transcript) or
    (False, friendly_error) -- NEVER raises, so a flaky mic/network/API
    hiccup can't crash the chat tab."""
    if not AI_CONFIG.is_configured:
        return False, "Voice input needs the AI Assistant to be configured first (GROQ_API_KEY)."
    try:
        client = _client()
    except Exception:
        client = None
    if client is None:
        return False, "Voice input is temporarily unavailable. Please try again shortly."
    if not audio_bytes or len(audio_bytes) < 100:
        return False, "No audio was captured -- please check your microphone permission and try again."

    try:
        kwargs = {"file": (filename, audio_bytes), "model": _WHISPER_MODEL, "response_format": "text"}
        if language:
            kwargs["language"] = language
        result = client.audio.transcriptions.create(**kwargs)
        text = (result if isinstance(result, str) else getattr(result, "text", "")).strip()
        if not text:
            return False, "I couldn't make out any speech in that recording -- please try again."
        return True, text
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        logger.warning("Whisper transcription failed: %s", exc)
        msg = str(exc).lower()
        if "rate limit" in msg or "429" in msg:
            return False, "Voice transcription is rate-limited right now -- please wait a moment and try again, or type instead."
        return False, "Voice transcription failed -- please check your connection and try again, or type instead."


@st.cache_data(show_spinner=False, ttl=3600, max_entries=64)
def _synthesize_cached(text: str, lang: str) -> bytes:
    from gtts import gTTS

    buf = io.BytesIO()
    gTTS(text=text, lang=lang).write_to_fp(buf)
    return buf.getvalue()


def synthesize_speech(text: str, language: str = "en") -> tuple[bool, bytes | str]:
    """Text -> speech (MP3 bytes). Returns (True, mp3_bytes) or
    (False, friendly_error). Long replies are trimmed to keep playback
    snappy and avoid hammering the TTS endpoint with huge inputs.
    `language=""` (the "Auto-detect" input option) falls back to
    English for output, since spoken output needs one concrete
    language to render in."""
    if not text or not text.strip():
        return False, "Nothing to read aloud."
    try:
        clipped = text.strip()[:900]
        audio = _synthesize_cached(clipped, language or "en")
        return True, audio
    except Exception as exc:  # pragma: no cover
        logger.warning("gTTS synthesis failed: %s", exc)
        return False, "Voice playback isn't available right now -- please read the text response instead."
