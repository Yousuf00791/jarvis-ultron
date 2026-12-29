"""Brain backends for jarvis-ultron.

Supports four backends:
- MockBrain: deterministic offline fallback (default)
- OllamaBrain: local Ollama instance with streaming support
- OpenRouterBrain: OpenRouter cloud API
- OmniRouteBrain: local OmniRoute router (OpenAI-compatible gateway used by OpenCode)

V19 Phase 3 additions:
- Streaming SSE support for Ollama (real-time token delivery)
- Brain health check (is Ollama online? what models are available?)
- Retry logic with exponential backoff
- Model availability checking
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Protocol, Iterator

from .config import Settings
from .modes import Mode, PERSONAS

_PREFIX = {
    Mode.JARVIS: "Very good. ",
    Mode.FRIDAY: "",
    Mode.ULTRON: "As you wish. ",
}

_MAX_RETRIES = 3
_RETRY_BACKOFF = 1.5  # seconds, multiplied each retry


class Brain(Protocol):
    def complete(self, system: str, user: str, mode: Mode) -> str: ...
    def health(self) -> dict: ...          # backend health check
    def list_models(self) -> list[str]: ... # available models


def _post_json(url: str, payload: dict, headers: dict | None = None,
               timeout: int = 30) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read())


def _get_json(url: str, headers: dict | None = None,
              timeout: int = 30) -> dict:
    req = urllib.request.Request(
        url,
        headers={"Content-Type": "application/json", **(headers or {})},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read())


def _sse_stream(url: str, payload: dict, headers: dict | None = None,
                timeout: int = 600) -> Iterator[str]:
    """Yield text chunks from an SSE (Server-Sent Events) stream."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Accept": "text/event-stream",
                 **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            buffer = b""
            for chunk in iter(lambda: resp.read(4096), b""):
                buffer += chunk
                while b"\n\n" in buffer:
                    block, buffer = buffer.split(b"\n\n", 1)
                    block = block.decode("utf-8", errors="replace")
                    for line in block.split("\n"):
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str.strip() == "[DONE]":
                                return
                            try:
                                data = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            # Ollama chat streaming
                            msg = data.get("message", {})
                            content = msg.get("content", "")
                            if content:
                                yield content
                            # OpenRouter streaming
                            choices = data.get("choices", [])
                            if choices:
                                delta = choices[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yield content
    except (urllib.error.URLError, OSError, ValueError):
        return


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

    def health(self) -> dict:
        return {"backend": "mock", "online": True, "models": ["mock"]}

    def list_models(self) -> list[str]:
        return ["mock"]


class OllamaBrain:
    """Local Ollama backend with streaming support and health checks."""

    def __init__(self, base: str, model: str, fallback: Brain | None = None):
        self.base = base.rstrip("/")
        self.model = model
        self.fallback = fallback or MockBrain()

    def _retry(self, fn, *args, **kwargs):
        """Execute fn with exponential backoff retries."""
        last_err = None
        for attempt in range(_MAX_RETRIES):
            try:
                return fn(*args, **kwargs)
            except (urllib.error.URLError, OSError, ValueError) as e:
                last_err = e
                if attempt < _MAX_RETRIES - 1:
                    time.sleep(_RETRY_BACKOFF ** attempt)
        raise last_err

    def complete(self, system: str, user: str, mode: Mode) -> str:
        try:
            data = self._retry(
                _post_json,
                f"{self.base}/api/chat",
                {
                    "model": self.model,
                    "stream": False,
                    "think": False,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                timeout=600,
            )
            return (data.get("message") or {}).get("content") or self.fallback.complete(system, user, mode)
        except (urllib.error.URLError, OSError, ValueError) as e:
            return self.fallback.complete(system, user, mode) + f" [Ollama offline: {e}]"

    def complete_stream(self, system: str, user: str, mode: Mode) -> Iterator[str]:
        """Stream tokens from Ollama in real time."""
        try:
            yield from self._retry(
                _sse_stream,
                f"{self.base}/api/chat",
                {
                    "model": self.model,
                    "stream": True,
                    "think": False,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                timeout=600,
            )
        except (urllib.error.URLError, OSError, ValueError) as e:
            yield self.fallback.complete(system, user, mode) + f" [Ollama offline: {e}]"

    def health(self) -> dict:
        try:
            models = self._retry(_get_json, f"{self.base}/api/tags", {}, timeout=10)
            model_names = [m.get("name", "") for m in (models.get("models") or [])]
            return {
                "backend": "ollama",
                "online": True,
                "base": self.base,
                "current_model": self.model,
                "models": model_names,
                "model_available": self.model in model_names,
            }
        except (urllib.error.URLError, OSError, ValueError) as e:
            return {
                "backend": "ollama",
                "online": False,
                "base": self.base,
                "current_model": self.model,
                "models": [],
                "model_available": False,
                "error": str(e),
            }

    def list_models(self) -> list[str]:
        try:
            models = self._retry(_get_json, f"{self.base}/api/tags", {}, timeout=10)
            return [m.get("name", "") for m in (models.get("models") or [])]
        except (urllib.error.URLError, OSError, ValueError):
            return []


class OpenRouterBrain:
    """OpenRouter cloud API backend."""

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
        except (urllib.error.URLError, OSError, ValueError) as e:
            return self.fallback.complete(system, user, mode) + f" [OpenRouter unreachable: {e}]"

    def health(self) -> dict:
        if not self.api_key:
            return {"backend": "openrouter", "online": False, "error": "no API key"}
        try:
            # OpenRouter doesn't have a simple health endpoint; try a minimal request
            data = _post_json(
                "https://openrouter.ai/api/v1/models",
                {},
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=15,
            )
            models = [m.get("id", "") for m in (data.get("data") or [])]
            return {
                "backend": "openrouter",
                "online": True,
                "current_model": self.model,
                "models": models,
                "model_available": self.model in models,
            }
        except (urllib.error.URLError, OSError, ValueError) as e:
            return {
                "backend": "openrouter",
                "online": False,
                "current_model": self.model,
                "models": [],
                "model_available": False,
                "error": str(e),
            }

    def list_models(self) -> list[str]:
        if not self.api_key:
            return []
        try:
            data = _post_json(
                "https://openrouter.ai/api/v1/models",
                {},
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=15,
            )
            return [m.get("id", "") for m in (data.get("data") or [])]
        except (urllib.error.URLError, OSError, ValueError):
            return []


class OmniRouteBrain:
    """Local OmniRoute router backend (OpenAI-compatible API).

    OmniRoute runs at http://127.0.0.1:20128/v1 by default and exposes a
    large routed model catalog (``/models``) plus ``/chat/completions``.
    OpenCode uses the same endpoint, so jarvis-ultron and OpenCode share
    one provider gateway. Falls back to MockBrain when OmniRoute is down.
    """

    def __init__(self, base: str = "http://127.0.0.1:20128/v1",
                 model: str = "kiro/claude-sonnet-4.5", api_key: str = "",
                 fallback: Brain | None = None):
        base = (base or "http://127.0.0.1:20128/v1").rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        self.base = base
        self.model = model or "auto"
        self.api_key = api_key or ""
        self.fallback = fallback or MockBrain()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    @staticmethod
    def _content_text(content) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for part in content:
                if isinstance(part, dict):
                    parts.append(str(part.get("text") or part.get("content") or ""))
                elif part:
                    parts.append(str(part))
            return "".join(parts)
        return ""

    def complete(self, system: str, user: str, mode: Mode) -> str:
        try:
            data = _post_json(
                f"{self.base}/chat/completions",
                {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "stream": False,
                },
                headers=self._headers(),
                timeout=600,
            )
            choices = data.get("choices") or []
            if choices:
                text = self._content_text((choices[0].get("message") or {}).get("content"))
                if text:
                    return text
            return self.fallback.complete(system, user, mode)
        except (urllib.error.URLError, OSError, ValueError) as e:
            return self.fallback.complete(system, user, mode) + f" [OmniRoute unreachable: {e}]"

    def health(self) -> dict:
        try:
            data = _get_json(f"{self.base}/models", headers=self._headers(), timeout=15)
            models = [m.get("id", "") for m in (data.get("data") or [])]
            return {
                "backend": "omniroute",
                "online": True,
                "base": self.base,
                "current_model": self.model,
                "models": models,
                "model_available": self.model in models,
            }
        except (urllib.error.URLError, OSError, ValueError) as e:
            return {
                "backend": "omniroute",
                "online": False,
                "base": self.base,
                "current_model": self.model,
                "models": [],
                "model_available": False,
                "error": str(e),
            }

    def list_models(self) -> list[str]:
        try:
            data = _get_json(f"{self.base}/models", headers=self._headers(), timeout=15)
            return [m.get("id", "") for m in (data.get("data") or [])]
        except (urllib.error.URLError, OSError, ValueError):
            return []


def get_brain(settings: Settings) -> Brain:
    name = (settings.brain or "mock").lower()
    if name == "ollama":
        return OllamaBrain(settings.ollama_base, settings.ollama_model)
    if name == "openrouter":
        return OpenRouterBrain(settings.openrouter_api_key, settings.openrouter_model)
    if name == "omniroute":
        return OmniRouteBrain(settings.omniroute_base, settings.omniroute_model, settings.omniroute_api_key)
    return MockBrain()
