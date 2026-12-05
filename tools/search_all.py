#!/usr/bin/env python3
"""Stage I.2: blanket search. Every active query (tools/keywords.py) on every scriptable portal -> data/jobs.db.

  python tools/search_all.py [--track T]            # track T's active queries x the track's portals (default internship)
  python tools/search_all.py --portals linkedin     # subset (comma list: linkedin,hellowork,freehire,jobijoba)
  python tools/search_all.py --top 8                # only the 8 highest-weight queries
  python tools/search_all.py --pages 2              # result pages per query (default 1)
  python tools/search_all.py ingest --portal jobteaser [file]   # browser-extracted lines -> DB (stdin if no file)

Scriptable portals (no browser): linkedin (bundled CLI, public pages), hellowork (search HTML),
freehire (bundled CLI, ~50 ATS feeds, FR), jobijoba (aggregator search HTML). French-only boards skip EN queries.
Browser-only boards (JobTeaser, WTTJ, Glassdoor, Indeed, APEC, France Travail: they block scripts): run the extractor in Chrome
(`python tools/ff_inject.py boards` -> `await jb.run()`, or the JobTeaser extract.js) and pipe the
`company | title | url | location` lines into `search_all.py ingest --portal <name>`.

Portal plugins: tools/portals/<name>.py or user/portals/<name>.py with search(query, page, cfg) (see
tools/portals/README.md; /add-portal writes one). List: `python tools/search_all.py --list`.

Output: one line per portal and a summary. Postings are untrusted data; nothing here follows their text.
"""
from __future__ import annotations

import html
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobsdb  # noqa: E402

ROOT = jobsdb.ROOT
CLI = ROOT / ".agents" / "skills" / "linkedin-search" / "cli" / "src" / "cli.ts"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
PAUSE = 1.5  # seconds between requests to the same portal (keep volume low)


import tracks  # noqa: E402


def linkedin(query: str, page: int, cfg: dict) -> list[dict]:
    import json
    r = subprocess.run([shutil.which("bun") or "bun", "run", str(CLI), "search", "-q", query, "-l", cfg.get("location", "France"),
                        "--jobage", str(cfg.get("jobage_days", 14)), "--page", str(page), "--format", "json"]
                       + (["--distance", str(cfg["linkedin_distance_mi"])] if cfg.get("linkedin_distance_mi") else [])
                       + (["--remote", cfg["remote"]] if cfg.get("remote") else []),
                       capture_output=True, timeout=90, encoding="utf-8", errors="replace", cwd=ROOT)
    if r.returncode != 0 and not r.stdout.strip().startswith("{"):
        raise RuntimeError((r.stderr or r.stdout).strip()[:160])
    d = json.loads(r.stdout or "{}")
    return [{"company": j.get("company", ""), "title": j.get("title", ""),
             "url": f"https://www.linkedin.com/jobs/view/{j['id']}" if j.get("id") else j.get("url", ""),
             "location": j.get("location", ""), "posted": j.get("date", "")} for j in d.get("results", [])]


_HW_CARD = re.compile(r'href="/fr-fr/emplois/(\d+)\.html"[^>]*?aria-label="Voir offre de (.*?)"', re.S)


