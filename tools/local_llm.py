#!/usr/bin/env python3
"""Optional local model (Ollama) for cheap extraction / classification jobs. Fails soft: every call
returns None when Ollama is not running, so callers keep their deterministic path.

Config: env OLLAMA_HOST (default http://127.0.0.1:11434), LOCAL_LLM_MODEL (default qwen2.5:3b, fits
a 4 GB GPU at Q4), LOCAL_LLM=off disables it.

Setup (once):  winget install Ollama.Ollama   then   ollama pull qwen2.5:3b
CLI: python tools/local_llm.py status | ask "<prompt>"
"""
import json
import os
import sys
import urllib.request

HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not HOST.startswith("http"):
    HOST = "http://" + HOST
MODEL = os.environ.get("LOCAL_LLM_MODEL", "qwen2.5:3b")


def _post(path: str, body: dict, timeout: float):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def available() -> bool:
    if os.environ.get("LOCAL_LLM", "").lower() in ("off", "0", "no"):
        return False
    try:
        with urllib.request.urlopen(HOST + "/api/tags", timeout=1.5) as r:
            tags = json.loads(r.read())
        return any(m.get("name", "").split(":")[0] == MODEL.split(":")[0] for m in tags.get("models", []))
    except Exception:
        return False


def ask(prompt: str, fmt_json: bool = False, timeout: float = 120) -> str | None:
    if not available():
        return None
    body = {"model": MODEL, "prompt": prompt, "stream": False,
            "options": {"temperature": 0, "num_ctx": 8192}}
    if fmt_json:
        body["format"] = "json"
    try:
        return _post("/api/generate", body, timeout).get("response")
    except Exception:
        return None


def ask_json(prompt: str, timeout: float = 120):
    out = ask(prompt, fmt_json=True, timeout=timeout)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "status":
        print(f"local_llm: {'ready' if available() else 'off'} ({MODEL} at {HOST})")
        return 0
    if cmd == "ask" and len(argv) > 2:
        print(ask(argv[2]) or "local_llm: off")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
