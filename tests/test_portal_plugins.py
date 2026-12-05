"""Portal plugins (tools/portals/<name>.py, user/portals/<name>.py) join search_all.PORTALS without replacing built-ins."""
import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))


class PortalPlugins(unittest.TestCase):
    def test_user_plugin_loads_with_lang_and_cannot_shadow_builtin(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "portals").mkdir()
            (Path(d) / "portals" / "myboard.py").write_text(
                'LANG = "de"\ndef search(query, page, cfg):\n    return [{"company": "A", "title": query, "url": "u"}]\n',
                encoding="utf-8")
            (Path(d) / "portals" / "linkedin.py").write_text("def search(q, p, c):\n    return []\n", encoding="utf-8")
            (Path(d) / "portals" / "broken.py").write_text("raise ImportError('nope')\n", encoding="utf-8")
            old = os.environ.get("AIJOB_USER_DIR")
            os.environ["AIJOB_USER_DIR"] = d
            try:
                import paths
                importlib.reload(paths)
                import search_all
                sa = importlib.reload(search_all)
                self.assertEqual(sa.PORTALS["myboard"]("x", 1, {})[0]["title"], "x")
                self.assertEqual(sa.LANG_ONLY["myboard"], "de")
                self.assertNotEqual(sa.PORTALS["linkedin"].__module__, "portal_linkedin")
                self.assertTrue(any("broken.py" in m for m in sa.PLUGIN_PROBLEMS))
                self.assertTrue(any("linkedin" in m and "already" in m for m in sa.PLUGIN_PROBLEMS))
                self.assertIn("arbeitnow", sa.PORTALS)  # the shipped example
            finally:
                if old is None:
                    os.environ.pop("AIJOB_USER_DIR")
                else:
                    os.environ["AIJOB_USER_DIR"] = old
                import paths
                importlib.reload(paths)
                importlib.reload(sys.modules["search_all"])


if __name__ == "__main__":
    unittest.main()
