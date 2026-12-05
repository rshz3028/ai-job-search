"""autodoc: template-driven CV + cover letter (no hand writing per job), for bulk postings of one employer.

posting text -> theme scoring -> CV json + letter json (from grounded snippets only)
-> docx/pdf build (tools/docbuild.py) -> automatic verification -> application folder.

Usage
  python tools/autodoc.py build-ext <spec.json> ...    # spec: {company,title,location,id,url,description[,theme,hook,extra,slug]}
  python tools/autodoc.py build-db <id> ...            # a data/jobs.db posting (e.g. from `pipeline.py bulk`)

Content is the user's: the grounded snippets, themes and letter sentences live in user/autodoc.json, the fixed
strings (name, photo, contact, languages, education, experience titles and dates) and the project modules in
user/profile.json, the banned terms in user/rules.json. This file holds only the composer. Add a theme or a
snippet in user/autodoc.json; never write per-job claims by hand.
"""
import html
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc_rules  # noqa: E402
import docbuild  # noqa: E402
import paths  # noqa: E402
import user_profile  # noqa: E402

ROOT = docbuild.ROOT
run, build_one, norm = docbuild.run, docbuild.build_one, docbuild.norm


def _content() -> dict:
    p = paths.USER / "autodoc.json"
    if not p.exists():
        raise SystemExit("autodoc needs user/autodoc.json (the user's grounded snippets and themes); "
                         "see user.example/autodoc.json")
    return json.loads(p.read_text(encoding="utf-8"))


C = _content() if (paths.USER / "autodoc.json").exists() else {}
LANGC = C.get("lang", "fr")
THEMES = C.get("themes", {})
MD = user_profile.modules_data()
MOD, PAR = {m["id"]: m for m in MD.get("modules", [])}, MD.get("parents", {})


def _doc(key, default=None):
    return user_profile.get(f"documents.{LANGC}.{key}", default)


