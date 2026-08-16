"""
services/document_service.py
-------------------------------
Milestone 3: text extraction for the chatbot's upload feature (Section
20-23 of the brief). Two independent extraction paths:

  - PDF  -> pdfplumber (pure-Python, no system binary required)
  - Image -> pytesseract OCR (requires the Tesseract OCR *engine* to be
    installed separately on the machine -- pytesseract is just a thin
    Python wrapper around that binary. See README "Milestone 3 Setup"
    for the one-time Windows install step; this module degrades to a
    friendly error instead of crashing if the binary isn't found.)

Nothing here talks to the LLM or the database -- it only turns bytes
into plain text, which ai/agent.py then folds into the conversation as
temporary context (never permanently stored, per the brief).
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

MAX_CHARS = 6000  # keep extracted text bounded so it fits comfortably in an LLM prompt


@dataclass
class ExtractionResult:
    success: bool
    text: str = ""
    message: str = ""
    truncated: bool = False


def extract_text_from_pdf(file_bytes: bytes) -> ExtractionResult:
    try:
        import pdfplumber
    except ImportError:
        return ExtractionResult(False, message="PDF reading isn't available (pdfplumber isn't installed).")

    try:
        chunks: list[str] = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages[:15]:  # cap runaway multi-hundred-page uploads
                text = page.extract_text() or ""
                if text.strip():
                    chunks.append(text.strip())
        full = "\n\n".join(chunks).strip()
        if not full:
            return ExtractionResult(
                False,
                message="I couldn't find any selectable text in that PDF -- it may be a scanned "
                        "image. Try uploading it as a PNG/JPG instead so I can run OCR on it.",
            )
        truncated = len(full) > MAX_CHARS
        return ExtractionResult(True, text=full[:MAX_CHARS], truncated=truncated)
    except Exception as exc:  # pragma: no cover - surfaced to the user, not the app
        logger.exception("PDF extraction failed")
        return ExtractionResult(False, message=f"That PDF couldn't be read ({exc}). Please try a different file.")


def _configure_tesseract_cmd(pytesseract) -> None:
    """Milestone 4 fix: the Tesseract binary path was hard-coded to a
    single Windows install location, so OCR silently failed for every
    other OS (and any non-default Windows install). Now it's read from
    `TESSERACT_PATH` in .env when set (any OS), otherwise pytesseract is
    left to find `tesseract` on the system PATH itself (the normal case
    on Linux/macOS after `apt install`/`brew install`), and only if
    that's not found do we fall back to the old Windows default so
    existing Windows setups keep working untouched."""
    import os
    import shutil

    configured = os.getenv("TESSERACT_PATH", "").strip()
    if configured:
        pytesseract.pytesseract.tesseract_cmd = configured
        return
    if shutil.which("tesseract"):
        return  # already resolvable on PATH -- let pytesseract find it itself
    default_windows_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(default_windows_path):
        pytesseract.pytesseract.tesseract_cmd = default_windows_path


def _preprocess_for_ocr(image):
    """Milestone 4 (follow-up, Change 2): light, dependency-free image
    preprocessing to make small/blurry tablet-strip photos more readable
    by Tesseract -- grayscale + auto-contrast + upscaling tiny images.
    Uses only Pillow (already a dependency); never raises -- falls back
    to the original image on any failure."""
    from PIL import ImageOps

    try:
        gray = ImageOps.grayscale(image)
        gray = ImageOps.autocontrast(gray, cutoff=1)
        width, height = gray.size
        # Medicine-strip photos are often small crops; Tesseract reads
        # noticeably better above ~1200px on the long edge.
        if max(width, height) < 1200:
            scale = 1200 / max(width, height)
            gray = gray.resize((int(width * scale), int(height * scale)), resample=_LANCZOS)
        return gray
    except Exception:  # pragma: no cover - degrade to the original image, never crash OCR
        return image


def _best_ocr_text(pytesseract, image) -> str:
    """Runs OCR with a couple of different Tesseract page-segmentation
    modes (a single block of text vs. sparse/scattered text, which suits
    medicine-strip photos with a big product name and small print) and
    keeps whichever result actually has more real content. This alone
    fixes a lot of "OCR returned nothing useful" cases without needing
    any new dependency."""
    candidates = []
    for config in ("", "--psm 6", "--psm 11"):
        try:
            text = pytesseract.image_to_string(image, config=config).strip()
        except Exception:
            text = ""
        if text:
            candidates.append(text)
    if not candidates:
        return ""
    # Prefer the candidate with the most alphabetic characters -- the
    # closest cheap proxy for "most readable text", not just "most chars"
    # (which sparse-mode noise could otherwise win on).
    return max(candidates, key=lambda t: sum(c.isalpha() for c in t))


def normalize_ocr_text(text: str) -> str:
    """Milestone 4 (follow-up, Change 2): light cleanup of raw OCR
    output -- collapses stray whitespace/blank lines and strips
    non-printable junk characters Tesseract sometimes emits. Deliberately
    does NOT rewrite characters (e.g. blindly turning every '0' into
    'O') because medicine names and strengths both contain real digits
    (e.g. "Zeptol 200 CR") and a blind substitution would corrupt the
    dosage as often as it fixes the name. Character-level OCR confusion
    (0/O, 1/I/l, 5/S) is instead explained to the LLM as a reasoning hint
    in ai/prompts.py, so it can make that judgement call per-word."""
    import re

    cleaned_lines = []
    for line in text.splitlines():
        line = re.sub(r"[^\x20-\x7E]", "", line)  # drop non-printable/OCR-garbage bytes
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


try:
    from PIL import Image as _PILImage
    _LANCZOS = _PILImage.LANCZOS
except Exception:  # pragma: no cover
    _LANCZOS = None


def extract_text_from_image(file_bytes: bytes) -> ExtractionResult:
    try:
        import pytesseract
        _configure_tesseract_cmd(pytesseract)
        from PIL import Image
    except ImportError:
        return ExtractionResult(False, message="Image OCR isn't available (pytesseract/Pillow isn't installed).")

    try:
        image = Image.open(io.BytesIO(file_bytes))
        image = image.convert("RGB")
        processed = _preprocess_for_ocr(image)
        text = _best_ocr_text(pytesseract, processed)
        if not text:
            # One more attempt straight on the original (unprocessed) image --
            # preprocessing occasionally hurts already-crisp, high-res photos.
            text = _best_ocr_text(pytesseract, image)
        text = normalize_ocr_text(text)
        if not text:
            return ExtractionResult(
                False,
                message="I couldn't read any text in that image clearly enough. Try a sharper, "
                        "well-lit photo of the prescription or medicine label.",
            )
        truncated = len(text) > MAX_CHARS
        return ExtractionResult(True, text=text[:MAX_CHARS], truncated=truncated)
    except pytesseract.TesseractNotFoundError:
        return ExtractionResult(
            False,
            message="OCR isn't set up on this machine yet -- the Tesseract OCR engine needs to be "
                    "installed separately (see README \"Milestone 3 Setup\"). PDF uploads still work.",
        )
    except Exception as exc:  # pragma: no cover
        logger.exception("Image OCR failed")
        return ExtractionResult(False, message=f"That image couldn't be read ({exc}). Please try a different file.")


def extract_text(file_bytes: bytes, filename: str) -> ExtractionResult:
    """Dispatches by extension -- the single entry point dashboard/*.py
    chat tabs call after a st.file_uploader upload."""
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    if ext == "pdf":
        return extract_text_from_pdf(file_bytes)
    if ext in ("png", "jpg", "jpeg", "webp"):
        return extract_text_from_image(file_bytes)
    return ExtractionResult(False, message=f"Unsupported file type '.{ext}'. Please upload a PDF, PNG, or JPG.")
