"""Guards for the /add-portal command spec: it writes a portal plugin the search discovers, not a bun CLI skill."""
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
COMMAND = REPO / ".claude" / "commands" / "add-portal.md"


class TestAddPortalCommand(unittest.TestCase):
    def setUp(self):
        self.text = COMMAND.read_text(encoding="utf-8")

    def test_targets_plugin_folders_and_the_contract(self):
        for s in ("tools/portals/", "user/portals/", "search(query, page, cfg)", "tools/portals/README.md"):
            self.assertIn(s, self.text)
        self.assertTrue((REPO / "tools" / "portals" / "README.md").is_file())

    def test_live_test_and_registration_use_the_pipeline(self):
        self.assertIn("python tools/search_all.py --portals <name> --top 1 --track <track>", self.text)
        self.assertIn('"portals"', self.text)

    def test_access_rules_and_no_retired_flow(self):
        self.assertIn("robots_check.py", self.text)
        self.assertIn("guarded(", self.text)
        for retired in ("/scrape", "search-queries.md", "bun run", "settings.json"):
            self.assertNotIn(retired, self.text)


if __name__ == "__main__":
    unittest.main()
