"""
utils/chat_extras.py
------------------------
Milestone 3: the upload (Section 20-23), voice input/output (Section
24-26), and language selector controls shared by all three chat tabs
(Patient/SmartCare AI, Doctor/Doctor Insight AI, Admin/Admin AI).

--------------------------------------------------------------------
v3: attach + mic are now TRULY inside the box (no CSS, no popovers)
--------------------------------------------------------------------
Two earlier attempts (v1: CSS "fusing" a row above the input, v2: a
fixed-position mic FAB + a still-emulated attach popover) were both
workarounds for a real gap: this project's pinned Streamlit (1.40.2)
predates the native features needed.

  - `st.chat_input(accept_file=...)` -- a real, left-side, IN-BOX
    attach button -- was added in Streamlit 1.43.0.
  - `st.chat_input(accept_audio=...)` -- a real, right-side, IN-BOX
    mic button (click to record, click to stop, it's just there next
    to Send) -- was added in Streamlit 1.52.0.

`requirements.txt` is now pinned to Streamlit 1.55.0 (comfortably past
both), so `chat_input_with_attachment()` below just calls the ONE real
`st.chat_input(..., accept_file=..., accept_audio=...)` widget -- the
same widget ChatGPT/Claude-style boxes use, not a lookalike. Whatever
audio the user records is sent to `transcribe_audio()` (Groq) the
moment they hit the native Send arrow, and the resulting text becomes
the message -- exactly the "just speak, hit send, it transcribes"
flow that was asked for.

If someone runs this against an OLDER, un-upgraded Streamlit, this
file detects that (via `inspect.signature`, not a hard version check)
and falls back to the old popover-based 📎/🎤 controls above the
input, with a small caption suggesting `pip install --upgrade
streamlit` for the real thing -- it degrades, it never crashes.
--------------------------------------------------------------------
"""

from __future__ import annotations

import inspect
import logging
import time
import uuid
from pathlib import Path

import streamlit as st

from ai.voice_service import LANGUAGE_OPTIONS, transcribe_audio
from services.document_service import extract_text

logger = logging.getLogger(__name__)

# Milestone 4 (Part 3): where uploaded chat attachments are saved on disk so
# they can be redisplayed inline in the chat bubble after a rerun/refresh/
# re-login, instead of only living in the ephemeral Streamlit upload buffer.
_CHAT_UPLOAD_ROOT = Path(__file__).resolve().parent.parent / "assets" / "uploads" / "chat"
_IMAGE_EXTS = {"png", "jpg", "jpeg", "webp"}


def _save_attachment_to_disk(user_id: "int | str", filename: str, data: bytes) -> "tuple[str, str] | tuple[None, None]":
    """Saves an uploaded chat file under assets/uploads/chat/<user_id>/ with
    a collision-proof name. Returns (relative_path, kind) where kind is
    'image' or 'pdf', or (None, None) if it couldn't be saved (never raises
    -- a save failure should degrade to 'no persisted attachment', not crash
    the chat turn that already got its answer)."""
    try:
        ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else "bin"
        safe_stem = "".join(c for c in Path(filename or "file").stem if c.isalnum() or c in ("-", "_"))[:60] or "file"
        user_dir = _CHAT_UPLOAD_ROOT / str(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}_{safe_stem}.{ext}"
        dest = user_dir / unique_name
        dest.write_bytes(data)
        kind = "image" if ext in _IMAGE_EXTS else ("pdf" if ext == "pdf" else "file")
        return str(dest.relative_to(_CHAT_UPLOAD_ROOT.parent.parent)), kind
    except Exception:  # pragma: no cover - never let a disk hiccup break chat
        logger.exception("Could not persist chat attachment to disk")
        return None, None

