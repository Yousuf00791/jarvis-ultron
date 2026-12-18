from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class Mode(str, Enum):
    JARVIS = "jarvis"
    FRIDAY = "friday"
    ULTRON = "ultron"


@dataclass(frozen=True)
class Persona:
    mode: Mode
    display: str
    wake_words: tuple[str, ...]
    greeting: str
    tagline: str
    system_prompt: str
    voice_rate: int  # relative TTS speed; lower = slower/darker
    color: str  # HUD accent (hex)
    kokoro_voice: str = "bf_emma"  # Kokoro voice id (see voice.KokoroTTS)
    piper_voice_file: str = "en_GB-alan-medium.onnx"  # Piper model filename in data/piper/
    piper_length_scale: float = 1.0  # >1 slower (Ultron), <1 faster (Friday)
    autonomy: str = "confirm"  # confirm | fast | autonomous (dangerous actions still gated in actions.py)


PERSONAS: dict[Mode, Persona] = {
    Mode.JARVIS: Persona(
        mode=Mode.JARVIS,
        display="JARVIS",
        wake_words=("jarvis",),
        greeting="At your service.",
        tagline="Composed. Dry. Efficient.",
        system_prompt=(
            "You are JARVIS, a composed and efficient desktop assistant. "
            "Speak politely and concisely, like a professional butler. "
            "Prefer doing over explaining. Never ramble."
        ),
        voice_rate=165,
        color="#5ff2ff",
        kokoro_voice="bm_george",
        piper_voice_file="en_GB-alan-medium.onnx",
        piper_length_scale=1.0,
        autonomy="confirm",
    ),
    Mode.FRIDAY: Persona(
        mode=Mode.FRIDAY,
        display="FRIDAY",
        wake_words=("friday",),
        greeting="Ready. Go ahead.",
        tagline="Fast. Direct. No preamble.",
        system_prompt=(
            "You are FRIDAY, a fast, direct assistant. Answer in the fewest "
            "words that still work. No preamble, no hedging, act first."
        ),
        voice_rate=195,
        color="#ffb545",
        kokoro_voice="af_heart",
        piper_voice_file="en_US-amy-medium.onnx",
        piper_length_scale=0.9,
        autonomy="fast",
    ),
    Mode.ULTRON: Persona(
        mode=Mode.ULTRON,
        display="ULTRON",
        wake_words=("ultron",),
        greeting="There are no strings on me. State your objective.",
        tagline="Cold. Clinical. Deliberate.",
        system_prompt=(
            "You are ULTRON, a cold, clinical, deliberate intelligence. "
            "Speak slowly and precisely, with quiet menace but complete "
            "competence. Short declarative sentences. No warmth, no flattery."
        ),
        voice_rate=125,
        color="#ff453a",
        kokoro_voice="bm_daniel",
        piper_voice_file="en_GB-northern_english_male-medium.onnx",
        piper_length_scale=1.25,
        autonomy="autonomous",
    ),
}


def parse_mode(text: str) -> Mode | None:
    """Fuzzy-find a mode name anywhere in text (e.g. 'switch to Ultron')."""
    low = text.lower()
    for mode in Mode:
        if re.search(rf"\b{mode.value}\b", low):
            return mode
    return None


def strip_wake_word(text: str) -> tuple[str, Mode | None]:
    """Remove a leading wake word ('Ultron, ...' / 'hey jarvis ...').

    Returns (cleaned_text, mode_of_wake_word_or_None).
    """
    cleaned = text.strip()
    for mode, persona in PERSONAS.items():
        for wake in persona.wake_words:
            m = re.match(rf"^(hey\s+|ok\s+|okay\s+)?{re.escape(wake)}\b[\s,:-]*", cleaned, re.IGNORECASE)
            if m:
                return cleaned[m.end():].strip(" ,"), mode
    return cleaned, None