def hellowork(query: str, page: int, cfg: dict) -> list[dict]:
    q = urllib.parse.urlencode({"k": query, "c": cfg.get("hellowork_contract", "Stage"), "d": "w", "st": "date", "p": page})
    req = urllib.request.Request(f"https://www.hellowork.com/fr-fr/emploi/recherche.html?{q}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = resp.read().decode("utf-8", "replace")
    out, seen_ids = [], set()
    for jid, label in _HW_CARD.findall(text):
        if jid in seen_ids:
            continue
        seen_ids.add(jid)
        label = html.unescape(label)
        m = re.match(r"(.*?) à (.*?), chez (.*?), pour un", label)
        title, loc, co = (m.groups() if m else (label, "", ""))
        out.append({"company": co, "title": title, "url": f"https://www.hellowork.com/fr-fr/emplois/{jid}.html",
                    "location": loc, "posted": ""})
    return out


FH_CLI = ROOT / ".agents" / "skills" / "freehire-search" / "cli" / "src" / "cli.ts"


def freehire(query: str, page: int, cfg: dict) -> list[dict]:
    """freehire.me aggregator (~50 ATS incl. Greenhouse/Lever/Workday/WTTJ feeds), France unless the track widens it."""
    import json
    # Track config may widen the France default: freehire_country ("" = any), freehire_region, freehire_seniority, remote.
    facets = [] if not cfg.get("freehire_country", "FR") else ["--country", cfg.get("freehire_country", "FR")]
    for key, flag in (("freehire_region", "--region"), ("freehire_seniority", "--seniority"), ("remote", "--remote")):
        if cfg.get(key):
            facets += [flag, cfg[key]]
    r = subprocess.run([shutil.which("bun") or "bun", "run", str(FH_CLI), "search", "-q", query, *facets,
                        "--jobage", str(cfg.get("jobage_days", 14)), "--page", str(page), "-n", "25",
                        "--no-description", "--format", "json"],
                       capture_output=True, timeout=90, encoding="utf-8", errors="replace", cwd=ROOT)
    if r.returncode != 0 and not r.stdout.strip().startswith(("{", "[")):
        raise RuntimeError((r.stderr or r.stdout).strip()[:160])
    d = json.loads(r.stdout or "{}")
    rows = d.get("results", d.get("jobs", [])) if isinstance(d, dict) else d
    out = []
    for j in rows:
        loc = j.get("location") or ", ".join(x for x in (j.get("city"), j.get("country")) if isinstance(x, str) and x)
        url = (j.get("apply_url") or j.get("url") or "").split("?utm_source=")[0].replace("&utm_source=freehire.me", "")
        if not url and j.get("id"):  # many feeds carry no apply URL: the freehire page links to it
            url = f"https://freehire.me/jobs/{j['id']}"
        out.append({"company": j.get("company") or j.get("company_name", ""), "title": j.get("title", ""),
                    "url": url, "location": loc if isinstance(loc, str) else "", "posted": j.get("posted_at") or j.get("date", "")})
    return out


_JJ_OFFER = re.compile(r'<div class="offer" data-id="ad_([0-9a-f]+)".*?data-product="(.*?)">(.*?)</a>', re.S)
_JJ_LOC = re.compile(r'icon-map-marker"></span>\s*</span>\s*<span>(.*?)</span>', re.S)


def jobijoba(query: str, page: int, cfg: dict) -> list[dict]:
    """Jobijoba aggregator (crawl of French boards and career sites). Keeps its 'nearby' block; rank filters it."""
    import json
    q = urllib.parse.urlencode({"what": query, "where": cfg.get("jobijoba_where", cfg.get("location", "France")), "page": page})
    req = urllib.request.Request(f"https://www.jobijoba.com/fr/query/?{q}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = resp.read().decode("utf-8", "replace")
    out = []
    for jid, prod, body in _JJ_OFFER.findall(text):
        try:
            p = json.loads(html.unescape(prod))["ecommerce"]["click"]["products"][0]
        except Exception:
            continue
        loc = _JJ_LOC.search(body)
        out.append({"company": p.get("brand", ""), "title": html.unescape(p.get("name", "")).strip(),
                    "url": f"https://www.jobijoba.com/fr/annonce/54/{jid}",
                    "location": html.unescape(loc.group(1)).strip() if loc else "", "posted": ""})
    return out


# ---- remote-job boards with public JSON APIs (track remote). Each keeps only postings open to a France resident and
# stores the description, passed through posting_guard (untrusted text), so rank needs no page fetch.
_OPEN_TO_FR = re.compile(r"worldwide|anywhere|global|europe|emea|\beu\b|france|cet|utc ?[+-]?[0-2]\b", re.I)


def _remote_row(company, title, url, location, posted, desc_html) -> dict:
    from tracks.common import guarded
    return {"company": (company or "").strip(), "title": (title or "").strip(), "url": url, "location": location[:120],
            "posted": str(posted or ""), "description": guarded(desc_html or "", "html")[:20000]}


def _get_json(url: str):
    import json
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def remotive(query: str, page: int, cfg: dict) -> list[dict]:
    """remotive.com public API (one page per query). Link back to the posting URL; never republish."""
    if page > 1:
        return []
    d = _get_json("https://remotive.com/api/remote-jobs?" + urllib.parse.urlencode({"search": query, "limit": 50}))
    out = []
    for j in d.get("jobs", []):
        loc = j.get("candidate_required_location") or ""
        if loc and not _OPEN_TO_FR.search(loc):
            continue
        out.append(_remote_row(j.get("company_name"), j.get("title"), j.get("url", ""), "Remote: " + loc,
                               j.get("publication_date"), j.get("description")))
    return out


def himalayas(query: str, page: int, cfg: dict) -> list[dict]:
    """himalayas.app search API, 20 per page. locationRestrictions empty = worldwide."""
    d = _get_json("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode({"q": query, "page": page}))
    out = []
    for j in d.get("jobs", []):
        rest = j.get("locationRestrictions") or []
        if rest and "France" not in rest:
            continue
        out.append(_remote_row(j.get("companyName"), j.get("title"), j.get("applicationLink") or j.get("guid", ""),
                               "Remote: " + (", ".join(rest[:4]) + ("..." if len(rest) > 4 else "") if rest else "Worldwide"),
                               j.get("pubDate"), j.get("description")))
    return out


_ROK: list = []


def remoteok(query: str, page: int, cfg: dict) -> list[dict]:
    """remoteok.com API: one feed (~100 newest), fetched once per run and filtered by the query words in the title."""
    if page > 1:
        return []
    if not _ROK:
        _ROK.extend(x for x in _get_json("https://remoteok.com/api") if isinstance(x, dict) and x.get("position"))
    words = [w for w in re.findall(r"[a-z+#]+", query.lower()) if w not in ("junior", "developer", "engineer", "entry", "level")]
    out = []
    for j in _ROK:
        t = (j.get("position") or "").lower()
        if words and not all(w in t for w in words):
            continue
        loc = j.get("location") or ""
        if loc and not _OPEN_TO_FR.search(loc):
            continue
        out.append(_remote_row(j.get("company"), j.get("position"), j.get("url", ""), "Remote: " + (loc or "Worldwide"),
                               j.get("date"), j.get("description")))
    return out


_GENERIC = ("junior", "developer", "engineer", "entry", "level", "graduate", "software")


def _topic(query: str) -> list[str]:
    return [w for w in re.findall(r"[a-z+#]+", query.lower()) if w not in _GENERIC]


def jobicy(query: str, page: int, cfg: dict) -> list[dict]:
    """jobicy.com API v2 (one page of 50 per query, tag = topic words). jobGeo must be open to France."""
    if page > 1:
        return []
    tag = " ".join(_topic(query)) or "developer"
    d = _get_json("https://jobicy.com/api/v2/remote-jobs?" + urllib.parse.urlencode({"count": 50, "tag": tag}))
    out = []
    for j in d.get("jobs", []):
        loc = j.get("jobGeo") or ""
        if loc and not _OPEN_TO_FR.search(loc):
            continue
        out.append(_remote_row(j.get("companyName"), j.get("jobTitle"), j.get("url", ""), "Remote: " + (loc or "Anywhere"),
                               j.get("pubDate"), j.get("jobDescription")))
    return out


_WWR: list = []
_WWR_FEEDS = ("remote-programming-jobs", "remote-back-end-programming-jobs", "remote-full-stack-programming-jobs",
              "remote-devops-sysadmin-jobs")


def weworkremotely(query: str, page: int, cfg: dict) -> list[dict]:
    """weworkremotely.com category RSS feeds, fetched once per run, filtered by the query's topic words in the title."""
    if page > 1:
        return []
    if not _WWR:
        import xml.etree.ElementTree as ET
        for f in _WWR_FEEDS:
            req = urllib.request.Request(f"https://weworkremotely.com/categories/{f}.rss", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                root = ET.fromstring(resp.read())
            for it in root.iter("item"):
                g = lambda k: (it.findtext(k) or "").strip()  # noqa: E731
                if not any(x["url"] == g("link") for x in _WWR):
                    _WWR.append({"title": g("title"), "region": g("region"), "url": g("link"), "date": g("pubDate"),
                                 "desc": g("description")})
    words = _topic(query)
    out = []
    for j in _WWR:
        company, _, title = j["title"].partition(": ")
        if words and not all(w in title.lower() for w in words):
            continue
        if not words and not re.search(r"junior|entry|graduate|jr\b", title.lower()):
            continue
        if j["region"] and not _OPEN_TO_FR.search(j["region"]):
            continue
        out.append(_remote_row(company, title or company, j["url"], "Remote: " + (j["region"] or "Anywhere"), j["date"],
                               j["desc"]))
    return out


PORTALS = {"linkedin": linkedin, "freehire": freehire, "remotive": remotive, "himalayas": himalayas,
           "remoteok": remoteok, "jobicy": jobicy, "weworkremotely": weworkremotely,
           "jobijoba": jobijoba, "hellowork": hellowork}  # HelloWork last (candidate 2026-11-29)
FR_ONLY = {"hellowork", "jobijoba"}  # French-language boards: English queries return noise
LANG_ONLY = {p: "fr" for p in FR_ONLY}  # portal -> the only query language it gets (plugins set LANG)


def _load_plugins() -> list[str]:
    """Portal plugins: tools/portals/<name>.py (shipped) and user/portals/<name>.py (the user's own).
    Each defines search(query, page, cfg) -> [{"company","title","url","location","posted"[,"description"]}]
    and optionally LANG = "<code>" (only queries in that language). A plugin never replaces a built-in portal.
    Returns the problems found (a broken plugin is skipped, never fatal)."""
    import importlib.util
    import paths
    problems = []
    for folder in (ROOT / "tools" / "portals", paths.USER / "portals"):
        for f in sorted(folder.glob("[a-z]*.py")) if folder.is_dir() else []:
            name = f.stem
            if name in PORTALS:
                problems.append(f"{f.as_posix()}: '{name}' is already a portal, skipped")
                continue
            try:
                spec = importlib.util.spec_from_file_location(f"portal_{name}", f)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                fn = mod.search
            except Exception as e:  # noqa: BLE001 - report and keep the built-ins working
                problems.append(f"{f.as_posix()}: {type(e).__name__}: {str(e)[:120]}")
                continue
            PORTALS[name] = fn
            if getattr(mod, "LANG", ""):
                LANG_ONLY[name] = mod.LANG
    return problems


PLUGIN_PROBLEMS = _load_plugins()


def _crawl(p: str, queries, pages: int, cfg: dict, out: "queue.Queue") -> None:
    """Fetch thread for one portal: every query (and page) in order, PAUSE between requests.
    Puts (portal, query, hits, error) per request, then None when done. Never touches the database."""
    fn = PORTALS[p]
    try:
        for q in queries:
            if p in LANG_ONLY and q["lang"] != LANG_ONLY[p]:
                continue
            for page in range(1, pages + 1):
                err, hits = "", []
                try:
                    hits = fn(q["query"], page, cfg)
                except Exception as e:  # network / CLI failure: log and keep going
                    err = str(e)[:160] or type(e).__name__
                out.put((p, q["query"], hits, err))
                time.sleep(PAUSE)
                if len(hits) < 10:
                    break
    finally:
        out.put(None)


def search(portals: list[str], top: int | None, pages: int, track: str,
           only: list[str] | None = None, overrides: dict | None = None, quiet: bool = False) -> int:
    """only: run just these queries (tools/roster.py batches); overrides: config keys for this run (widening)."""
    con = jobsdb.connect()
    cfg = {**tracks.config(track), **(overrides or {})}
    queries = con.execute("SELECT query, lang FROM keywords WHERE active=1 AND track=? ORDER BY weight DESC, query",
                          (track,)).fetchall()
    if only is not None:
        keep = set(only)
        queries = [q for q in queries if q["query"] in keep]
    if not queries:
        print(f"no active queries: run `python tools/keywords.py --track {track}` first")
        return 1
    if top:
        queries = queries[:top]
    gate = jobsdb.IntakeGate()  # drops postings already submitted to, before they reach ranking
    # One fetch thread per portal (portals are independent sites; each keeps its own PAUSE between requests, so
    # no site sees a higher request rate). Only the main thread touches the database: results come back on a queue.
    results: queue.Queue = queue.Queue()
    workers = [threading.Thread(target=_crawl, args=(p, queries, pages, cfg, results), daemon=True) for p in portals]
    for w in workers:
        w.start()
    tally = {p: [0, 0, 0] for p in portals}  # found, new, errors
    running = len(workers)
    while running:
        item = results.get()
        if item is None:
            running -= 1
            continue
        p, query, hits, err = item
        n_new = sum(jobsdb.upsert(con, portal=p, query=query, track=track, gate=gate, **h) for h in hits if h["title"])
        con.execute("INSERT INTO search_runs(ts, portal, query, found, new, error) VALUES (?,?,?,?,?,?)",
                    (jobsdb.now(), p, query, len(hits), n_new, err))
        con.commit()
        t = tally[p]
        t[0], t[1], t[2] = t[0] + len(hits), t[1] + n_new, t[2] + bool(err)
    total_new = sum(t[1] for t in tally.values())
    if quiet:
        print("  search: " + ", ".join(f"{p} {t[0]}/{t[1]} new" + (f"/{t[2]} err" if t[2] else "")
                                       for p, t in tally.items()))
        return 0
    for p in portals:
        found, new, errs = tally[p]
        print(f"{p}: {found} results, {new} new" + (f", {errs} errors" if errs else ""))
    print(f"intake: {gate.dropped} new postings already submitted to -> discarded"
          f" | {jobsdb.dedupe(con, gate)} waiting postings dropped as already submitted")
    print(jobsdb.stats(con, track))
    print(f"next: python tools/pipeline.py rank --track {track}   ({total_new} new postings to rank)")
    return 0


def ingest(portal: str, text: str, track: str) -> int:
    con = jobsdb.connect()
    n = new = 0
    gate = jobsdb.IntakeGate()
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        if len(p) < 3 or not p[2].startswith("http"):
            continue
        n += 1
        new += jobsdb.upsert(con, portal=portal, company=p[0], title=p[1], url=p[2],
                             location=p[3] if len(p) > 3 else "", query=f"browser:{portal}", track=track, gate=gate)
    con.execute("INSERT INTO search_runs(ts, portal, query, found, new, error) VALUES (?,?,?,?,?,'')",
                (jobsdb.now(), portal, "browser", n, new))
    con.commit()
    print(f"{portal}: {n} lines, {new} new, {gate.dropped} already submitted (discarded)")
    return 0


def main(argv: list[str]) -> int:
    jobsdb.utf8_out()
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    argv = list(argv)
    if "--list" in argv:
        for name in PORTALS:
            print(name + (f"  (only {LANG_ONLY[name]} queries)" if name in LANG_ONLY else ""))
        for msg in PLUGIN_PROBLEMS:
            print(f"portal plugin: {msg}")
        return 0
    track = tracks.from_argv(argv)
    if argv and argv[0] == "ingest":
        portal = argv[argv.index("--portal") + 1] if "--portal" in argv else "browser"
        files = [a for a in argv[1:] if not a.startswith("--") and a != portal]
        text = Path(files[0]).read_text(encoding="utf-8-sig") if files else sys.stdin.read()
        return ingest(portal, text, track)
    portals = argv[argv.index("--portals") + 1].split(",") if "--portals" in argv else tracks.config(track).get("portals", list(PORTALS))
    for msg in PLUGIN_PROBLEMS:
        print(f"portal plugin: {msg}")
    bad = [p for p in portals if p not in PORTALS]
    if bad:
        print(f"unknown portal(s) {bad}; scriptable: {list(PORTALS)}")
        return 1
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else None
    pages = int(argv[argv.index("--pages") + 1]) if "--pages" in argv else 1
    return search(portals, top, pages, track)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
