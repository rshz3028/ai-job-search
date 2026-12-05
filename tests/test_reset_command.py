"""Guards for /reset's two scopes: documents and profile.

Both scopes have the same failure mode - /reset promises a clean slate it
does not deliver, because something that writes personal data is missing
from the Step 1 preview the user confirms and from the Step 3 execution.

Documents scope: /reset ends its documents pass by telling the user "The
`documents/` folder is now empty." That statement is only true if every
personal-data drop folder is actually covered by both the Step 1 preview
and the Step 3 delete block. `documents/postings/` was missing from both
while being documented in documents/README.md and protected as personal
data by tools/security_guards.py (review finding F26, 2026-08-19), so a
reset silently kept the user's hand-pasted job postings.

Profile scope: the same class of gap, one scope over. Everything /setup writes lives in the user layer
(user/profile.json, user/rules.json, user/CLAUDE.md, user/tracks/); /reset profile must preview every one of those
files and reset them through tools/bootstrap.py reset, which backs the layer up before recreating it from
user.example/.

Both file lists are derived - the documents folders from the repository
tree, the profile files from /setup Step 3's own headings - so a new drop
folder or a new /setup target fails this test until /reset covers it.
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    from tests._bash import find_bash
except ImportError:  # `python -m unittest discover -s tests` imports test modules top-level
    from _bash import find_bash

REPO = Path(__file__).resolve().parent.parent
RESET = REPO / ".claude" / "commands" / "reset.md"
SETUP = REPO / ".claude" / "commands" / "setup.md"
BASH = find_bash()


def tracked_document_subfolders():
    """Names of documents/ subfolders tracked in git (ignores local noise)."""
    out = subprocess.run(
        ["git", "ls-files", "documents/"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    folders = set()
    for line in out.splitlines():
        parts = line.split("/")
        if len(parts) >= 3:  # documents/<subfolder>/<file...>
            folders.add(parts[1])
    return folders


class TestResetCoversEveryDocumentsSubfolder(unittest.TestCase):
    def setUp(self):
        self.text = RESET.read_text(encoding="utf-8")
        self.folders = tracked_document_subfolders()
        # The tree must actually contain the folders this test is about,
        # or the assertions below would pass vacuously.
        self.assertGreaterEqual(len(self.folders), 5, self.folders)

    def test_preview_lists_every_subfolder(self):
        missing = [
            f for f in sorted(self.folders) if f"documents/{f}/" not in self.text
        ]
        self.assertEqual(
            missing,
            [],
            "reset.md's preview never mentions these documents/ subfolders, "
            f"so the user confirms a deletion list that omits them: {missing}",
        )

    @unittest.skipUnless(BASH, "requires Bash to replay the documented /reset command")
    def test_delete_block_removes_every_subfolder(self):
        # Exercise the deletion contract, rather than requiring one particular
        # spelling of rm. Keep deriving the folder set from git so a newly
        # tracked document root still has to be handled by the real command.
        section = self.text.split("### Documents reset", 1)[1]
        script = re.search(r"```bash\n(.*?)```", section, re.S).group(1)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in self.folders:
                path = root / "documents" / folder
                path.mkdir(parents=True)
                (path / ".gitkeep").write_text("Keep scaffold.\n")
                (path / "user.txt").write_text("Remove document.\n")
            result = subprocess.run([BASH, "-c", script], cwd=root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            for folder in self.folders:
                path = root / "documents" / folder
                self.assertEqual([entry.name for entry in path.iterdir()], [".gitkeep"])
                self.assertEqual((path / ".gitkeep").read_text(), "Keep scaffold.\n")


def section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin: text.index(end, begin + len(start))]


def setup_step3_targets():
    """The files /setup Step 3 writes, read from its own '### N. Verb `target`' headings."""
    text = SETUP.read_text(encoding="utf-8")
    step3 = section(text, "## Step 3: Generate Profile Files", "## Step 4")
    return re.findall(r"^###\s+\d+\.\s+\w+\s+`([^`]+)`", step3, re.MULTILINE)


class TestResetCoversEverythingSetupWrites(unittest.TestCase):
    def setUp(self):
        self.reset = RESET.read_text(encoding="utf-8")
        self.targets = setup_step3_targets()
        self.assertGreaterEqual(len(self.targets), 4, self.targets)

    def test_step1_reads_every_setup_target(self):
        step1 = section(self.reset, "Read the current state of these files", "Present as:")
        for t in self.targets:
            with self.subTest(target=t):
                self.assertIn(f"`{t}`", step1)

    def test_preview_lists_every_setup_target(self):
        preview = section(self.reset, "## Profile reset will clear:", "The following files are NOT touched")
        for t in self.targets:
            with self.subTest(target=t):
                self.assertIn(t, preview)

    def test_preserved_list_claims_no_setup_target(self):
        kept = section(self.reset, "The following files are NOT touched", "```")
        for t in self.targets:
            with self.subTest(target=t):
                self.assertNotIn(t, kept)

    def test_execution_uses_the_backing_up_reset(self):
        body = section(self.reset, "### Profile reset", "### Documents reset")
        self.assertIn("python tools/bootstrap.py reset", body)
        self.assertIn("backups/", body)


class TestBootstrapResetBacksUpThenRestoresTheExample(unittest.TestCase):
    def test_reset_on_a_scratch_user_layer(self):
        with TemporaryDirectory() as directory:
            user = Path(directory) / "user"
            (user / "tracks").mkdir(parents=True)
            (user / "profile.json").write_text('{"identity": {"name": "Old Name"}}', encoding="utf-8")
            (user / "tracks" / "mine.json").write_text("{}", encoding="utf-8")
            env = {**__import__("os").environ, "AIJOB_USER_DIR": str(user), "PYTHONIOENCODING": "utf-8"}
            result = subprocess.run([sys.executable, str(REPO / "tools" / "bootstrap.py"), "reset"],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            backups = list((Path(directory) / "backups").iterdir())
            self.assertEqual(len(backups), 1)
            self.assertIn("Old Name", (backups[0] / "profile.json").read_text(encoding="utf-8"))
            self.assertTrue((backups[0] / "tracks" / "mine.json").exists())
            self.assertFalse((user / "tracks").exists())
            for name in ("profile.json", "rules.json", "CLAUDE.md"):
                self.assertEqual((user / name).read_bytes(), (REPO / "user.example" / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
