from __future__ import annotations

from .brain import Brain, get_brain
from .config import Settings
from .memory import MemoryStore
from .modes import Mode, PERSONAS, parse_mode, strip_wake_word
from .router import route
from .voice import PrintTTS


class Assistant:
    """Orchestrator: wake/mode -> instant router -> brain -> TTS. Logs to memory."""

    def __init__(
        self,
        settings: Settings | None = None,
        brain: Brain | None = None,
        tts=None,
        memory: MemoryStore | None = None,
        mode: Mode = Mode.JARVIS,
    ):
        self.settings = settings or Settings.from_env()
        self.brain = brain or get_brain(self.settings)
        self.tts = tts or PrintTTS()
        self.memory = memory or MemoryStore(self.settings.db_path)
        self.mode = mode

    @property
    def persona(self):
        return PERSONAS[self.mode]

    def switch_mode(self, mode: Mode) -> str:
        self.mode = mode
        p = PERSONAS[mode]
        return f"{p.display} online. {p.greeting}"

    def handle(self, text: str) -> str:
        original = text.strip()
        if not original:
            return self.persona.greeting

        # /mode ultron command (CLI + HUD)
        if original.lower().startswith("/mode"):
            target = parse_mode(original)
            reply = self.switch_mode(target) if target else "Usage: /mode jarvis|friday|ultron"
            self.memory.log("assistant", reply, self.mode.value)
            self.tts.speak(reply, self.persona)
            return reply

        # Wake word: "Ultron, ..." switches persona mid-conversation
        cleaned, wake_mode = strip_wake_word(original)
        if wake_mode is not None:
            self.mode = wake_mode
        user_text = cleaned or original

        self.memory.log("user", user_text, self.mode.value)

        result = route(user_text, self.memory, self.mode)
        if result.handled:
            if result.switch_mode is not None:
                self.mode = result.switch_mode
            reply = result.text
        else:
            system = self.persona.system_prompt
            facts = self.memory.facts_context()
            if facts:
                system = system + " " + facts
            reply = self.brain.complete(system, user_text, self.mode)

        self.memory.log("assistant", reply, self.mode.value)
        self.tts.speak(reply, self.persona)
        return reply
