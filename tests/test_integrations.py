import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.adb import AdbClient, AdbResult
from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.google import GoogleClient
from jarvis_ultron.mcp_client import McpClient
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.research import deep_research
from jarvis_ultron.telegram import TelegramBot


class _Resp:
    def __init__(self, payload: bytes):
        self._p = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._p


class TestGoogle(unittest.TestCase):
    def test_list_messages_parses_headers(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as td:
            tok = os.path.join(td, "tok.json")
            Path(tok).write_text(json.dumps({"access_token": "x"}), encoding="utf-8")

            def opener(req, timeout=30):
                url = req.full_url
                if url.endswith("/messages?maxResults=5&q=in%3Ainbox"):
                    return _Resp(json.dumps({"messages": [{"id": "1"}]}).encode())
                return _Resp(json.dumps({
                    "snippet": "hello there",
                    "payload": {"headers": [{"name": "Subject", "value": "Hi"}, {"name": "From", "value": "A <a@b.c>"}]},
                }).encode())

            client = GoogleClient(token_path=tok, opener=opener)
            msgs = client.list_messages()
            self.assertEqual(msgs[0]["subject"], "Hi")
            self.assertEqual(msgs[0]["from"], "A <a@b.c>")


class TestAdb(unittest.TestCase):
    def test_devices_and_screencap_with_fake_runner(self):
        def runner(args, timeout=30):
            if args[1] == "devices":
                return AdbResult(0, b"List of devices attached\nemulator-1\tdevice\n")
            return AdbResult(0, b"\x89PNGfake")

        client = AdbClient(adb_path="adb", runner=runner)
        self.assertEqual(client.devices(), ["emulator-1"])
        self.assertTrue(client.screencap_png().startswith(b"\x89PNG"))


class TestMcp(unittest.TestCase):
    def test_client_handshake_list_call(self):
        def request_fn(method, params):
            if method == "initialize":
                return {"protocolVersion": "2024-11-05"}
            if method == "tools/list":
                return {"tools": [{"name": "echo"}]}
            if method == "tools/call":
                return {"content": [{"type": "text", "text": f"echo:{params['arguments'].get('msg','')}"}]}
            raise AssertionError(method)

        client = McpClient("test", request_fn=request_fn, notify_fn=lambda m, p: None)
        self.assertEqual([t["name"] for t in client.list_tools()], ["echo"])
        self.assertEqual(client.call_tool("echo", {"msg": "hi"}), "echo:hi")


class TestResearch(unittest.TestCase):
    def test_deep_research_with_fakes(self):
        class Brain:
            def complete(self, system, user, mode):
                return "SYNTHESIS [1]"

        from jarvis_ultron.modes import PERSONAS, Mode

        out = deep_research(
            "robots",
            brain=Brain(), persona=PERSONAS[Mode.JARVIS],
            search_fn=lambda q: [{"title": "T", "url": "https://ex.com/1"}],
            fetch_fn=lambda u: "evidence about robots",
        )
        self.assertEqual(out, "SYNTHESIS [1]")


class TestTelegram(unittest.TestCase):
    def test_text_update_replies(self):
        def opener(req, timeout=60):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if url.endswith("/getUpdates"):
                return _Resp(json.dumps({"result": [{"update_id": 1, "message": {"chat": {"id": 42}, "text": "hello"}}]}).encode())
            return _Resp(json.dumps({"ok": True, "result": {}}).encode())

        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        bot = TelegramBot("TOKEN", a, allowed_chat=42, opener=opener)
        self.assertEqual(bot.poll_cycle(), 1)
        self.assertEqual(bot.offset, 2)


if __name__ == "__main__":
    unittest.main()