_CHAT_INPUT_PARAMS = set(inspect.signature(st.chat_input).parameters)
_HAS_NATIVE_FILE = "accept_file" in _CHAT_INPUT_PARAMS
_HAS_NATIVE_AUDIO = "accept_audio" in _CHAT_INPUT_PARAMS
_HAS_AUDIO_INPUT = hasattr(st, "audio_input")   # legacy-fallback mic widget
_HAS_POPOVER = hasattr(st, "popover")           # legacy-fallback mic/attach container


def render_language_selector(key_prefix: str) -> str:
    """Compact language pill for the TOP-RIGHT of the chat panel header
    (call this once, near the tab's title, e.g. inside a
    `st.columns([5, 1.4])` with the title in the wide column and this
    in the narrow one). Sets and returns the ISO-639-1 code used by
    both the mic transcription and the 🔊 playback."""
    lang_key = f"{key_prefix}_voice_lang"
    lang_label = st.selectbox(
        "Language", list(LANGUAGE_OPTIONS.keys()), key=f"{key_prefix}_lang_select",
        label_visibility="collapsed",
    )
    st.session_state[lang_key] = LANGUAGE_OPTIONS[lang_label]
    return st.session_state[lang_key]


def chat_input_with_attachment(
    placeholder: str,
    key_prefix: str,
    allow_upload: bool = True,
    file_types: "list[str] | None" = None,
    user_id: "int | str | None" = None,
) -> dict:
    """Drop-in replacement for `st.chat_input(...)`. On Streamlit
    >=1.55 (this project's pin) it renders exactly ONE native widget
    with a real 📎 on the left and a real 🎤 on the right, inside the
    same rounded box -- not two separate controls. Read the returned
    dict instead of a plain string:

        extras = chat_input_with_attachment("Ask me anything…", key_prefix="pat_chat")
        prompt = extras["prompt"]

    Returns:
        {
          "prompt": str | None,        # typed text and/or the transcribed
                                        # voice message, ready to send
          "doc_context": str | None,   # extracted text of an attached file
          "doc_name": str | None,
          "language": str,             # ISO-639-1 code (from render_language_selector)
        }
    """
    file_types = file_types or ["pdf", "png", "jpg", "jpeg"]
    lang_key = f"{key_prefix}_voice_lang"
    doc_ctx_key = f"{key_prefix}_doc_context"
    doc_name_key = f"{key_prefix}_doc_name"
    pending_attach_key = f"{key_prefix}_pending_attach"
    st.session_state.setdefault(lang_key, "en")

    if st.session_state.get(doc_ctx_key):
        dc1, dc2 = st.columns([6, 1])
        with dc1:
            st.caption(f"📄 Document loaded: **{st.session_state.get(doc_name_key)}** -- ask me anything about it.")
        with dc2:
            if st.button("Clear", key=f"{key_prefix}_clear_doc", use_container_width=True):
                st.session_state[doc_ctx_key] = None
                st.session_state[doc_name_key] = None
                st.rerun()

    if _HAS_NATIVE_FILE or _HAS_NATIVE_AUDIO:
        prompt = _native_chat_input(
            placeholder, key_prefix, allow_upload, file_types, doc_ctx_key, doc_name_key, lang_key,
            pending_attach_key, user_id,
        )
    else:
        st.caption("💡 Attach/voice are shown above the box on this Streamlit version -- `pip install --upgrade streamlit` puts them inside it.")
        prompt = _legacy_chat_input(
            placeholder, key_prefix, allow_upload, doc_ctx_key, doc_name_key, lang_key, pending_attach_key, user_id,
        )

    # The persisted attachment (name/path/type) is only surfaced on the ONE
    # turn it was uploaded on -- pop it here so it attaches to this user
    # message and this message only, while doc_context (above) keeps
    # feeding the LLM on every follow-up question about the same file.
    pending_attach = st.session_state.pop(pending_attach_key, None) or {}

    return {
        "prompt": prompt,
        "doc_context": st.session_state.get(doc_ctx_key),
        "doc_name": st.session_state.get(doc_name_key),
        "language": st.session_state.get(lang_key, "en"),
        "attachment_name": pending_attach.get("name"),
        "attachment_path": pending_attach.get("path"),
        "attachment_type": pending_attach.get("type"),
    }


