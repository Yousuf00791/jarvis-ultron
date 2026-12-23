import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.actions import ToolContext, _browser_screenshot, build_registry
from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.hud import make_server
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.presets import OpenJarvisAdapter, run_preset
from jarvis_ultron.router import route
from jarvis_ultron.modes import Mode


class TestRateLimiter(unittest.TestCase):
    def test_burst_then_deny(self):
        from jarvis_ultron.hud import RateLimiter
        rl = RateLimiter(rate_per_min=60, burst=10)
        for _ in range(10):
            self.assertTrue(rl.allow("k"), "burst requests must be allowed")
        self.assertFalse(rl.allow("k"), "11th request inside burst window must be denied")
        # A different key has its own bucket
        self.assertTrue(rl.allow("other"))

    def test_rate_cap(self):
        from jarvis_ultron.hud import RateLimiter
        rl = RateLimiter(rate_per_min=5, burst=5)
        for _ in range(5):
            self.assertTrue(rl.allow("x"))
        self.assertFalse(rl.allow("x"), "requests beyond rate_per_min must be denied")

    def test_reset_clears_buckets(self):
        from jarvis_ultron.hud import RateLimiter
        rl = RateLimiter(rate_per_min=1, burst=1)
        self.assertTrue(rl.allow("y"))
        self.assertFalse(rl.allow("y"))
        rl.reset()
        self.assertTrue(rl.allow("y"))


class TestHudChat(unittest.TestCase):
    def test_chat_and_reminders_endpoints(self):
        from jarvis_ultron.hud import _rate_limiter_ip, _rate_limiter_key
        _rate_limiter_ip.reset()
        _rate_limiter_key.reset()
        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        _dt = __import__("datetime")
        a.memory.add_reminder("test-reminder", _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=1))
        srv = make_server("127.0.0.1", 0, a)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/chat",
                data=json.dumps({"text": "what is 2 times 3"}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=5) as r:
                data = json.loads(r.read())
            self.assertIn("That is 6", data["reply"])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/reminders", timeout=5) as r:
                pending = json.loads(r.read())["pending"]
            self.assertEqual(len(pending), 1)
        finally:
            srv.shutdown()
            srv.server_close()


class TestBrowserScreenshot(unittest.TestCase):
    def test_fake_playwright_screenshot(self):
        class Page:
            def goto(self, url, timeout=None):
                pass

            def screenshot(self, path):
                Path(path).write_bytes(b"\x89PNGfake")

        class Browser:
            def new_page(self):
                return Page()

            def close(self):
                pass

        class PW:
            class chromium:
                @staticmethod
                def launch(headless=True, **kw):
                    return Browser()

        class Ctx:
            def __enter__(self):
                return PW()

            def __exit__(self, *a):
                return False

        path = _browser_screenshot("https://example.com", _factory=lambda: Ctx())
        self.assertTrue(Path(path).exists())


class TestPresets(unittest.TestCase):
    def test_morning_digest_and_code_assistant(self):
        mem = MemoryStore(":memory:")
        settings = Settings(brain="mock", db_path=":memory:")
        with tempfile.TemporaryDirectory() as td:
            Path(td, "README.md").write_text("# Demo\nA demo project.", encoding="utf-8")
            Path(td, "main.py").write_text("print('hi')\n", encoding="utf-8")
            ctx = ToolContext(settings=settings, memory=mem, workspace=td)
            a = Assistant(settings=settings, memory=mem, registry=build_registry(ctx))
            out = run_preset("code-assistant", a)
            self.assertIn("mock brain", out)  # mock brain received repo evidence
            out2 = run_preset("scheduled-monitor", a)
            self.assertIn("No jobs due", out2)

    def test_openjarvis_adapter_unconfigured(self):
        adapter = OpenJarvisAdapter(command=None)
        adapter.command = None
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OPENJARVIS_COMMAND", None)
            adapter2 = OpenJarvisAdapter()
            with self.assertRaises(RuntimeError):
                adapter2.ask("hello")

    def test_openjarvis_adapter_fake_runner(self):
        adapter = OpenJarvisAdapter(command=["openjarvis", "ask"],
                                    runner=lambda argv, timeout: types.SimpleNamespace(stdout="jarvis says hi", stderr="", returncode=0))
        self.assertEqual(adapter.ask("hello"), "jarvis says hi")


class TestAddressLearning(unittest.TestCase):
    def test_call_me(self):
        mem = MemoryStore(":memory:")
        settings = Settings(brain="mock", db_path=":memory:")
        a = Assistant(settings=settings, memory=mem)
        reply = a.handle("call me Alex")
        self.assertIn("Alex", reply)
        self.assertEqual(mem.recall("address_name"), "Alex")
        r = route("add meeting dentist tomorrow at 15:00", memory=mem, current_mode=Mode.JARVIS)
        self.assertEqual(r.action_name, "calendar_create")


if __name__ == "__main__":
    unittest.main()
