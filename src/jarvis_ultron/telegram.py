"""Telegram bot: text + voice notes in, text/audio replies out (stdlib).

Locked to one allowed chat id (TELEGRAM_ALLOWED_CHAT) like OpenUltron.
Voice notes (ogg/opus) are converted to wav with ffmpeg when available,
then transcribed with the configured STT.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request


class TelegramBot:
    def __init__(self, token: str, assistant, stt=None, allowed_chat: int | str | None = None,
                 api_base: str = "https://api.telegram.org", opener=None, converter=None, tts_wav_fn=None):
        self.token = token
        self.assistant = assistant
        self.stt = stt
        self.tts_wav_fn = tts_wav_fn  # callable(text, persona) -> wav bytes: voice-note replies answered with voice
        self.allowed_chat = str(allowed_chat) if allowed_chat is not None else None
        self.api_base = api_base.rstrip("/")
        self._opener = opener or urllib.request.urlopen
        self._converter = converter  # callable(src_path, dst_wav_path) for tests
        self.offset = 0

    def _api(self, method: str, payload: dict) -> dict:
        url = f"{self.api_base}/bot{self.token}/{method}"
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with self._opener(req, timeout=60) as resp:
            return json.loads(resp.read())

    def send_message(self, chat_id, text: str) -> dict:
        return self._api("sendMessage", {"chat_id": chat_id, "text": text[:4000]})

    def send_audio(self, chat_id, wav_bytes: bytes, filename: str = "reply.wav") -> dict:
        url = f"{self.api_base}/bot{self.token}/sendAudio"
        boundary = "----jarvisultron"
        parts = []
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode())
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"{filename}\"\r\n"
            "Content-Type: audio/wav\r\n\r\n".encode() + wav_bytes + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(url, data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
        with self._opener(req, timeout=60) as resp:
            return json.loads(resp.read())

    def get_file_bytes(self, file_id: str) -> bytes:
        info = self._api("getFile", {"file_id": file_id})
        path = (info.get("result") or {}).get("file_path", "")
        url = f"https://api.telegram.org/file/bot{self.token}/{path}"
        with self._opener(url, timeout=60) as resp:
            return resp.read()

    def _voice_to_text(self, file_id: str) -> str:
        if self.stt is None:
            return ""
        data = self.get_file_bytes(file_id)
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "voice.ogg")
            dst = os.path.join(td, "voice.wav")
            with open(src, "wb") as f:
                f.write(data)
            if self._converter is not None:
                self._converter(src, dst)
            elif shutil.which("ffmpeg"):
                subprocess.run(["ffmpeg", "-y", "-i", src, dst], capture_output=True, timeout=60)  # noqa: S603 - fixed argv
            else:
                return self.stt.transcribe(src)
            return self.stt.transcribe(dst)

    def handle_update(self, update: dict) -> str | None:
        msg = update.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        if self.allowed_chat and chat_id != self.allowed_chat:
            return None  # locked to owner's chat
        text = msg.get("text") or ""
        was_voice = False
        if not text and (msg.get("voice") or msg.get("audio")):
            was_voice = True
            file_id = (msg.get("voice") or msg.get("audio")).get("file_id", "")
            text = self._voice_to_text(file_id) if file_id else ""
        if not text:
            return None
        reply = self.assistant.handle(text, speak=False)
        if was_voice and self.tts_wav_fn is not None:
            try:
                wav = self.tts_wav_fn(reply, self.assistant.persona)
                if wav:
                    self.send_audio(chat_id, wav)
                    return reply
            except Exception:
                pass  # fall back to text
        self.send_message(chat_id, reply)
        return reply

    def poll_cycle(self, timeout: int = 25) -> int:
        data = self._api("getUpdates", {"offset": self.offset, "timeout": timeout})
        updates = data.get("result") or []
        for upd in updates:
            self.offset = int(upd.get("update_id", self.offset)) + 1
            self.handle_update(upd)
        return len(updates)

    def run_polling(self, max_cycles: int = 0) -> int:
        cycles = 0
        while max_cycles == 0 or cycles < max_cycles:
            cycles += self.poll_cycle()
        return cycles
