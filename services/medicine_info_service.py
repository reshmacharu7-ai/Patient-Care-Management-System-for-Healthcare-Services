"""
services/medicine_info_service.py
------------------------------------
Milestone 4 (follow-up), Change 2 -- "Medicine Sources" section of the
brief: the hospital pharmacy DB (services/medicine_service.py) is
inventory/prescription data ONLY. This module is the separate GENERAL
medication-information source the chatbot can additionally draw on for
a medicine that isn't stocked here (e.g. an uploaded tablet photo of
something the hospital doesn't carry) -- the LLM already answers such
questions from its own training knowledge (see ai/prompts.py), so this
tool is a supplementary, optionally-configured lookup that gives it a
second, independently-sourced opinion to cross-check against, not a
hard requirement for every medication answer.

Configuration (all via .env -- see .env.example, never hard-coded):
  MEDICINE_API_BASE_URL  -- defaults to the free, public openFDA drug
                            label endpoint, which needs no API key at
                            all for light/occasional use.
  MEDICINE_API_KEY       -- optional. If your hospital later licenses a
                            paid medicine-information API (e.g. a
                            commercial drug database), set this plus
                            MEDICINE_API_BASE_URL to point at it instead
                            -- this module sends it as a Bearer token
                            without any code change required.

Design: best-effort, always degrades gracefully. A network failure,
timeout, missing package, or "not found" response never raises -- it
returns None, and the caller (ai/tool_functions.py) reports that
plainly so the LLM falls back to its own general knowledge rather than
fabricating a result.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "https://api.fda.gov/drug/label.json"
_TIMEOUT_SECONDS = 6


@dataclass
class MedicineInfoResult:
    found: bool
    name: str = ""
    summary: str = ""
    source: str = ""


def _base_url() -> str:
    return os.getenv("MEDICINE_API_BASE_URL", "").strip() or _DEFAULT_BASE_URL


def _api_key() -> str:
    return os.getenv("MEDICINE_API_KEY", "").strip()


def is_configured() -> bool:
    """True if a non-default (i.e. explicitly configured) source is set
    up. The openFDA default works without this being true -- this flag
    is mainly informational for the admin/README."""
    return bool(_api_key()) or bool(os.getenv("MEDICINE_API_BASE_URL", "").strip())


def lookup_medicine_info(medicine_name: str) -> Optional[MedicineInfoResult]:
    """Looks up general (non-hospital) information for a medicine name
    from the configured external source. Returns None on any failure
    or "not found" -- never raises, and never invents a result."""
    name = (medicine_name or "").strip()
    if not name:
        return None

    try:
        import httpx
    except ImportError:
        logger.info("httpx not installed -- external medicine lookup skipped, LLM will use its own knowledge.")
        return None

    headers = {}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"

    try:
        base = _base_url()
        if base == _DEFAULT_BASE_URL:
            # openFDA: free-text search across brand/generic name fields, no key required.
            params = {
                "search": f'openfda.brand_name:"{name}" openfda.generic_name:"{name}"',
                "limit": 1,
            }
            resp = httpx.get(base, params=params, headers=headers, timeout=_TIMEOUT_SECONDS)
        else:
            # A custom/paid provider -- kept generic (?q=<name>) so this module works with a
            # differently-shaped API once MEDICINE_API_BASE_URL is pointed at one.
            resp = httpx.get(base, params={"q": name}, headers=headers, timeout=_TIMEOUT_SECONDS)

        if resp.status_code != 200:
            return None

        data = resp.json()
        results = data.get("results") or []
        if not results:
            return None

        record = results[0]
        openfda = record.get("openfda", {}) or {}
        display_name = (openfda.get("brand_name") or openfda.get("generic_name") or [name])[0]

        parts = []
        for field, label in (
            ("indications_and_usage", "Indications"),
            ("warnings", "Warnings"),
            ("adverse_reactions", "Adverse reactions"),
        ):
            values = record.get(field)
            if values:
                parts.append(f"{label}: {values[0][:600]}")

        if not parts:
            return None

        return MedicineInfoResult(
            found=True,
            name=display_name,
            summary="\n".join(parts),
            source="openFDA drug label database" if base == _DEFAULT_BASE_URL else "configured medicine API",
        )
    except Exception:  # pragma: no cover - best-effort supplementary source, never fatal
        logger.exception("External medicine info lookup failed for %r", name)
        return None