# ---------------------------------------------------------------- text helpers
def slugify(s, n=60):
    s = re.sub(r"^(stage|internship)\s*[-–:]*\s*", "", norm(s))
    s = re.sub(r"\b(f/h|h/f|f / h|m/f|6 mois|ingenieur)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:n].strip("_")


def clean_desc(j):
    t = html.unescape(j["jobDescription"])
    t = re.sub(r"<(br|/p|/li)[^>]*>", "\n", t)
    t = re.sub("<[^>]+>", "", t)
    t = re.sub(r"[ \t ]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t)


def core(t):
    """The posting body from the first section marker in user/autodoc.json (bulk employers repeat a boilerplate)."""
    for mark in C.get("body_start", []):
        i = t.find(mark)
        if i > 0:
            t = t[i:]
            break
    for rx in C.get("body_cut", []):
        t = re.sub(rx, "", t, flags=re.S)
    return t


def clean_title(t):
    t = re.sub(r"^\s*stage\s*[-–—:]*\s*", "", t, flags=re.I)
    t = re.sub(r"\s*[-–(]*\s*(F\s*/\s*H|H\s*/\s*F|F\s*/\s*M)\s*\)?.*$", "", t, flags=re.I)
    t = re.sub(r"\bde nos\b", "des", t)
    t = re.sub(r"\bnos\b", "les", t)
    t = re.sub(r"\bnotre\b", "la", t)
    t = re.sub(r"\s+[–—]\s+", ", ", t)
    return t.strip(" -–—,")


def is_french(t):
    return len(re.findall(r"\b(vous|les|des|et|pour|une|dans)\b", t.lower())) > len(re.findall(r"\b(you|the|and|for|with|our)\b", t.lower()))


def theme_scores(text):
    t = text.lower()
    return {k: sum(w * min(len(re.findall(rx, t)), 3) for rx, w in th["kw"].items()) for k, th in THEMES.items()}


# ---------------------------------------------------------------- compose
def project(spec):
    mid, idx = (spec if isinstance(spec, list) else [spec, 0])
    m = MOD[mid]
    p = PAR[m["parent"]]
    L = LANGC
    return {"title": f'{m["titles_" + L][idx]} — {p["context_" + L]}', "dates": p.get("dates_" + L) or p.get("dates", ""),
            "text": m["text_" + L], "tech": m["tech_" + L]}


def _experience():
    out = []
    for x in C.get("experience", []):
        ref = next((r for r in _doc("experience", []) if norm(r.get("key", "")) == norm(x["key"])), None)
        if ref:
            out.append({"title": ref["title"], "dates": ref["dates"], "sub": ref.get("sub", ""), "bullets": x["bullets"]})
    return out


def compose(j):
    desc = core(clean_desc(j))
    sc = theme_scores((j["title"] + " ") * 4 + desc)
    theme = j.get("theme") or max(sc, key=sc.get)
    th = THEMES[theme]
    title = clean_title(j["title"])
    site = j["location"].split(",")[0]
    entity = j.get("company") or ""
    asked = []
    for rx, lab in C.get("supported", []):
        if re.search(rx, desc, re.I) and lab not in asked:
            asked.append(lab)
    asked = asked[:5]
    H, LT, SB = C["headings"], C["letter"], C["sidebar"]
    langs = _doc("languages", [])
    contact = docbuild.contact()
    cv = {"photo": user_profile.get("documents.photo", ""), "name": user_profile.get("identity.name", ""),
          "headline": C.get("headline_prefix", "") + th["headline"], "labels": C["labels"], "contact": contact,
          "sidebar": [{"heading": SB[k]["heading"], "bullets": SB[k]["bullets"]} for k in th["sidebar"]]
                     + [{"heading": H["modules"], "bullets": th["modules"]}, {"heading": H.get("languages", "Langues"), "lines": langs}],
          "sections": [{"heading": H["profile"], "text": C["intro"] + " " + th["profile"]},
                       {"heading": H["education"], "entries": [{k: e[k] for k in ("title", "dates", "sub")} for e in _doc("education", [])]},
                       {"heading": H["experience"], "entries": _experience()},
                       {"heading": H["projects"], "entries": [project(p) for p in th["projects"]]}]}
    p1 = LT["p1"].format(title=title, entity=entity, site=site, hook=j.get("hook") or th["hook"])
    body = " ".join(C["evidence"][e] for e in th["evid"][:3])
    if j.get("extra"):
        body += " " + j["extra"]
    if asked:
        lst = ", ".join(asked[:-1]) + (LT["and"] + asked[-1] if len(asked) > 1 else asked[0])
        body += LT["asked"].format(skills=lst)
    else:
        body += LT["not_asked"]
    cl = {"name": cv["name"], "contactLine": " · ".join(x for x in (contact.get("location"), contact.get("phone"), contact.get("email")) if x),
          "date": "", "subject": LT["subject"].format(title=title, entity=entity, site=site, req=j["jobReqId"]),
          "salutation": LT["salutation"], "paragraphs": [p1, body, LT["p3"]], "closing": LT["closing"]}
    return theme, sc, cv, cl


# ---------------------------------------------------------------- verify
def verify(cv, cl, cvpdf, clpdf):
    fails = []
    if docbuild.pages(cvpdf) != 1:
        fails.append("CV not 1 page")
    if docbuild.pages(clpdf) != 1:
        fails.append("letter not 1 page")
    ct, lt = docbuild.text_of(cvpdf), docbuild.text_of(clpdf)
    c = docbuild.contact()
    for s in [x for x in (c.get("email", ""), (c.get("phone", "").split() or [""])[-1]) if x]:
        if s not in ct:
            fails.append(f"CV text layer missing {'email' if '@' in s else 'phone'}")
    last = cv["sections"][-1]["entries"][-1]["tech"].split(",")[-1].strip().split()[0]
    if last not in ct:
        fails.append("CV clipped (last tech term missing)")
    if "(cid:" in ct or "�" in ct:
        fails.append("CV text layer garbage")
    if cl["closing"].rstrip(",") not in lt:
        fails.append("letter clipped (closing missing)")
    for ok, name, det in doc_rules.checks(json.dumps(cv, ensure_ascii=False) + json.dumps(cl, ensure_ascii=False)):
        if not ok:
            fails.append(f"{name}: {det}")
    if any("—" in p or "–" in p for p in cl["paragraphs"]):
        fails.append("dash in letter prose")
    return fails


def build_ext(specf):
    """Generic posting (any company): spec json path or dict {company, title, location, id, url, description, slug?}."""
    if not C:
        _content()
    sp = dict(specf) if isinstance(specf, dict) else json.load(open(specf, encoding="utf-8"))
    # strip campaign prefixes such as "CS27 Bac+5 - Stage" so the subject line reads naturally
    sp["title"] = re.sub(r"^\s*(CS\d+\s*[-–]?\s*)?(BAC\s*\+\s*\d\s*[-–]?\s*)?(Stage\s*[-–:]?\s*)?", "", sp["title"], flags=re.I).strip() or sp["title"]
    sp["title"] = re.sub(r"\s*\(?\b[HF]\s*/\s*[HF]\)?\s*$", "", sp["title"]).strip()
    j = {"title": sp["title"], "location": sp["location"], "jobReqId": sp["id"], "jobDescription": html.escape(sp["description"]),
         "externalUrl": sp["url"], "company": sp["company"], "theme": sp.get("theme"), "hook": sp.get("hook"), "extra": sp.get("extra")}
    theme, sc, cv, cl = compose(j)
    co = slugify(sp["company"], 20)
    base = sp.get("slug") or f"{co}_{slugify(sp['title'], 45)}"
    cvn, cln = f"main_{base}", f"cover_{base}"
    json.dump(cv, open(os.path.join(ROOT, "cv", cvn + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(cl, open(os.path.join(ROOT, "cover_letters", cln + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    cvpdf = build_one("cv", cvn, docbuild.template("cv"))
    clpdf = build_one("cover_letters", cln, docbuild.template("letter"))
    fails = verify(cv, cl, cvpdf, clpdf)
    app = os.path.join(ROOT, "documents", "applications", base)
    os.makedirs(app, exist_ok=True)
    cv_name, letter_name = docbuild.delivery_names(sp["company"], LANGC == "fr")
    for src, dst in ((cvpdf, cv_name + ".pdf"), (cvpdf[:-4] + ".docx", cv_name + ".docx"),
                     (clpdf, letter_name + ".pdf"), (clpdf[:-4] + ".docx", letter_name + ".docx")):
        shutil.copy(src, os.path.join(app, dst))
    open(os.path.join(app, "job_posting.md"), "w", encoding="utf-8").write(
        f"# {sp['title']}\n\n- Company: {sp['company']}\n- Location: {sp['location']}\n- Id: {sp['id']}\n- URL: {sp['url']}\n- Theme: {theme} {sc}\n\n{sp['description']}\n")
    print(json.dumps({"id": sp["id"], "theme": theme, "ok": not fails, "fails": fails, "dir": app, "cv_file": f"cv/{cvn}.json", "cl_file": f"cover_letters/{cln}.json"}, ensure_ascii=False))


def spec_from_db(pid):
    """A jobs.db posting -> build_ext spec (description falls back to the title when none was fetched)."""
    import jobsdb
    r = jobsdb.connect().execute("SELECT * FROM postings WHERE id=?", (int(pid),)).fetchone()
    if not r:
        raise SystemExit(f"no posting {pid} in data/jobs.db")
    return {"company": r["company"] or "", "title": r["title"] or "", "location": r["location"] or "",
            "id": r["portal_id"] or str(r["id"]), "url": r["url"] or "", "description": r["description"] or r["title"] or ""}


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit()
    if a[0] == "build-ext":
        [build_ext(f) for f in a[1:]]
    elif a[0] == "build-db":
        [build_ext(spec_from_db(i)) for i in a[1:]]
    else:
        print(__doc__)
        sys.exit(1)
