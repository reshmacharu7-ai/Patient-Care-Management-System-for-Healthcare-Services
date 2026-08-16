"""
ai/agent.py
-------------
Phase 3.5 -- the tool-calling brain of the Personalized AI Hospital
Assistant.

Flow (see README section "How SmartCare AI Talks to MySQL" for the
full write-up):

    User message
        -> Groq is given the user's message + a menu of Python tools
        -> Groq picks a tool (or answers directly if no data is needed)
        -> ai/tool_functions.py runs the REAL function against services/*
        -> the plain-text result is fed back to Groq
        -> Groq writes the final natural-language answer

The LLM is a router + narrator. It never sees the database and never
writes SQL; MySQL (via the existing, unmodified services layer) is
always the source of truth. This file adds no new database access of
its own -- it only orchestrates calls into ai/tool_functions.py.
"""

from __future__ import annotations

import json
import logging

from ai import tool_functions as tf
from ai.groq_client import get_tool_completion, is_ai_available
from ai.prompts import ADMIN_AGENT_PROMPT, DOCTOR_AGENT_PROMPT, PATIENT_AGENT_PROMPT
from config.settings import AI_CONFIG

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5


def _run(system_prompt: str, dispatch: dict, specs: list[dict], history: list[dict], message: str) -> str:
    if not is_ai_available():
        return (
            "The AI Assistant isn't configured yet. An administrator needs to add a "
            "`GROQ_API_KEY` to the `.env` file -- see README.md \"Phase 3 Setup\"."
        )

    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    trimmed = history[-AI_CONFIG.max_history_messages:] if history else []
    # Prior turns are plain {role, content} pairs from chat_service -- tool
    # call metadata is never persisted, so we only ever replay clean text.
    messages.extend({"role": h["role"], "content": h["content"]} for h in trimmed)
    messages.append({"role": "user", "content": message})

    seen_calls: set[tuple[str, str]] = set()
    gathered_any_tool_result = False

    for _ in range(MAX_TOOL_ROUNDS):
        response_message, error = get_tool_completion(messages, specs)
        if error:
            return error

        tool_calls = getattr(response_message, "tool_calls", None)
        if not tool_calls:
            content = (getattr(response_message, "content", "") or "").strip()
            return content or "I'm not sure how to answer that -- could you rephrase it?"

        messages.append(
            {
                "role": "assistant",
                "content": response_message.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ],
            }
        )

        for tc in tool_calls:
            name = tc.function.name
            raw_args = tc.function.arguments or "{}"
            call_key = (name, raw_args)

            if call_key in seen_calls:
                # The model is repeating an identical call it already made this
                # turn -- re-running it teaches it nothing new and is exactly
                # what burns through MAX_TOOL_ROUNDS without ever answering.
                # Nudge it to use what it already has instead of looping.
                result_text = (
                    "(You already called this exact tool with these exact arguments earlier in this "
                    "turn -- the result hasn't changed. Please answer the user now using that result "
                    "instead of calling it again.)"
                )
            else:
                seen_calls.add(call_key)
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                if not isinstance(args, dict):
                    # Some models emit a bare `null` for a tool that takes no
                    # arguments instead of `{}` -- treat anything that isn't
                    # a JSON object as "no arguments" rather than crashing.
                    args = {}
                # Belt-and-suspenders: coerce any stray "true"/"false" STRING
                # value back to a real bool, and any numeric STRING value
                # back to a real int (see ai/tool_functions.py's _b()/_i()
                # for why the schema itself already declares these as
                # strings -- Llama-on-Groq systematically emits booleans
                # and integers as quoted strings for tool arguments).
                for k, v in list(args.items()):
                    if isinstance(v, str):
                        low = v.strip().lower()
                        if low in ("true", "false"):
                            args[k] = low == "true"
                        elif v.strip().lstrip("-").isdigit():
                            args[k] = int(v.strip())

                fn = dispatch.get(name)
                if fn is None:
                    result_text = f"Unknown tool '{name}'."
                else:
                    try:
                        result_text = fn(**args)
                        gathered_any_tool_result = True
                    except TypeError as exc:
                        logger.warning("tool '%s' called with bad args %s: %s", name, args, exc)
                        result_text = "That request was missing some details -- please rephrase with specifics."
                    except Exception as exc:  # pragma: no cover - surfaced to the model, not the user
                        logger.exception("tool '%s' failed", name)
                        result_text = f"That lookup failed unexpectedly ({exc})."

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": name,
                    "content": str(result_text),
                }
            )

    # Ran out of rounds without the model producing a plain-text answer.
    # Rather than hand back a dead-end apology, force one more call with NO
    # tools bound (it physically cannot ask for another one) so it must
    # narrate an answer from whatever was already gathered above.
    if gathered_any_tool_result:
        messages.append(
            {
                "role": "user",
                "content": "Please answer my original question now, using only the information already retrieved above.",
            }
        )
        salvage_message, salvage_error = get_tool_completion(messages, tools=None, max_tokens=700)
        if salvage_message is not None:
            content = (getattr(salvage_message, "content", "") or "").strip()
            if content:
                return content
        if salvage_error:
            return salvage_error

    return "I looked into a few things but couldn't finish in time -- could you narrow your question a bit?"


def ask_patient(user: dict, message: str, history: list[dict]) -> tuple[str, dict]:
    """Returns (answer, signals). signals['start_booking']=True tells the
    UI to render the in-chat booking wizard (see ai/booking_flow.py)."""
    signals: dict = {}
    dispatch, specs = tf.build_patient_tools(user, signals)
    answer = _run(PATIENT_AGENT_PROMPT.format(name=user["full_name"].split()[0]), dispatch, specs, history, message)
    return answer, signals


def ask_doctor(user: dict, doctor: dict, message: str, history: list[dict]) -> tuple[str, dict]:
    signals: dict = {}
    dispatch, specs = tf.build_doctor_tools(doctor, signals)
    answer = _run(DOCTOR_AGENT_PROMPT.format(name=user["full_name"].split()[0]), dispatch, specs, history, message)
    return answer, signals


def ask_admin(user: dict, message: str, history: list[dict]) -> tuple[str, dict]:
    signals: dict = {}
    dispatch, specs = tf.build_admin_tools(signals)
    answer = _run(ADMIN_AGENT_PROMPT.format(name=user["full_name"].split()[0]), dispatch, specs, history, message)
    return answer, signals