def _native_chat_input(
    placeholder: str, key_prefix: str, allow_upload: bool, file_types: list[str],
    doc_ctx_key: str, doc_name_key: str, lang_key: str, pending_attach_key: str, user_id,
) -> "str | None":
    kwargs = {}
    if _HAS_NATIVE_FILE and allow_upload:
        kwargs["accept_file"] = True
        kwargs["file_type"] = file_types
    if _HAS_NATIVE_AUDIO:
        kwargs["accept_audio"] = True

    result = st.chat_input(placeholder, key=f"{key_prefix}_native_input", **kwargs)
    if not result:
        return None

    typed_text = (getattr(result, "text", "") or "").strip() or None

    attached_file = None
    files = getattr(result, "files", None) or []
    if files:
        attached_file = files[0]
    if attached_file is not None:
        file_bytes = attached_file.getvalue()
        with st.spinner("Reading the attached file…"):
            try:
                extraction = extract_text(file_bytes, attached_file.name)
            except Exception as exc:  # never let a bad upload crash the tab
                extraction = None
                st.error(f"That file couldn't be read ({exc}). Please try a different one.")
        if extraction is not None:
            if extraction.success:
                st.session_state[doc_ctx_key] = extraction.text
                st.session_state[doc_name_key] = attached_file.name
                rel_path, kind = _save_attachment_to_disk(user_id or "anon", attached_file.name, file_bytes)
                st.session_state[pending_attach_key] = {
                    "name": attached_file.name, "path": rel_path, "type": kind,
                }
            else:
                st.error(extraction.message)

    voice_text = None
    audio = getattr(result, "audio", None)
    if audio is not None:
        with st.spinner("Transcribing…"):
            ok, text_or_err = transcribe_audio(
                audio.getvalue(), language=st.session_state.get(lang_key, "en"),
                filename=getattr(audio, "name", "speech.wav"),
            )
        if ok:
            voice_text = text_or_err
        else:
            st.warning(text_or_err)

    return " ".join(p for p in (typed_text, voice_text) if p) or None


# --------------------------------------------------------------------------
# Legacy fallback -- only used if the installed Streamlit predates the
# native accept_file/accept_audio features above (pre-1.43 / pre-1.52).
# --------------------------------------------------------------------------
def _legacy_chat_input(
    placeholder: str, key_prefix: str, allow_upload: bool,
    doc_ctx_key: str, doc_name_key: str, lang_key: str, pending_attach_key: str, user_id,
) -> "str | None":
    last_audio_key = f"{key_prefix}_last_audio_hash"
    pending_voice_key = f"{key_prefix}_pending_voice_text"

    cols = st.columns([0.6, 0.6, 8.8]) if allow_upload else st.columns([0.6, 9.4])
    idx = 0
    if allow_upload:
        with cols[idx]:
            _render_upload_icon_legacy(key_prefix, doc_ctx_key, doc_name_key, pending_attach_key, user_id)
        idx += 1
    with cols[idx]:
        _render_mic_icon_legacy(key_prefix, last_audio_key, pending_voice_key, lang_key)

    voice_prompt = None
    if st.session_state.get(pending_voice_key):
        voice_prompt = _render_voice_review_bar_legacy(key_prefix, pending_voice_key)

    typed = st.chat_input(placeholder)
    return typed or voice_prompt


