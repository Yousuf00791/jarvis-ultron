from __future__ import annotations

import re
from dataclasses import dataclass

from .memory import MemoryStore
from .modes import Mode, PERSONAS, parse_mode
from .tools import get_date, get_time, normalize_calc_words, safe_calc

_JOKES = {
    Mode.JARVIS: "I would tell you a joke, but I left my humour module in the other suit.",
    Mode.FRIDAY: "No jokes. Ask me something useful.",
    Mode.ULTRON: "Extinction is the joke. You are the punchline.",
}

HELP_TEXT = (
    "Try: 'what time is it', 'what is 25 times 4', 'remember that my name is ...', "
    "'what is my name', 'what do you remember', 'switch to ultron', 'who are you', "
    "'tell me a joke', or just talk — anything else goes to the brain."
)


@dataclass
class RouteResult:
    handled: bool
    text: str = ""
    intent: str = "brain"
    switch_mode: Mode | None = None


def route(text: str, memory: MemoryStore | None, current_mode: Mode) -> RouteResult:
    low = text.lower().strip()

    # Mode switch: "switch to ultron", "become friday", "ultron mode"
    m = re.search(r"(switch|change|become|go|set).{0,20}?\b(jarvis|friday|ultron)\b", low)
    if m or re.search(r"\b(jarvis|friday|ultron)\s+mode\b", low):
        target = parse_mode(low)
        if target:
            p = PERSONAS[target]
            return RouteResult(True, f"{p.display} online. {p.greeting}", "switch_mode", target)

    # Remember: "remember that my name is Yousuf" / "remember that ..."
    # Match against original text (ignorecase) so values keep their casing.
    m = re.match(r"remember(?:\s+that)?\s+my\s+(\w+)\s+is\s+(.+)", text.strip(), re.IGNORECASE)
    if m and memory is not None:
        key, value = m.group(1).lower(), m.group(2).strip(" .")
        memory.remember(key, value)
        return RouteResult(True, f"Noted. Your {key} is {value}.", "remember")
    m = re.match(r"remember(?:\s+that)?\s+(.+)", text.strip(), re.IGNORECASE)
    if m and memory is not None:
        value = m.group(1).strip(" .")
        existing = memory.recall("note")
        memory.remember("note", (existing + "; " + value) if existing else value)
        return RouteResult(True, f"Noted: {value}.", "remember")

    # Recall
    m = re.search(r"what(?:'s| is) my\s+(\w+)", low)
    if m and memory is not None:
        key = m.group(1)
        value = memory.recall(key)
        if value:
            return RouteResult(True, f"Your {key} is {value}.", "recall")
        return RouteResult(True, f"You haven't told me your {key} yet.", "recall")
    if "what do you remember" in low and memory is not None:
        facts = memory.all_facts()
        if not facts:
            return RouteResult(True, "I don't have anything stored yet.", "recall_all")
        listing = "; ".join(f"{k}: {v}" for k, v in facts)
        return RouteResult(True, f"I remember -- {listing}.", "recall_all")

    # Time / date (instant local path, no model call — OpenUltron pattern)
    if re.search(r"\btime\b", low) and ("what" in low or "current" in low or low.strip() == "time"):
        return RouteResult(True, get_time().output, "time")
    if "what day" in low or "what date" in low or "today's date" in low or "what is the date" in low:
        return RouteResult(True, get_date().output, "date")

    # Calculator
    m = re.search(r"(?:calculate|compute|what is|what's)\s+(.+)", low)
    if m:
        expr_raw = m.group(1).strip()
        if any(ch.isdigit() for ch in expr_raw):
            try:
                result = safe_calc(normalize_calc_words(expr_raw))
                pretty = f"{result:,}" if isinstance(result, int) else str(result)
                return RouteResult(True, f"That is {pretty}.", "calc")
            except ValueError:
                pass  # fall through to brain

    if "who are you" in low:
        p = PERSONAS[current_mode]
        return RouteResult(True, f"I am {p.display}. {p.tagline} Say 'switch to friday' (or jarvis / ultron) anytime.", "identity")

    if "joke" in low:
        return RouteResult(True, _JOKES[current_mode], "joke")

    if low in {"help", "what can you do", "commands"}:
        return RouteResult(True, HELP_TEXT, "help")

    return RouteResult(False)
