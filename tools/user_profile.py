#!/usr/bin/env python3
"""The user's single profile (user/profile.json). Every track, document builder and form filler reads it;
nothing about the user is kept anywhere else.

  python tools/user_profile.py show [section] [--lang fr]  # compact text for the model; no section = the facts
  python tools/user_profile.py get <dotted.key>            # one value (JSON for lists and objects)
  python tools/user_profile.py set <dotted.key> <value>    # value read as JSON when it parses, else as text
  python tools/user_profile.py add <dotted.list> <value>   # append to a list (a new fact line, a never-claim item)
  python tools/user_profile.py validate                    # required fields + document rules; exit 1 on a problem
  python tools/user_profile.py migrate [--force]           # build it from the pre-split files (see paths.LEGACY)
  python tools/user_profile.py guide <key> [--from <md>]   # store your own version of a skill guide in guides.<key>
  python tools/user_profile.py path                        # where the profile lives

Sections: identity, contact, mail, settings, languages, notes.<education|experience|projects|skills|...>,
never_claim, projects (parents + modules for the CV), screening (form answers), documents.<en|fr> (the fixed
CV strings: photo, contact block, language lines, education and experience titles and dates).
`show` sections: identity contact languages education experience projects skills never_claim screening
documents modules settings (and any other notes key), plus the guides: behavior writing evaluation cv letter
interview (your version of skill files 02-07; without one, `show` names the engine's generic file to read).

A fact the user confirms goes in here at once (`set` / `add`), never only into a draft.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

_CACHE: dict = {"mtime": None, "data": None}
FR_HEADS = {"profil", "formation", "projets", "experience professionnelle", "competences", "langues"}
EDU_HEADS = {"education", "formation"}
EXP_HEADS = {"professional experience", "experience", "work experience", "experience professionnelle", "experiences"}
LANG_HEADS = {"languages", "langues"}
NOTE_KEYS = {"identity": "identity", "education": "education", "professional experience": "experience",
             "independent projects": "projects", "technical skills": "skills"}
# The user's own version of each skill guide (markdown lines in guides.<key>); the tracked skill file is the
# generic engine guide a new user starts from. `show <key>` prints the user's version, else points at the file.
GUIDES = {"behavior": "02-behavioral-profile.md", "writing": "03-writing-style.md", "evaluation": "04-job-evaluation.md",
          "cv": "05-cv-templates.md", "letter": "06-cover-letter-templates.md", "interview": "07-interview-prep.md"}
PLACEHOLDER = re.compile(r"\[[A-Z][A-Z_]{3,}\]")


# ---------------------------------------------------------------- read / write
def path() -> Path:
    return paths.PROFILE if paths.PROFILE.exists() else paths.EXAMPLE / "profile.json"


def load(refresh: bool = False) -> dict:
    p = path()
    try:
        mt = p.stat().st_mtime
    except OSError:
        return {}
    if refresh or _CACHE["mtime"] != (p, mt):
        _CACHE["data"] = json.loads(p.read_text(encoding="utf-8"))
        _CACHE["mtime"] = (p, mt)
    return _CACHE["data"]


def save(d: dict) -> None:
    paths.USER.mkdir(parents=True, exist_ok=True)
    tmp = paths.PROFILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(paths.PROFILE)
    _CACHE["mtime"] = None


def get(dotted: str, default=None):
    cur = load()
    for k in dotted.split(".") if dotted else []:
        if isinstance(cur, list) and k.isdigit() and int(k) < len(cur):
            cur = cur[int(k)]
        elif isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur


def _parse(value: str):
    try:
        return json.loads(value)
    except ValueError:
        return value


def set_value(dotted: str, value, append: bool = False) -> None:
    d = load(refresh=True) if paths.PROFILE.exists() else {}
    keys = dotted.split(".")
    cur = d
    for k in keys[:-1]:
        cur = cur[int(k)] if isinstance(cur, list) else cur.setdefault(k, {})
    last = keys[-1]
    if append:
        tgt = cur[int(last)] if isinstance(cur, list) else cur.setdefault(last, [])
        tgt.append(value)
    elif isinstance(cur, list):
        cur[int(last)] = value
    else:
        cur[last] = value
    save(d)


# ---------------------------------------------------------------- what callers need
def names() -> tuple[str, str]:
    i = get("identity", {}) or {}
    full = i.get("name", "")
    first = i.get("first_name") or (full.split()[0] if full else "")
    last = i.get("last_name") or (" ".join(full.split()[1:]) if full else "")
    return first, last


def contact(key: str, default: str = "") -> str:
    return (get("contact", {}) or {}).get(key, default) or default


def modules_data() -> dict:
    """{"parents": {...}, "modules": [...]} for autodoc / the CV project picker."""
    pr = get("projects", {}) or {}
    if pr.get("modules"):
        return pr
    try:  # pre-split workspace
        return json.loads(paths.LEGACY["modules"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"parents": {}, "modules": []}


def never_claim() -> list[str]:
    return list(get("never_claim", []) or [])


def _fold(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", (s or "").lower()) if not unicodedata.combining(c)).strip()


def cv_lang(cv: dict) -> str:
    heads = {_fold(s.get("heading", "")) for s in cv.get("sections", []) + cv.get("sidebar", [])}
    return "fr" if heads & FR_HEADS else "en"


def hydrate_cv(cv: dict) -> list[str]:
    """Overwrite the profile-owned CV fields (photo, name, contact block, language lines, education and experience
    titles and dates) with the profile's strings for the CV's language. Returns what changed."""
    lang = cv_lang(cv)
    doc = get(f"documents.{lang}", {}) or {}
    changed = []

    def put(obj, key, val, label):
        if val not in (None, "", [], {}) and obj.get(key) != val:
            obj[key] = val
            changed.append(label)

    put(cv, "name", get("identity.name"), "name")
    put(cv, "photo", get("documents.photo"), "photo")
    if isinstance(get("documents.contact"), dict):
        merged = dict(cv.get("contact") or {}, **get("documents.contact"))
        put(cv, "contact", merged, "contact")
    for s in cv.get("sidebar", []):
        if _fold(s.get("heading", "")) in LANG_HEADS and doc.get("languages"):
            put(s, "lines", doc["languages"], "languages")
    for s in cv.get("sections", []):
        h = _fold(s.get("heading", ""))
        block = doc.get("education") if h in EDU_HEADS else doc.get("experience") if h in EXP_HEADS else None
        for e in s.get("entries", []) if block else []:
            hay = _fold(e.get("title", "") + " " + e.get("sub", ""))
            ref = next((r for r in block if _fold(r.get("key", "")) and _fold(r["key"]) in hay), None)
            if ref:
                put(e, "title", ref.get("title"), f"{h}: title")
                put(e, "dates", ref.get("dates"), f"{h}: dates")
    return changed


def hydrate_letter(co: dict) -> list[str]:
    """The letter's sender block (name, contact line) from the profile."""
    changed = []
    name = get("identity.name")
    if name and co.get("name") != name:
        co["name"] = name
        changed.append("name")
    c = get("documents.contact") or get("contact") or {}
    line = " · ".join(x for x in (c.get("location"), c.get("phone"), c.get("email")) if isinstance(x, str) and x)
    if "contactLine" in co and line and co["contactLine"] != line:
        co["contactLine"] = line
        changed.append("contactLine")
    return changed