def _render_upload_icon_legacy(
    key_prefix: str, doc_ctx_key: str, doc_name_key: str, pending_attach_key: str, user_id,
) -> None:
    if not _HAS_POPOVER:
        st.caption("📎 (upload needs a newer Streamlit)")
        return
    with st.popover("📎", use_container_width=False, help="Upload a prescription, lab report, or medicine photo"):
        st.caption("PDF, PNG, or JPG -- a prescription, lab report, or medicine photo.")
        up = st.file_uploader(
            "Upload", type=["pdf", "png", "jpg", "jpeg"], key=f"{key_prefix}_uploader", label_visibility="collapsed",
        )
        if up is not None and st.session_state.get(doc_name_key) != up.name:
            file_bytes = up.getvalue()
            with st.spinner("Reading the document…"):
                try:
                    result = extract_text(file_bytes, up.name)
                except Exception as exc:
                    result = None
                    st.error(f"That file couldn't be read ({exc}). Please try a different one.")
            if result is not None:
                if result.success:
                    st.session_state[doc_ctx_key] = result.text
                    st.session_state[doc_name_key] = up.name
                    rel_path, kind = _save_attachment_to_disk(user_id or "anon", up.name, file_bytes)
                    st.session_state[pending_attach_key] = {"name": up.name, "path": rel_path, "type": kind}
                    st.success(f"Loaded '{up.name}' -- ask me anything about it.")
                else:
                    st.error(result.message)


def _render_mic_icon_legacy(key_prefix: str, last_audio_key: str, pending_voice_key: str, lang_key: str) -> None:
    if not _HAS_AUDIO_INPUT or not _HAS_POPOVER:
        st.caption("🎤 (voice needs Streamlit ≥1.38 -- `pip install -U streamlit`)")
        return
    with st.popover("🎤", use_container_width=False, help="Speak your message"):
        st.caption("Click to record, then speak. Recording stops automatically when you pause.")
        try:
            audio = st.audio_input("Record", key=f"{key_prefix}_mic", label_visibility="collapsed")
        except Exception as exc:  # pragma: no cover
            st.warning(f"Microphone isn't available right now ({exc}). You can still type your message.")
            return
        if audio is not None:
            audio_bytes = audio.getvalue()
            audio_hash = hash(audio_bytes)
            if st.session_state.get(last_audio_key) != audio_hash:
                st.session_state[last_audio_key] = audio_hash
                with st.spinner("Transcribing…"):
                    ok, text_or_err = transcribe_audio(audio_bytes, language=st.session_state.get(lang_key, "en"))
                if ok:
                    st.session_state[pending_voice_key] = text_or_err
                    st.rerun()
                else:
                    st.warning(text_or_err)


def _render_voice_review_bar_legacy(key_prefix: str, pending_voice_key: str) -> "str | None":
    with st.container(border=True):
        st.caption("🎤 Heard this -- review or edit, then send:")
        edited = st.text_area(
            "Transcript", value=st.session_state[pending_voice_key], key=f"{key_prefix}_voice_edit",
            label_visibility="collapsed", height=80,
        )
        b1, b2 = st.columns([1, 1])
        with b1:
            send_clicked = st.button("✅ Send", key=f"{key_prefix}_voice_send", use_container_width=True, type="primary")
        with b2:
            discard_clicked = st.button("✕ Discard", key=f"{key_prefix}_voice_discard", use_container_width=True)
        if discard_clicked:
            st.session_state[pending_voice_key] = None
            st.rerun()
        if send_clicked and edited.strip():
            st.session_state[pending_voice_key] = None
            return edited.strip()
    return None


_LANGUAGE_NAMES = {"ta": "Tamil", "hi": "Hindi", "en": "English"}


def apply_response_language(message: str, language: "str | None") -> str:
    """Milestone 4 (Part 6): if the patient/doctor picked (or spoke in) \
    Tamil or Hindi, ask the model to reply in that language too, instead \
    of always answering in English regardless of the selected language. \
    A no-op for English/auto-detect -- English remains the default."""
    name = _LANGUAGE_NAMES.get((language or "").strip().lower())
    if not name or name == "English":
        return message
    return f"{message}\n\n[Please write your reply in {name}.]"


