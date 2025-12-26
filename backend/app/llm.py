import json
import logging
import re
from typing import Any, Dict, Optional

import httpx

from .config import settings
from .schemas import Suggestion, UserState

logger = logging.getLogger(__name__)


def _extract_first_json_object(text: str) -> Optional[Dict[str, Any]]:
    """
    Best-effort extraction for providers that sometimes wrap JSON in prose.
    """
    if not text:
        return None
    text = text.strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass

    # Try to find a {...} block.
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _ollama_chat(messages, *, model: str, format: Optional[str] = None) -> str:
    url = f"{settings.ollama_base_url}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
    }
    # Ollama supports "json" format for structured output; if unsupported, it is ignored.
    if format:
        payload["format"] = format
    resp = httpx.post(url, json=payload, timeout=settings.llm_timeout_seconds)
    resp.raise_for_status()
    data = resp.json()
    # /api/chat returns { message: { content: ... } }
    content = (data.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    # Some older endpoints use "response"
    content = data.get("response")
    return content if isinstance(content, str) else ""


def llm_extract_state_updates(message: str, previous_state: UserState) -> Optional[Dict[str, Any]]:
    """
    Return a dict of fields to update on UserState (no user_id/message), or None.
    """
    if settings.llm_provider != "ollama":
        return None
    if not settings.llm_extract_enabled:
        return None
    if not message:
        return None

    system = (
        "You extract structured wellness signals from a short user message.\n"
        "Return ONLY valid JSON object (no markdown, no extra text).\n"
        "Only include keys you are confident about.\n"
        "Allowed keys:\n"
        '- cycle_phase (one of: "unknown","menstrual","follicular","ovulation","luteal")\n'
        "- cycle_day (integer)\n"
        '- bleeding (one of: "none","light","medium","heavy")\n'
        '- cramps (one of: "none","mild","moderate","high")\n'
        '- energy (one of: "low","ok","high")\n'
        '- sleep (one of: "poor","ok","great")\n'
        '- stress (one of: "low","med","high")\n'
        '- mood (one of: "calm","anxious","low","irritable","energetic")\n'
        "- time_available_min (integer)\n"
        "- location (short string like home/outside/gym)\n"
        "- equipment (short string like none/band/dumbbells/bike)\n"
        "- injury_flags (array of short strings)\n"
        "- preference (short string)\n"
        "- goal_hint (short string)\n"
        "Do NOT include user_id or message.\n"
    )

    # Use JSON-safe mode so date/datetime fields don't break json.dumps.
    prev = previous_state.model_dump(mode="json", exclude={"user_id", "message"})
    user = {
        "previous_state": prev,
        "message": message,
    }

    try:
        content = _ollama_chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user)},
            ],
            model=settings.llm_model,
            format="json",
        )
    except Exception as exc:
        logger.warning("LLM state extraction failed; falling back to heuristics: %s", exc)
        return None

    return _extract_first_json_object(content)


def llm_generate_assistant_reply(
    user_message: str,
    state: UserState,
    suggestion: Suggestion,
    *,
    context: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """
    Return a friendly assistant message (plain text).
    The deterministic suggestion remains separate and should not be changed by the LLM.
    """
    if settings.llm_provider != "ollama":
        return None
    if not settings.llm_assistant_enabled:
        return None

    system = (
        settings.llm_assistant_system_prompt.strip()
        + "\n"
        + "Constraints:\n"
        + "- Do NOT provide medical advice.\n"
        + "- Do NOT invent features.\n"
        + "- Use the provided workout suggestion as-is (do not change activity/intensity/duration).\n"
        + "- Always restate the recommended workout in the first sentence.\n"
        + "- Keep the reply concise unless the user asks for detail.\n"
        + "Return plain text only.\n"
    )
    payload = {
        "user_message": user_message,
        # Use JSON-safe mode so date/datetime fields don't break json.dumps.
        "user_state": state.model_dump(mode="json"),
        "suggestion": suggestion.model_dump(mode="json"),
        "context": context or {},
    }
    try:
        content = _ollama_chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload)},
            ],
            model=settings.llm_model,
        )
        if isinstance(content, str) and content.strip():
            return content.strip()
        return None
    except Exception as exc:
        logger.warning("LLM assistant reply failed; using fallback: %s", exc)
        return None


