from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Protocol

from .config import Settings
from .modes import Mode, PERSONAS

_PREFIX = {
    Mode.JARVIS: "Very good. ",
    Mode.FRIDAY: "",
    Mode.ULTRON: "As you wish. ",
}


class Brain(Protocol):
    def complete(self, system: str, user: str, mode: Mode) -> str: ...


class MockBrain:
    """Offline deterministic brain. Default so the scaffold runs with no keys."""

    def complete(self, system: str, user: str, mode: Mode) -> str:
        low = user.strip().lower()
        if len(low) < 40 and low.startswith(("hello", "hi", "hey")):
            return PERSONAS[mode].greeting
        return (
            _PREFIX[mode]
            + f"Understood: \"{user}\". "
            + "(mock brain -- set BRAIN=ollama with a local model, or BRAIN=openrouter with a free key, for real replies.)"
        )


def _post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 30) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed local/provider URLs from config
        return json.loads(resp.read())


class OllamaBrain:
    def __init__(self, base: str, model: str, fallback: Brain | None = None):
        self.base = base.rstrip("/")
        self.model = model
        self.fallback = fallback or MockBrain()

    def complete(self, system: str, user: str, mode: Mode) -> str:
        try:
            data = _post_json(
                f"{self.base}/api/chat",
                {
                    "model": self.model,
                    "stream": False,
                    "think": False,  # qwen3.5 thinking tokens make replies ~60s+; assistant should answer directly
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                timeout=600,  # local CPU model: cold start + long generations (code/research summaries) measured at ~240s
            )
            return (data.get("message") or {}).get("content") or self.fallback.complete(system, user, mode)
        except (urllib.error.URLError, OSError, ValueError):
            return self.fallback.complete(system, user, mode) + " [Ollama offline -- mock fallback]"


class OpenRouterBrain:
    def __init__(self, api_key: str, model: str, fallback: Brain | None = None):
        self.api_key = api_key
        self.model = model
        self.fallback = fallback or MockBrain()

    def complete(self, system: str, user: str, mode: Mode) -> str:
        if not self.api_key:
            return self.fallback.complete(system, user, mode) + " [no OPENROUTER_API_KEY -- mock fallback]"
        try:
            data = _post_json(
                "https://openrouter.ai/api/v1/chat/completions",
                {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
            choices = data.get("choices") or []
            if choices:
                return (choices[0].get("message") or {}).get("content") or self.fallback.complete(system, user, mode)
            return self.fallback.complete(system, user, mode)
        except (urllib.error.URLError, OSError, ValueError):
            return self.fallback.complete(system, user, mode) + " [OpenRouter unreachable -- mock fallback]"


def get_brain(settings: Settings) -> Brain:
    name = (settings.brain or "mock").lower()
    if name == "ollama":
        return OllamaBrain(settings.ollama_base, settings.ollama_model)
    if name == "openrouter":
        return OpenRouterBrain(settings.openrouter_api_key, settings.openrouter_model)
    return MockBrain()