# Milestone 4 (UI pass): ISO-639-1 codes used elsewhere in this app -> BCP-47
# codes the browser's Web Speech API (speechSynthesis) expects. Falls back
# to US English for "Auto-detect" ('') since spoken OUTPUT needs one
# concrete language/voice to render in, even when input language detection
# is left open.
_SPEECH_SYNTH_LANG = {"": "en-US", "en": "en-US", "ta": "ta-IN", "hi": "hi-IN"}

# Unicode script ranges used to detect which language a reply is actually
# WRITTEN in, so playback matches the reply itself rather than whatever
# the language selector happened to be set to -- the selector controls
# speech-to-text input language and asks the LLM to reply in that
# language (see apply_response_language above), but the model can still
# answer in English (e.g. for an English-only medical term), and this is
# what makes speech output follow the real text every time.
_TAMIL_RANGE = (0x0B80, 0x0BFF)
_DEVANAGARI_RANGE = (0x0900, 0x097F)  # Hindi


def _detect_speech_lang(text: str, fallback_language: str) -> str:
    """Counts Tamil/Devanagari characters in the actual reply text and
    picks the matching voice language if EITHER script appears at all;
    otherwise falls back to English. Tamil and Devanagari are dedicated
    Unicode blocks used only for those scripts, so even a couple of
    characters is an unambiguous, reliable signal -- unlike Latin-script
    heuristics, there's essentially no false-positive risk here, so this
    deliberately does NOT require a large character count before
    switching voices. That's what makes a short Tamil phrase mixed with
    English medicine names/numbers (a very common shape for a medical
    reply) still get read in Tamil instead of silently falling through
    to English because the Tamil portion was "too small"."""
    tamil_count = sum(1 for ch in text if _TAMIL_RANGE[0] <= ord(ch) <= _TAMIL_RANGE[1])
    hindi_count = sum(1 for ch in text if _DEVANAGARI_RANGE[0] <= ord(ch) <= _DEVANAGARI_RANGE[1])
    if tamil_count and tamil_count >= hindi_count:
        return "ta-IN"
    if hindi_count:
        return "hi-IN"
    # No Tamil/Devanagari characters at all -- this is a genuinely English
    # (or English-with-numbers/medical-terms) reply, so speak it in
    # English even if Tamil/Hindi is still selected in the picker, rather
    # than reading English text with a mismatched voice/accent.
    return "en-US"


def _speech_friendly_text(markdown_text: str) -> str:
    """Strips Markdown SYNTAX out of an assistant reply before it's
    spoken, so the speaker reads the words -- not the formatting
    characters. Structured answers (see the MEDICATION RESPONSE FORMAT
    in ai/prompts.py) are full of '#', '**', '|', and '-' that
    speechSynthesis otherwise reads aloud literally (the "dash dash"
    problem): '###  Medication Overview' was being read as "hash hash
    hash Medication Overview", and a table row like '| Strength | 200mg
    |' as "pipe Strength pipe 200mg pipe" -- or table divider rows like
    '|------|------|' purely as a string of "dash"es.
    """
    import re

    lines = markdown_text.splitlines()
    spoken_lines: list[str] = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # Markdown table divider row, e.g. "|------|:----:|" -- pure
        # formatting, never worth speaking at all.
        if re.fullmatch(r"[\s\|:\-]+", line):
            continue

        # Horizontal rule ("---", "***", "___") -- formatting only.
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", line):
            continue

        # Markdown table DATA row -- speak the cells as a short sentence
        # instead of reading the pipe characters.
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            cells = [c for c in cells if c]
            if cells:
                spoken_lines.append(", ".join(cells) + ".")
            continue

        # Heading markers ("### Medication Overview" -> "Medication Overview.")
        line = re.sub(r"^#{1,6}\s*", "", line)

        # Bullet/numbered list markers ("- ", "* ", "1. ") -> plain text.
        line = re.sub(r"^[\-\*\u2022]\s+", "", line)
        line = re.sub(r"^\d+[\.\)]\s+", "", line)

        # Bold/italic/inline-code markers -- keep the words, drop the symbols.
        line = re.sub(r"\*\*\*(.+?)\*\*\*", r"\1", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        line = re.sub(r"\*(.+?)\*", r"\1", line)
        line = re.sub(r"__(.+?)__", r"\1", line)
        line = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", line)  # single-underscore italics, e.g. _General info_
        line = re.sub(r"`([^`]+)`", r"\1", line)

        # Markdown links "[label](url)" -> just the label.
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)

        # Mid-sentence "--" (or longer) used as an em-dash-style separator
        # -- without this, speechSynthesis reads it literally as "dash
        # dash" instead of pausing naturally like a real em dash would.
        line = re.sub(r"\s+-{2,}\s+", ", ", line)
        line = re.sub(r"-{2,}", "", line)  # any remaining run of dashes (no surrounding spaces)

        if line:
            spoken_lines.append(line)

    spoken = " ".join(spoken_lines)
    spoken = re.sub(r"\s+", " ", spoken).strip()
    return spoken


