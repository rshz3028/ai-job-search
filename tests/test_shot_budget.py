import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "tools" / "hooks" / "shot_budget.py"


def run(mode, payload, tmp_path):
    env = {"TEMP": str(tmp_path), "TMP": str(tmp_path), "TMPDIR": str(tmp_path), "SYSTEMROOT": "C:\\Windows", "PATH": ""}
    r = subprocess.run([sys.executable, str(HOOK), mode], input=json.dumps(payload).encode(),
                       capture_output=True, env=env, timeout=20)
    return r.stdout.decode().strip()


def shot(sid="s1"):
    return {"session_id": sid, "tool_name": "mcp__claude-in-chrome__computer", "tool_input": {"action": "screenshot"}}


def denied(out):
    return bool(out) and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_budget_then_deny_then_reset(tmp_path):
    for _ in range(3):
        assert not denied(run("check", shot(), tmp_path))
    assert denied(run("check", shot(), tmp_path))
    run("reset", {"session_id": "s1", "tool_name": "Bash",
                  "tool_input": {"command": "python tools/app.py done 12 --id 5"}}, tmp_path)
    assert not denied(run("check", shot(), tmp_path))


def test_unrelated_bash_does_not_reset(tmp_path):
    for _ in range(3):
        run("check", shot(), tmp_path)
    run("reset", {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "python tools/tracker.py stats"}}, tmp_path)
    assert denied(run("check", shot(), tmp_path))


def test_batch_with_two_screenshots_denied(tmp_path):
    a = {"name": "computer", "input": {"action": "screenshot"}}
    p = {"session_id": "s2", "tool_name": "mcp__claude-in-chrome__browser_batch", "tool_input": {"actions": [a, a]}}
    assert denied(run("check", p, tmp_path))


def test_zoom_and_clicks_free(tmp_path):
    acts = [{"name": "computer", "input": {"action": "left_click"}}, {"name": "computer", "input": {"action": "zoom"}},
            {"name": "computer", "input": {"action": "scroll"}}]
    p = {"session_id": "s3", "tool_name": "mcp__claude-in-chrome__browser_batch", "tool_input": {"actions": acts}}
    for _ in range(10):
        assert not denied(run("check", p, tmp_path))


def test_sessions_are_separate(tmp_path):
    for _ in range(3):
        run("check", shot("a"), tmp_path)
    assert not denied(run("check", shot("b"), tmp_path))


def test_bad_input_fails_open(tmp_path):
    env = {"TEMP": str(tmp_path), "TMP": str(tmp_path), "SYSTEMROOT": "C:\\Windows", "PATH": ""}
    r = subprocess.run([sys.executable, str(HOOK), "check"], input=b"not json", capture_output=True, env=env, timeout=20)
    assert r.returncode == 0 and not r.stdout.strip()
