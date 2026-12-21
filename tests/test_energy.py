import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
STATIC = ROOT / "src" / "jarvis_ultron" / "static"


class TestEnergyCore(unittest.TestCase):
    def test_page_links_energy_assets(self):
        for marker in (
            "STARK INDUSTRIES",
            "COMMAND INTERFACE",
            "status-island",
            "transcript",
            "/static/app.css",
            "/static/hud.js",
            "prefers-reduced-motion",
            "aria-live",
            "JARVIS",
            "FRIDAY",
            "ULTRON",
        ):
            self.assertIn(marker, _PAGE)

    def test_js_uses_shaders_and_postprocessing(self):
        js = (WEB / "hud.js").read_text(encoding="utf-8")
        for marker in (
            "ShaderMount",
            "godRaysFragmentShader",
            "cloudUniforms",
            "uMorph",
            "UnrealBloomPass",
            "ShaderPass",
            "EffectComposer",
            "setState",
        ):
            self.assertIn(marker, js)

    def test_build_copies_shader_libraries(self):
        script = (ROOT / "scripts" / "build_hud.ps1").read_text(encoding="utf-8")
        self.assertIn("@paper-design", script)
        self.assertIn("postprocessing", script)

    def test_static_paper_and_addons_exist(self):
        self.assertTrue((STATIC / "paper" / "index.js").exists())
        self.assertTrue((STATIC / "three-addons" / "postprocessing" / "UnrealBloomPass.js").exists())


if __name__ == "__main__":
    unittest.main()
