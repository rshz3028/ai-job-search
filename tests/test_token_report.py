"""token_report: attribution of context growth and the compaction replay, on a synthetic transcript."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import token_report as tr  # noqa: E402


def asst(mid, ctx, out, tool=None):
    content = [{"type": "tool_use", "id": tool[0], "name": tool[1], "input": tool[2]}] if tool else []
    return {"type": "assistant", "timestamp": "2026-11-21T10:00:00Z",
            "message": {"id": mid, "usage": {"input_tokens": 0, "cache_read_input_tokens": ctx,
                                             "cache_creation_input_tokens": 0, "output_tokens": out},
                        "content": content}}


def result(tid, text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}}


class TokenReport(unittest.TestCase):
    def transcript(self, lines):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "s.jsonl"
        p.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
        return str(p)

    def test_growth_split_and_reread(self):
        f = self.transcript([
            asst("m1", 50_000, 100, ("t1", "Bash", {"command": "python tools/pipeline.py next --track internship"})),
            result("t1", "x" * 3000),
            asst("m2", 51_100, 200, ("t2", "Read", {"file_path": "D:/r/docs/site_quirks.md"})),
            result("t2", "y" * 500),
            asst("m3", 52_000, 0),
            asst("m4", 20_000, 0),  # compaction
            asst("m5", 21_000, 0),
        ])
        s = tr.scan(f)
        self.assertEqual(s["ctxs"], [50_000, 51_100, 52_000, 20_000, 21_000])
        self.assertEqual(s["processed"], 194_100)
        b, src = {}, __import__("collections").Counter()
        tr.attribute(s["ctxs"], s["growth"], src, b)
        # turn 2: 100 output + 1000 from the pipeline call; re-read on turns 2-3 (compaction at turn 4)
        self.assertEqual(b["shell: pipeline.py next"][1], 1000)
        self.assertEqual(b["shell: pipeline.py next"][2], 2000)
        self.assertEqual(b["read: site_quirks"][1], 700)
        self.assertEqual(b[tr.OUTPUT][1], 300)
        self.assertEqual(b[tr.OTHER][1], 1000)  # turn 5: growth with no tool result
        self.assertEqual(src["shell"], 1000)
        self.assertNotIn("output", src)

    def test_simulate(self):
        ctxs = [50_000, 100_000, 150_000, 200_000, 250_000]
        self.assertEqual(tr.simulate(ctxs, 10**9), sum(ctxs))  # never triggers: same as real
        # trigger 160k: at 200k compacts (cost 220k) to 50k+40k=90k, then grows to 140k
        self.assertEqual(tr.simulate(ctxs, 160_000), 50_000 + 100_000 + 150_000 + 220_000 + 90_000 + 140_000)

    def test_fine_keys(self):
        self.assertEqual(tr.fine_key("Bash", {"command": "cd /d/x && python - <<'EOF'\nprint(1)\nEOF"}), "shell: inline python")
        self.assertEqual(tr.fine_key("mcp__claude-in-chrome__computer", {"action": "screenshot"}), "browser: computer.screenshot")
        self.assertEqual(tr._num_after(["--simulate", "120k"], "--simulate", 1), 120_000)
        self.assertEqual(tr._num_after(["--simulate", "--since"], "--simulate", 7), 7)
        self.assertIsNone(tr._num_after([], "--simulate", 7))


if __name__ == "__main__":
    unittest.main()
