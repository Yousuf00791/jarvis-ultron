import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.hud import _PAGE, make_server
from jarvis_ultron.memory import MemoryStore

STATIC = Path(__file__).resolve().parents[1] / "src" / "jarvis_ultron" / "static"


class TestStaticAssets(unittest.TestCase):
    def test_page_links_bundled_assets(self):
        self.assertIn("/static/app.css", _PAGE)
        self.assertIn("/static/hud.js", _PAGE)
        self.assertIn("/static/gsap.min.js", _PAGE)
        self.assertIn("/static/three.module.js", _PAGE)
        js = (STATIC / "hud.js").read_text(encoding="utf-8")
        self.assertIn("from 'three'", js)

    def test_tokens_css_contains_palette(self):
        css = (STATIC / "tokens.css").read_text(encoding="utf-8")
        for token in ("--color-jarvis", "--color-friday", "--color-ultron"):
            self.assertIn(token, css)
        for hex_code in ("#5ff2ff", "#ffb545", "#ff453a"):
            self.assertIn(hex_code, css.lower())

    def test_static_route_serves_css(self):
        settings = Settings(brain="mock", db_path=":memory:")
        a = Assistant(settings=settings, memory=MemoryStore(":memory:"))
        srv = make_server("127.0.0.1", 0, a)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/static/tokens.css", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("text/css", r.headers.get("Content-Type", ""))
                self.assertIn("--color-jarvis", r.read().decode())
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