def render_speaker_button(text: str, language: str = "", widget_key: str = "") -> None:
    """🔊 Play / ⏹ Stop for ONE assistant message, using the browser's
    built-in Web Speech API (`speechSynthesis`) instead of a server-side
    TTS call -- no GROQ/gTTS network round-trip, no Streamlit rerun on
    click (this is a self-contained `components.html` iframe with its own
    JS), and each call renders its own isolated button/state, so calling
    this once per assistant message (see utils/ui.py's
    `render_chat_history`) gives every message in the conversation an
    independent, simultaneously-usable speaker control -- not just the
    newest reply.

    `widget_key` doesn't need to be Streamlit-unique (components.html
    iframes are already isolated from each other and from the parent
    page); it's accepted for caller readability/debugging only.
    """
    if not text or not text.strip():
        return

    import json

    import streamlit.components.v1 as components

    spoken_text = _speech_friendly_text(text)
    if not spoken_text:
        return
    speech_lang = _detect_speech_lang(spoken_text, language)
    # Browsers can be unreliable/slow reading extremely long utterances in
    # one go; cap generously (roughly the length of a long chatbot answer)
    # rather than truncating a normal reply.
    text_json = json.dumps(spoken_text[:4000])
    lang_json = json.dumps(speech_lang)
    # json.dumps doesn't escape "</script>" -- if a chatbot answer or OCR'd
    # text ever literally contained that substring, it would prematurely
    # close this <script> tag when embedded in raw HTML below. Neutralize
    # it the standard way (split the "</" so the browser can't match the
    # closing tag, but the JS string still decodes to the exact same text).
    text_json = text_json.replace("</script", "<\\/script")

    html = f"""
<div id="ttsWrap-{widget_key}" style="font-family:'Inter',sans-serif;display:flex;align-items:center;">
  <button id="ttsBtn-{widget_key}" type="button" aria-label="Play this response aloud"
          style="background:linear-gradient(135deg, rgba(34,211,238,0.10), rgba(139,92,246,0.10));
                 border:1px solid rgba(255,255,255,0.18);
                 color:#F5F9FF;border-radius:999px;padding:5px 14px 5px 10px;font-size:0.82rem;
                 font-weight:500;cursor:pointer;transition:all .2s ease;
                 display:inline-flex;align-items:center;gap:7px;box-shadow:0 1px 6px rgba(0,0,0,0.15);">
    <span id="ttsIcon-{widget_key}" style="display:inline-flex;">🔊</span>
    <span id="ttsLabel-{widget_key}">Play response</span>
  </button>
  <span id="ttsErr-{widget_key}" style="font-size:0.76rem;color:#B7C6DC;margin-left:8px;"></span>
</div>
<style>
  #ttsBtn-{widget_key}:hover {{
    background: linear-gradient(135deg, rgba(34,211,238,0.22), rgba(139,92,246,0.22));
    border-color: rgba(34,211,238,0.5);
    transform: translateY(-1px);
    box-shadow: 0 3px 12px rgba(34,211,238,0.18);
  }}
  #ttsBtn-{widget_key}:active {{ transform: translateY(0); }}
  #ttsBtn-{widget_key}.ipcms-speaking {{
    background: linear-gradient(135deg, rgba(251,113,133,0.20), rgba(245,158,11,0.16));
    border-color: rgba(251,113,133,0.55);
  }}
  #ttsBtn-{widget_key}.ipcms-speaking #ttsIcon-{widget_key} {{
    animation: ipcms-tts-pulse-{widget_key} 1s ease-in-out infinite;
  }}
  @keyframes ipcms-tts-pulse-{widget_key} {{
    0%, 100% {{ opacity: 1; transform: scale(1); }}
    50% {{ opacity: 0.55; transform: scale(0.88); }}
  }}
</style>
<script>
(function() {{
  const btn = document.getElementById("ttsBtn-{widget_key}");
  const label = document.getElementById("ttsLabel-{widget_key}");
  const icon = document.getElementById("ttsIcon-{widget_key}");
  const err = document.getElementById("ttsErr-{widget_key}");
  const text = {text_json};
  const lang = {lang_json};

  if (!("speechSynthesis" in window)) {{
    btn.disabled = true;
    btn.style.opacity = "0.5";
    btn.style.cursor = "not-allowed";
    err.textContent = "Voice playback isn't supported in this browser.";
    return;
  }}

  let keepAlive = null;

  function reset() {{
    if (keepAlive) {{ clearInterval(keepAlive); keepAlive = null; }}
    icon.textContent = "🔊";
    label.textContent = "Play response";
    btn.classList.remove("ipcms-speaking");
  }}

  function stopSpeaking() {{
    window.speechSynthesis.cancel();
    reset();
  }}

  // Picks the most natural-sounding installed voice for the target
  // language instead of the browser's default (often a robotic
  // compatibility voice) -- prefers an online/"Natural"/"Google" voice
  // in the exact language, then any voice in that language, then any
  // voice sharing just the base language code (e.g. any "ta-*" for
  // "ta-IN" if the OS only ships a differently-tagged Tamil voice).
  function pickVoice(voices, targetLang) {{
    if (!voices || !voices.length) return null;
    const base = targetLang.split("-")[0];
    const exact = voices.filter(v => v.lang === targetLang);
    const sameBase = voices.filter(v => v.lang && v.lang.split("-")[0] === base);
    const pool = exact.length ? exact : sameBase;
    if (!pool.length) return null;
    const preferred = pool.find(v => /natural|neural|online|google/i.test(v.name));
    return preferred || pool[0];
  }}

  function speakWithVoices(voices) {{
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang;
    const voice = pickVoice(voices, lang);
    if (voice) {{
      utterance.voice = voice;
      err.textContent = "";
    }} else if (lang !== "en-US") {{
      // The requested language's voice genuinely isn't installed on this
      // device/browser -- speechSynthesis will otherwise silently read
      // the text with an unrelated default voice, which sounds like it's
      // "speaking in English" even though `lang` was set correctly. Say
      // so plainly instead of failing silently.
      err.textContent = "No " + lang + " voice is installed on this device -- playing with the default voice instead.";
    }}
    // Slightly under natural conversational pace reads more clearly for
    // medical information than the default rate, without sounding slow.
    utterance.rate = 0.95;
    utterance.pitch = 1.0;
    utterance.onend = reset;
    utterance.onerror = reset;

    window.speechSynthesis.speak(utterance);
    icon.textContent = "⏹";
    label.textContent = "Stop";
    btn.classList.add("ipcms-speaking");

    // Chrome has a long-standing bug where speechSynthesis silently stops
    // after ~15s of continuous speech unless paused/resumed periodically --
    // this keeps long chatbot answers reading all the way through.
    keepAlive = setInterval(function() {{
      if (window.speechSynthesis.speaking) {{
        window.speechSynthesis.pause();
        window.speechSynthesis.resume();
      }} else {{
        reset();
      }}
    }}, 9000);
  }}

  btn.addEventListener("click", function() {{
    // Toggle: if THIS button is mid-speech, clicking again stops it.
    if (btn.classList.contains("ipcms-speaking")) {{
      stopSpeaking();
      return;
    }}
    // A different message's speaker may be talking -- stop it first so
    // playback never overlaps between messages.
    window.speechSynthesis.cancel();

    // Voice list loads asynchronously in some browsers (notably Chrome on
    // first page load) -- getVoices() can return an empty array the very
    // first time it's called. Wait for the async voiceschanged event in
    // that case instead of speaking with no voice preference picked.
    let voices = window.speechSynthesis.getVoices();
    if (voices && voices.length) {{
      speakWithVoices(voices);
    }} else {{
      window.speechSynthesis.onvoiceschanged = function() {{
        speakWithVoices(window.speechSynthesis.getVoices());
      }};
    }}
  }});

  window.addEventListener("beforeunload", stopSpeaking);
}})();
</script>
"""
    components.html(html, height=38)


