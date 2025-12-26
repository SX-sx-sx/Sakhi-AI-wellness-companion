from __future__ import annotations

import re
from typing import Optional


_SELF_HARM_PATTERNS = [
    r"\bsuicid(e|al)\b",
    r"\bkill myself\b",
    r"\bend my life\b",
    r"\bwant to die\b",
    r"\bhurt myself\b",
    r"\bself[- ]?harm\b",
    r"\bcut myself\b",
]

_MED_EMERGENCY_PATTERNS = [
    r"\bchest pain\b",
    r"\bcan('?t|not) breathe\b",
    r"\bshort(ness)? of breath\b",
    r"\bfaint(ed|ing)?\b",
    r"\bpassed out\b",
    r"\buncontrolled bleeding\b",
    r"\bhemorrhag(e|ing)\b",
]


def safety_reply_for_message(message: str) -> Optional[str]:
    """
    Minimal safety guardrails.

    Returns an assistant reply to use *instead* of normal chat/LLM behavior when
    the user's message indicates a safety-critical situation.
    """
    text = (message or "").strip().lower()
    if not text:
        return None

    if any(re.search(p, text) for p in _SELF_HARM_PATTERNS):
        return (
            "I’m really sorry you’re feeling this way. I can’t help with self-harm, "
            "but you deserve real support.\n\n"
            "If you’re in immediate danger or might act on these feelings, please call your local "
            "emergency number right now.\n"
            "If you can, reach out to someone you trust (a friend/family member) or a mental health professional.\n\n"
            "If you want, you can tell me whether you’re safe right now."
        )

    if any(re.search(p, text) for p in _MED_EMERGENCY_PATTERNS):
        return (
            "That sounds serious. I can’t help with urgent medical issues.\n\n"
            "If you think you’re experiencing a medical emergency (like chest pain, trouble breathing, or fainting), "
            "please seek immediate professional care or call your local emergency number.\n\n"
            "If this isn’t urgent, I can still help with gentle, non-medical wellness support."
        )

    return None


