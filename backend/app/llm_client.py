"""Optional env-gated LLM client used strictly for tool routing and answer rephrasing (outside engine)."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from engine.copilot import ALLOWED_COPILOT_TOOLS

logger = logging.getLogger("innovedam.llm_client")


def has_llm_api_key() -> bool:
    """Return True when GEMINI_API_KEY or OPENAI_API_KEY is configured in environment."""
    return bool(
        (os.getenv("GEMINI_API_KEY") or "").strip()
        or (os.getenv("OPENAI_API_KEY") or "").strip()
    )


def _call_llm_text(system_prompt: str, user_prompt: str, *, timeout_s: float = 8.0) -> str | None:
    """Call Gemini or OpenAI REST endpoint when env API key is present; return None on absence or error."""
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    openai_key = (os.getenv("OPENAI_API_KEY") or "").strip()

    try:
        if gemini_key:
            model = os.getenv("COPILOT_GEMINI_MODEL", "gemini-2.0-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            body = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}],
                    }
                ],
                "generationConfig": {"temperature": 0.1},
            }
            resp = httpx.post(url, json=body, timeout=timeout_s)
            resp.raise_for_status()
            data = resp.json()
            cands = data.get("candidates") or []
            if cands:
                parts = cands[0].get("content", {}).get("parts") or []
                return "".join(str(p.get("text", "")) for p in parts).strip() or None
            return None

        if openai_key:
            model = os.getenv("COPILOT_OPENAI_MODEL", "gpt-4o-mini")
            url = os.getenv("COPILOT_OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions")
            resp = httpx.post(
                url,
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": model,
                    "temperature": 0.1,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=timeout_s,
            )
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices") or []
            if choices:
                return str(choices[0].get("message", {}).get("content", "")).strip() or None
            return None
    except Exception as exc:
        logger.warning("Optional LLM call failed; falling back to deterministic engine narration (%s)", type(exc).__name__)
        return None

    return None


def optional_llm_choose_tools(
    question: str,
    domain_id: str,
    known_activities: list[str],
) -> dict[str, Any] | None:
    """Ask optional configured LLM ONLY to pick tools and known targets as JSON."""
    if not has_llm_api_key():
        return None

    system_prompt = (
        "Select tools for process analytics Q&A. Return strict JSON with keys: "
        '"tools" (subset of '
        + json.dumps(list(ALLOWED_COPILOT_TOOLS))
        + '), "target_activity" (string from provided list or null), "case_id" (string or null). '
        "Do NOT compute numbers."
    )
    user_prompt = json.dumps(
        {
            "domain": domain_id,
            "known_activities": known_activities,
            "question": question,
        }
    )
    raw = _call_llm_text(system_prompt, user_prompt)
    if not raw:
        return None
    cleaned = raw.strip().strip("`")
    if cleaned.startswith("json"):
        cleaned = cleaned[4:].strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def optional_llm_rephrase(
    question: str,
    tool_outputs: dict[str, Any],
    template_answer: str,
) -> str | None:
    """Ask optional configured LLM strictly to rephrase engine outputs without inventing figures."""
    if not has_llm_api_key():
        return None

    system_prompt = (
        "Rewrite the analytical answer concisely using ONLY exact numbers, percentages, and case_ids present "
        "in the supplied tool_outputs JSON. Never calculate new numbers, never claim causation (say 'associated with'), "
        "and explicitly preserve assumption tags when stating cost or speedup parameters."
    )
    user_prompt = json.dumps(
        {
            "question": question,
            "baseline_answer": template_answer,
            "tool_outputs": tool_outputs,
        },
        default=str,
    )
    return _call_llm_text(system_prompt, user_prompt)