def validate(d: dict | None = None) -> list[str]:
    d = d if d is not None else load(refresh=True)
    probs = []
    for k in ("identity.name", "contact.email", "contact.phone", "languages", "mail.inboxes"):
        cur = d
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if not cur:
            probs.append(f"missing {k}")
    if not (d.get("documents") or {}).get("en") and not (d.get("documents") or {}).get("fr"):
        probs.append("missing documents.en / documents.fr (the fixed CV strings)")
    try:
        import doc_rules
        for lang in ("en", "fr"):
            text = json.dumps((d.get("documents") or {}).get(lang, {}), ensure_ascii=False)
            probs += [f"documents.{lang}: {p}" for p in doc_rules.problems(text, lang)]
    except ImportError:
        pass
    return probs


# ---------------------------------------------------------------- show
def _line(d: dict) -> str:
    return " | ".join(f"{k} {v}" for k, v in d.items() if v not in (None, "", [], {}))


def show(section: str = "", lang: str = "en") -> str:
    d = load()
    if not d:
        return "no profile: python tools/user_profile.py migrate (existing workspace) or /setup (new user)"
    notes = d.get("notes", {}) or {}
    out = []
    if section in ("", "identity"):
        out.append("identity: " + _line(d.get("identity", {})))
    if section in ("", "contact"):
        out.append("contact: " + _line(d.get("contact", {})))
    if section in ("", "languages"):
        out.append("languages: " + " ; ".join(
            f"{x.get('language')} {x.get('level')}" + (f" ({x['notes']})" if x.get("notes") else "")
            for x in d.get("languages", [])))
    for k in ([k for k in notes if k != "module_rules"] if section == "" else [section] if section in notes else []):
        out.append(f"## {k}")
        out += notes[k]
    if section in ("", "never_claim"):
        out.append("never claim: " + ", ".join(d.get("never_claim", [])))
    if section in ("projects", "modules"):
        md = modules_data()
        for pid, par in md.get("parents", {}).items():
            mods = [m for m in md.get("modules", []) if m.get("parent") == pid]
            out.append(f"{pid}: {par.get('name_' + lang) or par.get('name_en', '')} | {par.get('dates_' + lang) or par.get('dates', '')}"
                       f" | modules: {', '.join(m['id'] for m in mods)}")
            if section == "modules":
                for m in mods:
                    out.append(f"  {m['id']} [{', '.join(m.get('fits', []))}] {m.get('text_' + lang) or m.get('text_en', '')}"
                               f" (tech: {m.get('tech_' + lang) or m.get('tech_en', '')})")
        if section == "modules" and notes.get("module_rules"):
            out += ["## module_rules (yours; the engine default is 11-project-modules.md)"] + notes["module_rules"]
    if section == "screening":
        out += d.get("screening", [])
    if section == "documents":
        out.append(json.dumps({"photo": d.get("documents", {}).get("photo"), "contact": d.get("documents", {}).get("contact"),
                               lang: d.get("documents", {}).get(lang)}, ensure_ascii=False, indent=1))
    if section in ("settings", "mail"):
        out.append(json.dumps(d.get(section, {}), ensure_ascii=False))
    if section in GUIDES:
        mine = (d.get("guides") or {}).get(section)
        out += mine if mine else [f"(no personal {section} guide yet: read .claude/skills/job-application-assistant/"
                                  f"{GUIDES[section]}, the engine default)"]
    if not out:
        return (f"no section {section!r}; try: identity contact languages {' '.join(notes)} never_claim projects modules "
                f"screening documents settings mail {' '.join(GUIDES)}")
    return "\n".join(out)


