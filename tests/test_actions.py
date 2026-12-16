import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.actions import ToolContext, build_registry
from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode
from jarvis_ultron.router import route


class FakeGoogle:
    def create_draft(self, to, subject, body):
        return "draft-123"


def make(mode=Mode.JARVIS, allow=False, **ctx_kw):
    mem = MemoryStore(":memory:")
    settings = Settings(brain="mock", db_path=":memory:", allow_actions=allow)
    ctx = ToolContext(settings=settings, memory=mem, **ctx_kw)
    return Assistant(settings=settings, memory=mem, mode=mode, registry=build_registry(ctx))


class TestGate(unittest.TestCase):
    def test_jarvis_confirm_needs_approval_then_approve_runs(self):
        launched = []
        a = make(launch_app=lambda app: launched.append(app) or f"Opening {app}.")
        reply = a.handle("open notepad")
        self.assertIn("approval", reply.lower())
        self.assertEqual(launched, [])
        reply2 = a.handle("approve")
        self.assertEqual(launched, ["notepad"])
        self.assertIn("Opening notepad", reply2)

    def test_cancel_pending(self):
        launched = []
        a = make(launch_app=lambda app: launched.append(app) or "ok")
        a.handle("open notepad")
        reply = a.handle("cancel")
        self.assertIn("Cancelled", reply)
        self.assertEqual(launched, [])

    def test_friday_allow_actions_auto_confirm_but_dangerous_gated(self):
        a = make(mode=Mode.FRIDAY, allow=True, launch_app=lambda app: "Opening.",
                 google=FakeGoogle())
        self.assertEqual(a.handle("open notepad"), "Opening.")
        reply = a.execute_tool("gmail_draft", {"to": "x@y.z", "subject": "s", "body": "b"})
        self.assertIn("approval", reply.lower())

    def test_clipboard_and_media(self):
        clip = {}
        media = []
        a = make(mode=Mode.FRIDAY, allow=True,
                 clipboard_set=lambda t: clip.update(text=t),
                 media_key_fn=lambda k: media.append(k))
        a.handle("copy hello world to clipboard")
        self.assertEqual(clip.get("text"), "hello world")
        a.handle("pause the music")
        self.assertIn("play_pause", media)


class _Resp:
    def __init__(self, payload: bytes):
        self._p = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._p


def fake_opener(req, timeout=15):
    url = req.full_url if hasattr(req, "full_url") else str(req)
    if "geocoding" in url:
        return _Resp(json.dumps({"results": [{"name": "Dubai", "country": "UAE", "latitude": 25.2, "longitude": 55.3}]}).encode())
    if "forecast" in url:
        return _Resp(json.dumps({"current": {"temperature_2m": 31.0, "relative_humidity_2m": 40, "weather_code": 0, "wind_speed_10m": 12.0}}).encode())
    if "duckduckgo" in url:
        html = '<a class="result__a" href="https://example.com/a">Example A</a>'
        return _Resp(html.encode())
    raise AssertionError(url)


class TestWebWeather(unittest.TestCase):
    def test_weather_via_assistant(self):
        a = make(opener=fake_opener)
        reply = a.handle("weather in Dubai")
        self.assertIn("Dubai", reply)
        self.assertIn("31.0", reply)

    def test_web_search_via_assistant(self):
        a = make(opener=fake_opener)
        reply = a.handle("search the web for example cats")
        self.assertIn("Example A", reply)


class TestBrowserFetch(unittest.TestCase):
    def test_fake_playwright(self):
        from jarvis_ultron.actions import _browser_fetch

        class Page:
            def goto(self, url, timeout=None):
                pass

            def title(self):
                return "Example Title"

            def inner_text(self, sel):
                return "body text here"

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

        out = _browser_fetch("https://example.com", _factory=lambda: Ctx())
        self.assertIn("Example Title", out)
        self.assertIn("body text here", out)


class TestRouterActions(unittest.TestCase):
    def test_open_site_and_app(self):
        mem = MemoryStore(":memory:")
        r = route("open youtube", memory=mem, current_mode=Mode.JARVIS)
        self.assertEqual(r.action_name, "open_url")
        r = route("open notepad", memory=mem, current_mode=Mode.JARVIS)
        self.assertEqual(r.action_name, "open_app")

    def test_reminder_sets_pending(self):
        mem = MemoryStore(":memory:")
        r = route("remind me to call mom in 5 minutes", memory=mem, current_mode=Mode.JARVIS)
        self.assertTrue(r.handled)
        self.assertEqual(len(mem.pending_reminders()), 1)


if __name__ == "__main__":
    unittest.main()
