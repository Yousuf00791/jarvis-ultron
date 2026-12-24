from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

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
    action_name: str | None = None
    action_args: dict | None = None


def _action(name: str, args: dict) -> RouteResult:
    return RouteResult(True, intent=name, action_name=name, action_args=args)


def route(text: str, memory: MemoryStore | None, current_mode: Mode) -> RouteResult:
    low = text.lower().strip()

    # Mode switch: "switch to ultron", "become friday", "ultron mode"
    m = re.search(r"(switch|change|become|go|set).{0,20}?\b(jarvis|friday|ultron)\b", low)
    if m or re.search(r"\b(jarvis|friday|ultron)\s+mode\b", low):
        target = parse_mode(low)
        if target:
            p = PERSONAS[target]
            return RouteResult(True, f"{p.display} online. {p.greeting}", "switch_mode", target)

    # Planner: "plan and do: ..." / "plan: ..."
    m = re.match(r"plan(?:\s+and\s+do)?\s*:\s*(.+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("plan_task", {"task": m.group(1).strip()})

    # Knowledge triples from conversation: "Anna is Alex's sister"
    m = re.match(r"([\w ]+?)\s+is\s+([\w ]+?)'s\s+(\w+)\.?$", text.strip(), re.IGNORECASE)
    if m and memory is not None:
        memory.add_triple(m.group(2).strip(), m.group(3).strip(), m.group(1).strip())
        return RouteResult(True, f"Noted: {m.group(2).strip()}'s {m.group(3).strip()} is {m.group(1).strip()}.", "triple")
    m = re.match(r"who is\s+([\w ]+?)\??$", text.strip(), re.IGNORECASE)
    if m and memory is not None:
        triples = memory.triples_for(m.group(1).strip())
        if triples:
            listing = "; ".join(f"{p}: {o}" for p, o in triples)
            return RouteResult(True, f"{m.group(1).strip().title()} — {listing}.", "triple_recall")

    # Address learning: "call me Alex"
    m = re.match(r"call me\s+([A-Za-z][\w ]*?)\.?$", text.strip(), re.IGNORECASE)
    if m and memory is not None:
        memory.remember("address_name", m.group(1).strip())
        return RouteResult(True, f"Very well — I'll call you {m.group(1).strip()}.", "address")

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
        facts = [
            (k, v) for k, v in memory.all_facts()
            if not str(k).startswith(memory.SESSION_PREFIX)
        ]
        if not facts:
            return RouteResult(True, "I don't have anything stored yet.", "recall_all")
        listing = "; ".join(f"{k}: {v}" for k, v in facts)
        return RouteResult(True, f"I remember -- {listing}.", "recall_all")

    # --- Tool intents (Assistant executes via registry; side effects gated) ---
    if re.search(r"morning (brief|digest)|daily brief|brief me", low):
        return _action("morning_brief", {})

    m = re.search(r"(?:deep research|research)(?:\s+(?:on|into|about))?\s+(.+)", low)
    if m and "research" in low:
        return _action("deep_research", {"query": m.group(1).strip(" .?!")})

    # Reminders / timers (local SQLite; fires on next turn via Assistant._due_prefix)
    _unit = {"second": "seconds", "seconds": "seconds", "minute": "minutes",
             "minutes": "minutes", "hour": "hours", "hours": "hours"}
    m = re.match(r"(?:remind me to|remind me|set a? reminder(?: to)?|set reminder to)\s+(.+?)\s+in\s+(\d+)\s+(seconds?|minutes?|hours?)\.?$", low)
    if m and memory is not None:
        due = datetime.now(timezone.utc) + timedelta(**{_unit[m.group(3)]: int(m.group(2))})
        memory.add_reminder(m.group(1).strip(), due)
        return RouteResult(True, f"Reminder set for {due.astimezone().strftime('%I:%M %p')}: {m.group(1).strip()}.", "reminder")
    m = re.match(r"(?:set (?:a )?timer|timer)(?:\s+for)?\s+(\d+)\s+(seconds?|minutes?|hours?)\.?$", low)
    if m and memory is not None:
        due = datetime.now(timezone.utc) + timedelta(**{_unit[m.group(2)]: int(m.group(1))})
        memory.add_reminder("Timer finished", due)
        return RouteResult(True, f"Timer set for {m.group(1)} {m.group(2)}.", "timer")

    # Android (before generic screenshot)
    if "android" in low and "screenshot" in low:
        return _action("adb_screenshot", {})
    if re.search(r"android devices|list.*android", low):
        return _action("adb_devices", {})
    m = re.search(r"android open\s+([\w.\-]+)", low)
    if m:
        return _action("adb_open_app", {"package": m.group(1)})

    if re.search(r"what(?:'s| is) on (?:my|the) screen|describe (?:my|the) screen|read (?:my|the) screen", low):
        return _action("describe_screen", {})
    if re.search(r"(take|capture) (?:a )?(?:screenshot|screen shot)", low):
        return _action("screenshot", {})

    if "weather" in low:
        city = ""
        m = re.search(r"weather(?:\s+in|\s+for)?\s+([a-z .'-]+)$", low)
        if m:
            city = re.sub(r"\b(today|tomorrow|now|please)\b", "", m.group(1)).strip(" .?!")
        if not city and memory is not None:
            city = memory.recall("city") or ""
        return _action("weather", {"city": city})

    m = re.search(r"(?:search (?:the web |online )?for|look up|google)\s+(.+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("web_search", {"query": m.group(1).strip(" .?!")})

    m = re.search(r"browser goto\s+(https?://\S+)", low)
    if m:
        return _action("browser_goto", {"url": m.group(1).strip(" .?!")})
    m = re.search(r"browser click\s+(.+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("browser_click", {"text": m.group(1).strip(" .?!")})
    m = re.search(r"browser type\s+(.+?)\s+into\s+(\S+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("browser_fill", {"text": m.group(1).strip(), "selector": m.group(2)})
    if re.search(r"browser (snapshot|content|what does the page say)", low):
        return _action("browser_snapshot", {})
    m = re.search(r"browser screenshot\s+(https?://\S+)", low)
    if m:
        return _action("browser_screenshot", {"url": m.group(1).strip(" .?!")})
    m = re.search(r"(?:fetch|browse|read)(?:\s+(?:page|webpage))?\s+(https?://\S+)", low)
    if m:
        return _action("browser_fetch", {"url": m.group(1).strip(" .?!")})

    if re.search(r"summarize (?:this|the) (repo|codebase|project)|describe (?:this|the) codebase", low):
        return _action("code_assistant", {})

    if re.search(r"system info|computer info|device status", low):
        return _action("system_info", {})

    m = re.search(r"copy\s+(.+?)\s+to\s+(?:my\s+)?clipboard", text.strip(), re.IGNORECASE)
    if m:
        return _action("clipboard_copy", {"text": m.group(1).strip()})
    if "clipboard" in low and re.search(r"what|read|show|paste|get", low):
        return _action("clipboard_get", {})

    _media = [(r"volume up|turn it up", "volume_up"), (r"volume down|turn it down", "volume_down"),
              (r"\bmute\b", "mute"), (r"next (track|song)|skip (this|track|song)", "next"),
              (r"previous track|last song", "previous"), (r"\bpause\b|stop the music", "play_pause"),
              (r"\bplay\b.*(music|song)", "play_pause")]
    for pat, key in _media:
        if re.search(pat, low):
            return _action("media_key", {"key": key})

    if re.search(r"(check|read|show).{0,20}(email|inbox|mail)|any new mail", low):
        return _action("gmail_list", {})
    if "calendar" in low and re.search(r"what|today|upcoming|show|check", low):
        return _action("calendar_list", {})

    # Calendar create (before calendar_list: "add meeting ... today at ..." may contain 'today')
    m = re.search(r"add (?:a )?(?:meeting|event|appointment)\s+(.+?)\s+(today|tomorrow)\s+at\s+(\d{1,2}):(\d{2})", low)
    if m:
        base = datetime.now().astimezone().replace(second=0, microsecond=0)
        if m.group(2) == "tomorrow":
            base += timedelta(days=1)
        start = base.replace(hour=int(m.group(3)), minute=int(m.group(4)))
        end = start + timedelta(hours=1)
        return _action("calendar_create", {"summary": m.group(1).strip(" .?!"), "start_iso": start.isoformat(), "end_iso": end.isoformat()})

    m = re.search(r"draft (?:an )?email to\s+(\S+)\s+subject\s+(.+?)\s+body\s+(.+)$", text.strip(), re.IGNORECASE)
    if m:
        return _action("gmail_draft", {"to": m.group(1), "subject": m.group(2).strip(), "body": m.group(3).strip()})

    m = re.search(r"(?:search (?:your |my )?memory for|find in (?:your |my )?memory|what do you remember about)\s+(.+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("memory_search", {"query": m.group(1).strip(" .?!")})

    m = re.search(r"describe (?:image|picture|photo)(?:\s+file)?\s+([\w./\\:\-]+)", low)
    if m:
        return _action("describe_image", {"path": m.group(1)})

    if "list files" in low:
        m = re.search(r"list files(?:\s+(?:matching|like|with))?\s*(.+)?$", low)
        return _action("list_files", {"pattern": (m.group(1).strip() if m and m.group(1) else "")})
    m = re.search(r"(?:search files for|find in files|grep for)\s+(.+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("search_files", {"query": m.group(1).strip(" .?!")})
    m = re.search(r"read (?:the )?file\s+([\w./\\\-]+)", low)
    if m:
        return _action("read_file", {"path": m.group(1)})
    m = re.search(r"write\s+(.+?)\s+to\s+(?:the\s+)?file\s+([\w./\\\-]+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("write_file", {"content": m.group(1).strip(), "path": m.group(2)})
    m = re.search(r"run command\s+(.+)", text.strip(), re.IGNORECASE)
    if m:
        return _action("run_command", {"argv": m.group(1).strip().split()})

    _sites = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
              "github": "https://github.com", "google": "https://www.google.com",
              "stackoverflow": "https://stackoverflow.com", "reddit": "https://www.reddit.com",
              "duckduckgo": "https://duckduckgo.com", "x": "https://x.com", "twitter": "https://x.com"}
    m = re.match(r"open\s+(?:the\s+)?([\w.\-]+)\s*$", low)
    if m and m.group(1) in _sites:
        return _action("open_url", {"url": _sites[m.group(1)]})
    if m:
        return _action("open_app", {"app": m.group(1)})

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
