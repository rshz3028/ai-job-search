"""python tools/ats list | which <url> | quirks <url|name> | add <name> "<finding>"  (see tools/ats/__init__.py)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

import ats  # noqa: E402


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help"}:
        print(ats.__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "list":
        for n in ats.names():
            i = ats.info(n)
            q = ats.DIR / n / "quirks.md"
            k = sum(1 for ln in q.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")) if q.exists() else 0
            sub = "submitter" if (ats.DIR / n / "apply.py").exists() else ""
            print(f"{n:18} presets={','.join(i.get('presets', {})) or '-':16} quirks={k:<3} {sub}")
        return 0
    if cmd == "which" and rest:
        print(ats.for_url(rest[0]) or "unknown")
        return 0
    if cmd == "quirks" and rest:
        print(ats.quirks(rest[0]))
        return 0
    if cmd == "add" and len(rest) >= 2:
        print(ats.add(rest[0], " ".join(rest[1:])))
        return 0
    print(ats.__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
