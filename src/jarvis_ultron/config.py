from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Settings:
    brain: str = "mock"  # mock | ollama | openrouter | omniroute
    ollama_base: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:2b"
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/free"
    omniroute_base: str = "http://127.0.0.1:20128/v1"
    omniroute_api_key: str = ""
    omniroute_model: str = "kiro/claude-sonnet-4.5"
    opencode_model: str = ""  # optional provider/model for OpenCode CLI delegation
    db_path: str = "data/jarvis_ultron.db"
    embed: str = "hash"  # hash (offline) | ollama (nomic-embed-text etc.)
    embed_model: str = "nomic-embed-text"
    workspace: str = ""  # sandbox root for file/shell tools; default cwd
    piper_dir: str = "data/piper"
    user_name: str = ""
    allow_actions: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            brain=os.environ.get("JARVIS_BRAIN", "mock"),
            ollama_base=os.environ.get("OLLAMA_BASE", "http://127.0.0.1:11434"),
            ollama_model=os.environ.get("OLLAMA_MODEL", "qwen3.5:2b"),
            openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", ""),
            openrouter_model=os.environ.get("OPENROUTER_MODEL", "openrouter/free"),
            omniroute_base=(
                os.environ.get("OMNIROUTE_BASE_URL")
                or os.environ.get("OMNIROUTE_URL")
                or "http://127.0.0.1:20128/v1"
            ),
            omniroute_api_key=os.environ.get("OMNIROUTE_API_KEY", ""),
            omniroute_model=os.environ.get("OMNIROUTE_MODEL", "kiro/claude-sonnet-4.5"),
            opencode_model=os.environ.get("OPENCODE_MODEL", ""),
            db_path=os.environ.get("JARVIS_DB", "data/jarvis_ultron.db"),
            embed=os.environ.get("JARVIS_EMBED", "hash"),
            embed_model=os.environ.get("EMBED_MODEL", "nomic-embed-text"),
            workspace=os.environ.get("JARVIS_WORKSPACE", ""),
            piper_dir=os.environ.get("PIPER_DIR", "data/piper"),
            user_name=os.environ.get("JARVIS_USER_NAME", ""),
            allow_actions=os.environ.get("JARVIS_ALLOW_ACTIONS", "") == "1",
        )
