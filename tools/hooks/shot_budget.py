#!/usr/bin/env python3
"""PreToolUse hook: per-job screenshot budget for the Chrome extension.

Why: 25 Nov - 2 Dec, ~2,400 screenshots for 100 applications (~20 per job, ~1.5k tokens each,
re-read on every later turn until compaction) were ~30 % of context growth, although
docs/apply_playbook.md already says to use ff.state() / ff.wait() instead. A written rule did not
hold, so this hook enforces it.

Rules (per session):
- at most one screenshot per browser_batch;
- at most BUDGET screenshots per job; the count resets when a job starts or ends
  (`app.py draft|done|queue`, `pipeline.py mark|next`, `portal_login.py`);
- `computer zoom` (a cropped region, much smaller) is always allowed and not counted;
- `python tools/hooks/shot_budget.py grant [n]` adds n (default 1) to the latest session's budget
  for a page that truly cannot be read from the DOM (canvas, CAPTCHA hand-off check).

Modes: `check` (browser tools), `reset` (Bash), `grant` (manual). Fails open on any error.
"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

BUDGET = 3
DIR = Path(tempfile.gettempdir()) / "claude_shot_budget"
RESET = re.compile(r"\b(app\.py\s+(draft|done|queue)|pipeline\.py\s+(mark|next)|portal_login\.py\s+(login|ensure))\b")
# Actions that return a full-page image. Standalone `scroll` returns one too; in a batch it does not.
IMAGE_ACTIONS = {"screenshot"}
STANDALONE_IMAGE_ACTIONS = {"screenshot", "scroll"}


def _path(session):
    safe = re.sub(r"[^A-Za-z0-9_-]", "", str(session or "default"))[:80] or "default"
    return DIR / f"{safe}.json"


def _load(p):
    try:
        return json.loads(p.read_text())
    except Exception:
        return {"used": 0, "extra": 0}


def _save(p, st):
    DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st))


def count_shots(tool_name, tool_input):
    """Full-page screenshots this call would produce."""
    t = tool_input or {}
    if tool_name.endswith("browser_batch"):
        n = 0
        for a in t.get("actions") or []:
            if "computer" in str(a.get("name", "")) and (a.get("input") or {}).get("action") in IMAGE_ACTIONS:
                n += 1
        return n
    if tool_name.endswith("__computer"):
        return 1 if t.get("action") in STANDALONE_IMAGE_ACTIONS else 0
    return 0


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))


def check(d):
    n = count_shots(str(d.get("tool_name", "")), d.get("tool_input"))
    if not n:
        return
    if n > 1:
        deny(f"Screenshot budget: {n} screenshots in one batch; at most 1. Use ff.state() / await ff.wait() "
             "(docs/apply_playbook.md) or computer zoom on a region.")
        return
    p = _path(d.get("session_id"))
    st = _load(p)
    if st["used"] + n > BUDGET + st.get("extra", 0):
        deny(f"Screenshot budget used ({st['used']} this job). Read the page with ff.state() / await ff.wait() / "
             "find / get_page_text, or computer zoom on the widget's region. If the page truly cannot be read "
             "from the DOM, run `python tools/hooks/shot_budget.py grant` once, then retry.")
        return
    st["used"] += n
    _save(p, st)


def reset(d):
    cmd = str((d.get("tool_input") or {}).get("command", ""))
    if RESET.search(cmd):
        _save(_path(d.get("session_id")), {"used": 0, "extra": 0, "t": time.time()})


def grant(n):
    files = sorted(DIR.glob("*.json"), key=lambda f: f.stat().st_mtime) if DIR.exists() else []
    p = files[-1] if files else _path("default")
    st = _load(p)
    st["extra"] = st.get("extra", 0) + n
    _save(p, st)
    print(f"screenshot budget +{n} (used {st['used']}, limit {BUDGET + st['extra']})")


def main(argv):
    mode = argv[1] if len(argv) > 1 else "check"
    if mode == "grant":
        grant(int(argv[2]) if len(argv) > 2 else 1)
        return 0
    try:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        (reset if mode == "reset" else check)(d)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