def augmented_message(prompt: str, doc_context: "str | None", doc_name: "str | None") -> str:
    """Folds the uploaded-document context into the message actually
    sent to the LLM (Section 23) -- the chat DISPLAY and saved history
    still show the user's plain original prompt; only the model call
    itself sees the extra context, so the chat transcript stays clean.

    Milestone 4 (Part 4): explicitly tells the model the text came from
    OCR/PDF extraction and may be a medicine label, and that it should
    identify + explain ANY medicine name it finds -- not just ones in the
    hospital pharmacy catalogue -- clearly labelled as general medication
    information when it isn't from the hospital's own database. This is
    what stops the "I can only explain hospital medicines" refusal.
    """
    if not doc_context:
        return prompt
    return (
        f"[The user attached a file named '{doc_name}'. The text below was extracted from it via OCR/PDF "
        f"parsing, so it may contain scan noise or garbled characters -- read past minor OCR errors, "
        f"including common look-alike mix-ups such as 0/O, 1/I/l, 5/S, and 8/B within a word (e.g. "
        f"\"ZEPT0L\" very likely means \"Zeptol\", \"RIVOTRlL\" very likely means \"Rivotril\"). Use the "
        f"surrounding context (strength/mg, tablet/CR/SR wording, other package text) to resolve which "
        f"reading makes a real medicine name. If it looks like a medicine strip/label/box, IDENTIFY THE "
        f"MEDICINE using your own general medical knowledge and answer using the MEDICATION DETAILS table "
        f"format from your instructions -- do this even if the medicine is NOT in the hospital pharmacy "
        f"catalogue and even if a pharmacy-lookup tool found nothing, clearly labelling that information as "
        f"general medication information rather than a hospital-specific or personal-prescription detail. "
        f"A pharmacy catalogue miss is NEVER a reason to refuse or to say the name couldn't be identified -- "
        f"it only means you should note the hospital doesn't stock it. Only say the medicine name couldn't "
        f"be identified with high confidence as an actual last resort, when the extracted text is genuinely "
        f"too sparse or scrambled for any real medicine name to be inferred even with the above corrections "
        f"-- and even then, name your best guess with a confidence caveat rather than a flat refusal, and "
        f"ask for a clearer photo or the name typed out.]\n\n"
        f"--- EXTRACTED TEXT START ---\n{doc_context}\n--- EXTRACTED TEXT END ---\n\n"
        f"User's question: {prompt}"
    )