# ---------------------------------------------------------------- migrate (pre-split workspace -> user/profile.json)
def _split_top(s: str) -> list[str]:
    """Comma list split outside parentheses."""
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return [x.strip(" .") for x in out + [cur] if x.strip(" .")]


def _md_sections(text: str) -> dict[str, list[str]]:
    text = re.sub(r"(?s)\A---.*?---\s*", "", text)
    text = re.sub(r"(?s)<!--.*?-->", "", text)
    secs, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            secs[cur] = []
        elif line.startswith("# "):
            continue
        elif cur:
            secs[cur].append(line.rstrip())
    for k, v in secs.items():
        while v and not v[0].strip():
            v.pop(0)
        while v and not v[-1].strip():
            v.pop()
    return secs


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _fold(s)).strip("_")


def _cv_blocks(newest: int = 80) -> dict:
    """documents.en / documents.fr from the CV JSONs already built (approved strings): language lines from the
    newest CV of each language, education and experience entries merged by key over the newest `newest` CVs."""
    import glob
    import os
    out: dict = {}
    files = sorted(glob.glob(str(paths.ROOT / "cv" / "main_*.json")), key=os.path.getmtime, reverse=True)[:newest]
    for f in files:
        try:
            cv = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        blk = out.setdefault(cv_lang(cv), {})
        for s in cv.get("sidebar", []):
            if _fold(s.get("heading", "")) in LANG_HEADS and s.get("lines"):
                blk.setdefault("languages", s["lines"])
        for s in cv.get("sections", []):
            h = _fold(s.get("heading", ""))
            if h not in EDU_HEADS | EXP_HEADS:
                continue
            ents = blk.setdefault("education" if h in EDU_HEADS else "experience", [])
            for e in s.get("entries", []):
                key = (e.get("sub", "").split(",")[0] if h in EDU_HEADS
                       else re.split(r"\s+[·|–—-]\s+", e.get("title", ""))[-1].split("(")[0]).strip()
                if key and all(_fold(x["key"]) != _fold(key) for x in ents):
                    ents.append({"key": key, "title": e.get("title", ""), "dates": e.get("dates", ""), "sub": e.get("sub", "")})
        if "photo" not in out and cv.get("photo"):
            out["photo"] = cv["photo"]
            out["contact"] = cv.get("contact", {})
    return out


