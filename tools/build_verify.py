#!/usr/bin/env python3
"""Build a hand-tailored CV and/or letter JSON and run every mechanical check, printing one line per check.

  python tools/build_verify.py cv/main_<base>.json [cover_letters/cover_<base>.json] [--company Name]

Builds DOCX -> PDF with the profile's templates (tools/docbuild.py), then checks the engine rules (page count
= 1, email and phone as literal text, last tech term present (clipping), no garbage glyphs, letter closing
present, no long dashes in letter prose) and the user's hard rules from user/rules.json (tools/doc_rules.py:
forbidden phrases, never-claim terms, required phrases such as 'available immediately').
With --company, copies the delivery files into documents/applications/<base>/.

Output: `PASS check` / `FAIL check: detail`, then `RESULT ok|fail`. Exit 1 on any failure.
The visual Read of each PDF stays a separate step (see docs/apply_playbook.md A6 for when it is needed).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc_rules  # noqa: E402  (user/rules.json)
import docbuild  # noqa: E402  (run, build_one, pages, text_of, contact, delivery names)

ROOT = docbuild.ROOT
pages, text_of = docbuild.pages, docbuild.text_of


def last_tech(cv):
    for sec in reversed(cv.get("sections", [])):
        for e in reversed(sec.get("entries", []) or []):
            if e.get("tech"):  # last term long enough to be distinctive ("C" or "Go" is everywhere)
                terms = [t.strip() for t in re.split(r"[,;]", e["tech"]) if t.strip()]
                for t in reversed(terms):
                    w = max(t.split(), key=len)
                    if len(w) >= 3:
                        return w.strip("()")
    for blk in reversed(cv.get("sidebar", [])):
        for b in reversed(blk.get("bullets", []) or []):
            return re.split(r"[,(]", b)[-1].strip().split()[0] if b.strip() else None
    return None


def main(argv):
    company = None
    if "--company" in argv:
        i = argv.index("--company")
        company = argv[i + 1]
        del argv[i:i + 2]
    if not argv:
        print(__doc__)
        return 2
    results, docs = [], {}
    for path in argv:
        p = os.path.abspath(path)
        d, name = os.path.split(p)
        kind = "cv" if os.path.basename(d) == "cv" else "letter"
        data = json.load(open(p, encoding="utf-8"))
        try:
            pdf = docbuild.build_one(os.path.relpath(d, ROOT), name[:-5], docbuild.template(kind))
        except Exception as exc:  # build error: one line, tail only
            results.append((False, f"build {kind}", str(exc).strip().splitlines()[-1][:160]))
            continue
        docs[kind] = (data, pdf)
        n = pages(pdf)
        results.append((n == 1, f"{kind} 1 page", f"{n} pages"))
        t = text_of(pdf)
        if kind == "cv":
            c = docbuild.contact()
            for s in [x for x in (c.get("email", ""), (c.get("phone", "").split() or [""])[-1]) if x]:
                results.append((s in t, f"cv text has {'email' if '@' in s else 'phone'}", "missing (icon-only?)"))
            lt = last_tech(data)
            results.append((bool(lt) and lt in t, f"cv last tech term '{lt}'", "missing: bottom row clipped"))
            results.append(("(cid:" not in t and "�" not in t, "cv text layer clean", "garbage glyphs"))
        else:
            closing = data.get("closing", "Sincerely,").rstrip(",")
            results.append((closing in t, f"letter closing '{closing}'", "missing: letter clipped"))
            dash = [p for p in data.get("paragraphs", []) if "—" in p or "–" in p]
            results.append((not dash, "letter prose has no long dashes", f"{len(dash)} paragraph(s)"))
        results += doc_rules.checks(json.dumps(data, ensure_ascii=False), kind)
    if company and "cv" in docs:
        base = os.path.basename(docs["cv"][1])[5:-4]  # main_<base>.pdf
        app = os.path.join(ROOT, "documents", "applications", base)
        os.makedirs(app, exist_ok=True)
        fr = "letter" in docs and docs["letter"][0].get("closing", "") == (doc_rules.closing("fr") or "Sincèrement,")
        cv_name, letter_name = docbuild.delivery_names(company, fr)
        pairs = [(docs["cv"][1], cv_name + ".pdf")]
        if "letter" in docs:
            pairs.append((docs["letter"][1], letter_name + ".pdf"))
        for src, dst in pairs:
            shutil.copy(src, os.path.join(app, dst))
            shutil.copy(src[:-4] + ".docx", os.path.join(app, dst[:-4] + ".docx"))
        print("delivery:", os.path.relpath(app, ROOT), "|", ", ".join(d for _, d in pairs))
    ok = all(r[0] for r in results)
    for passed, name, detail in results:
        print(f"PASS {name}" if passed else f"FAIL {name}: {detail}")
    print("RESULT", "ok" if ok else "fail", "| visual Read: only when docs/apply_playbook.md A6 asks for it")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