def migrate(force: bool = False) -> str:
    if paths.PROFILE.exists() and not force:
        return f"{paths.PROFILE} exists (use --force to rebuild it from the legacy files)"
    L = paths.LEGACY
    d: dict = {"schema": 1, "identity": {}, "contact": {}, "mail": {}, "settings": {"auto_submit": False,
                                                                                     "portal_passwords": "unique"},
               "languages": [], "notes": {}, "never_claim": [], "projects": {}, "screening": [], "documents": {}}
    try:
        loc = json.loads(L["contact"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        loc = {}
    d["mail"]["inboxes"] = [a for a in loc.pop("work_inboxes", []) if "@" in a]
    d["contact"].update({k: v for k, v in loc.items() if not k.startswith("_")})
    if L["profile_md"].exists():
        secs = _md_sections(L["profile_md"].read_text(encoding="utf-8"))
        for title, lines in secs.items():
            key = NOTE_KEYS.get(_fold(title), _slug(title))
            if key == "identity":
                rest, in_lang = [], False
                for ln in lines:
                    m = re.match(r"-\s+\*\*(.+?):\*\*\s*(.*)", ln)
                    if ln.startswith("### "):
                        in_lang = "language" in ln.lower()
                        continue
                    if in_lang and ln.startswith("|") and not re.match(r"\|\s*-+", ln) and "Language" not in ln:
                        cells = [c.strip() for c in ln.strip("|").split("|")]
                        d["languages"].append({"language": cells[0], "level": cells[1] if len(cells) > 1 else "",
                                               "notes": cells[2] if len(cells) > 2 else ""})
                    elif m:
                        k, v = _slug(m.group(1)), m.group(2).strip()
                        if k in ("phone", "email") and d["contact"].get(k):
                            continue
                        if k == "phone":  # "+33 6 12 34 56 78": the spaces are part of the number
                            d["contact"][k] = "" if v.lower() == "none" else re.split(r"\s+[(\-—]|\s{2,}", v)[0].strip()
                        elif k in ("linkedin", "github", "portfolio", "email"):
                            d["contact"][k] = "" if not v or v.lower() == "none" else v.split()[0]
                        else:
                            d["identity"][k] = v
                    elif ln.strip() and not in_lang:
                        rest.append(ln)
                if rest:
                    d["notes"]["identity"] = rest
                continue
            if key == "skills":
                keep, grab = [], False
                for ln in lines:
                    if ln.startswith("### ") and "not claimed" in ln.lower():
                        grab = True
                        continue
                    if grab and ln.startswith("### "):
                        grab = False
                    if grab and ln.strip():
                        d["never_claim"] += _split_top(re.sub(r"^-\s+", "", ln))
                    elif not grab:
                        keep.append(ln)
                lines = keep
            d["notes"][key] = lines
        name = d["identity"].get("name", "")
        if name:
            d["identity"].setdefault("first_name", name.split()[0])
            d["identity"].setdefault("last_name", " ".join(name.split()[1:]))
    try:
        d["projects"] = json.loads(L["modules"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    if L["screening"].exists():
        t = re.sub(r"(?s)\A---.*?---\s*", "", L["screening"].read_text(encoding="utf-8"))
        d["screening"] = t.strip().splitlines()
    d["documents"] = _cv_blocks()
    import_guides(d)
    save(d)
    probs = validate(d)
    return (f"wrote {paths.PROFILE} ({len(d['notes'])} note sections, {len(d['languages'])} languages, "
            f"{len(d['projects'].get('modules', []))} modules, {len(d['screening'])} screening lines, "
            f"guides: {', '.join(d.get('guides', {})) or 'none'})"
            + ("".join(f"\n  check: {p}" for p in probs)))


def import_guide(d: dict, key: str, src: Path) -> bool:
    """guides.<key> = the markdown lines of src (front matter dropped). False when src still has placeholders."""
    text = re.sub(r"(?s)\A---.*?---\s*", "", src.read_text(encoding="utf-8"))
    if PLACEHOLDER.search(text):
        return False
    d.setdefault("guides", {})[key] = text.strip().splitlines()
    return True


def import_guides(d: dict, force: bool = False) -> list[str]:
    """Copy the personalised skill guides (no [PLACEHOLDER] left) into guides.<key>; returns the keys imported."""
    done = []
    for key, name in GUIDES.items():
        src = paths.SKILL / name
        if src.exists() and (force or key not in d.get("guides", {})) and import_guide(d, key, src):
            done.append(key)
    return done


# ---------------------------------------------------------------- CLI
def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    lang = "en"
    if "--lang" in argv:
        i = argv.index("--lang")
        lang = argv[i + 1] if i + 1 < len(argv) else "en"
        del argv[i:i + 2]
    cmd, rest = argv[0], argv[1:]
    if cmd == "show":
        print(show(rest[0] if rest else "", lang))
        return 0
    if cmd == "get" and rest:
        v = get(rest[0])
        if v is None:
            print(f"{rest[0]}: not set", file=sys.stderr)
            return 1
        print(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
        return 0
    if cmd in ("set", "add") and len(rest) >= 2:
        if not paths.PROFILE.exists():
            print("no user/profile.json yet: python tools/user_profile.py migrate, or /setup")
            return 1
        set_value(rest[0], _parse(" ".join(rest[1:])), append=cmd == "add")
        print(f"{cmd} {rest[0]}")
        return 0
    if cmd == "validate":
        probs = validate()
        for p in probs:
            print("FAIL " + p)
        print("profile ok" if not probs else f"{len(probs)} problem(s)")
        return 1 if probs else 0
    if cmd == "migrate":
        print(migrate("--force" in rest))
        return 0
    if cmd == "guide" and rest and rest[0] in GUIDES:
        if not paths.PROFILE.exists():
            print("no user/profile.json yet: python tools/bootstrap.py init")
            return 1
        d = load(refresh=True)
        src = Path(rest[rest.index("--from") + 1]) if "--from" in rest else paths.SKILL / GUIDES[rest[0]]
        if not import_guide(d, rest[0], src):
            print(f"{src} still has [PLACEHOLDER] tokens: fill them first")
            return 1
        save(d)
        print(f"guides.{rest[0]} <- {src} ({len(d['guides'][rest[0]])} lines)")
        return 0
    if cmd == "path":
        print(path())
        return 0
    print(f"unknown command {cmd}; see --help")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
