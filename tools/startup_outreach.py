"""Find early-stage startups in Paris / Europe and draft cold emails offering
part-time, per-task or commission work at a student rate.

State lives in outreach/startups.db (SQLite). Sending is done by Claude with the
Gmail connector (no SMTP, no passwords here); this script only finds, drafts,
hands out the next batch and records results.

  python tools/startup_outreach.py collect [--source yc|seeds] [--seeds FILE]
      yc: Y Combinator public company list (yc-oss mirror), Active, located in
          Europe, team <= 30. seeds: CSV name,website,location,description
          (outreach/startup_seeds.csv by default) for incubator lists etc.
  python tools/startup_outreach.py crawl [--limit 50] [--workers 8]
      Fetch each site's home/contact/about/careers/legal/impressum pages
      (robots.txt respected) and keep published addresses on the company's
      own domain. Never guesses an address.
  python tools/startup_outreach.py people [--limit 400]
      Founder / CEO name (+ LinkedIn URL) from the company's YC page and the
      French register (recherche-entreprises.api.gouv.fr). Emails then greet
      the CEO by name, and use the CEO's own address when the site published it.
  python tools/startup_outreach.py register [--dept 75] [--since 2021-01-01]
      New source: young small tech companies (NAF codes) from the French
      register with their président. No email there: LinkedIn list only.
  python tools/startup_outreach.py linkedin
      outreach/linkedin_notes.csv: CEO, profile URL, <=300-char connection
      note, priority order. LinkedIn is never scraped; notes are sent by hand.
  python tools/startup_outreach.py draft
      Score (Paris > France > Europe; hardware/embedded > software > other)
      and write one email per company that has an address.
  python tools/startup_outreach.py next [--n 10] [--max-team 10]
      JSON of the next drafts to send, best score first, small teams only.
  python tools/startup_outreach.py mark <id> sent|bounced|skipped [--msg ID] [--note T]
  python tools/startup_outreach.py stats
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import re
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "outreach" / "startups.db"
SEEDS = ROOT / "outreach" / "startup_seeds.csv"
LOG = ROOT / "outreach" / "outreach_log.csv"
EXCLUDED = ROOT / "job_scraper" / "excluded_employers.txt"
sys.path.insert(0, str(ROOT / "tools"))
import docbuild  # noqa: E402
import paths  # noqa: E402
import user_profile  # noqa: E402  (name, phone, LinkedIn and pitch lines: the one profile)

CV = ROOT / "cv" / f"{docbuild.file_stem()}_CV_Startup_Embedded.pdf"
YC_URL = "https://yc-oss.github.io/api/companies/all.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

EUROPE = ["France", "Germany", "Spain", "Netherlands", "United Kingdom", "Ireland", "Italy",
          "Portugal", "Belgium", "Sweden", "Denmark", "Switzerland", "Austria", "Poland",
          "Finland", "Norway", "Estonia", "Luxembourg", "Czech", "Lithuania", "Latvia", "Greece",
          "Romania", "Hungary", "Croatia", "Slovenia", "Bulgaria", "Iceland", "Malta", "Cyprus"]
PATHS = ["", "/contact", "/contact-us", "/contactez-nous", "/about", "/about-us", "/a-propos",
         "/careers", "/jobs", "/join-us", "/recrutement", "/team", "/mentions-legales",
         "/legal", "/legal-notice", "/impressum", "/imprint"]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
BAD_LOCAL = re.compile(r"^(no-?reply|donotreply|privacy|dpo|gdpr|rgpd|legal|abuse|security|"
                       r"support|help|helpdesk|sales|partners?hip|partners?|marketing|billing|invoice|invoices|facturation|accounting|compta|press|presse|media|"
                       r"unsubscribe|postmaster|webmaster|example|test|user|name|email|you|your)", re.I)
PREF = [(re.compile(r"^(careers?|jobs?|hiring|recrutement|recruit|talent|join|work|rh|hr)"), 0),
        (re.compile(r"^(founders?|hello|hi|hey|team|bonjour|salut)"), 1),
        (re.compile(r"^(contact|info|office|general|admin)"), 2)]
DEFENCE = re.compile(r"\b(defen[cs]e|military|weapon|munition|warfare|armed forces|ballistic|"
                     r"missile|nuclear|intelligence agenc|surveillance)\b", re.I)
HARDWARE = re.compile(r"\b(hardware|robot\w*|embedded|firmware|iot|electronic\w*|sensor\w*|"
                      r"automotive|vehicle|mobility|\bev\b|battery|batteries|energy|solar|drone\w*|"
                      r"satellite|spacecraft|aerospace|medical device\w*|medtech|manufactur\w*|industrial|"
                      r"semiconductor|chip\w*|lidar|motor\w*|charging|grid|wearable)\b", re.I)
SOFTWARE = re.compile(r"\b(ai|artificial intelligence|machine learning|llm|agent\w*|developer|"
                      r"devtools|api|data|python|automation|saas|platform|infrastructure|"
                      r"computer vision|analytics|open.source)\b", re.I)


def db() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""create table if not exists co(
        id integer primary key, name text, website text, domain text unique, location text,
        description text, one_liner text, tags text, team_size int, batch text, source text,
        crawled int default 0, email text, email_source text, emails_all text,
        tier text, score real, subject text, body text,
        status text default 'new', msg_id text, note text, updated text)""")
    have = {r[1] for r in con.execute("pragma table_info(co)")}
    for col in ("ceo_name", "ceo_title", "ceo_linkedin", "founders", "siren", "slug", "people_checked",
                "email_generic"):
        if col not in have:
            con.execute(f"alter table co add column {col} text")
    return con


def domain_of(url: str) -> str:
    host = urlsplit(url if "//" in url else "https://" + url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# ---------------- collect ----------------
def collect(args) -> dict:
    con = db()
    rows = []
    if args.source == "yc":
        data = requests.get(YC_URL, timeout=60, headers={"User-Agent": UA}).json()
        for c in data:
            loc = c.get("all_locations") or ""
            if c.get("status") != "Active" or not c.get("website"):
                continue
            if not any(x in loc for x in EUROPE):
                continue
            if (c.get("team_size") or 0) > args.max_team:
                continue
            rows.append(dict(name=c["name"], website=c["website"], location=loc, slug=c.get("slug") or "",
                             description=c.get("long_description") or "", one_liner=c.get("one_liner") or "",
                             tags=",".join(c.get("tags") or []), team_size=c.get("team_size") or 0,
                             batch=c.get("batch") or "", source="yc"))
    else:
        path = Path(args.seeds or SEEDS)
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("website"):
                    rows.append(dict(name=r["name"], website=r["website"], location=r.get("location", ""),
                                     description=r.get("description", ""), one_liner=r.get("description", "")[:120],
                                     tags=r.get("tags", ""), team_size=int(r.get("team_size") or 0),
                                     batch="", source=path.stem, slug=""))
    added = 0
    for r in rows:
        r["domain"] = domain_of(r["website"])
        cur = con.execute("""insert or ignore into co(name,website,domain,location,description,one_liner,
            tags,team_size,batch,source,slug,updated) values(:name,:website,:domain,:location,:description,
            :one_liner,:tags,:team_size,:batch,:source,:slug,'%s')""" % now(), r)
        added += cur.rowcount
        if not cur.rowcount and r["slug"]:
            con.execute("update co set slug=? where domain=? and coalesce(slug,'')=''", (r["slug"], r["domain"]))
    con.commit()
    return {"source": args.source, "matched": len(rows), "new": added}


# ---------------- crawl ----------------
def robots_ok(base: str) -> bool:
    try:
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "robots_check.py"), base + "/"],
                           capture_output=True, text=True, timeout=40)
        return r.returncode == 0 or "UNCONFIRMED" in r.stdout  # unreachable robots = no policy published
    except Exception:
        return False


def pick(emails: dict[str, str], domain: str) -> tuple[str, str] | None:
    root = ".".join(domain.split(".")[-2:])
    best = None
    for e, src in emails.items():
        local, _, host = e.lower().partition("@")
        if not (host == domain or host.endswith("." + root) or host == root):
            continue
        local = re.sub(r"^u003e", "", local)
        if re.fullmatch(r"[0-9a-f]{16,}", local) or BAD_LOCAL.match(local) or re.search(r"\.(png|jpg|jpeg|svg|webp|gif)$", host):
            continue
        rank = next((p for rx, p in PREF if rx.match(local)), 3)
        if best is None or rank < best[0]:
            best = (rank, e.lower(), src)
    return (best[1], best[2]) if best else None


def crawl_one(row) -> dict:
    base = row["website"].rstrip("/")
    if not base.startswith("http"):
        base = "https://" + base
    out = {"id": row["id"], "emails": {}, "err": ""}
    if not robots_ok(base):
        out["err"] = "robots disallow"
        return out
    s = requests.Session()
    s.headers["User-Agent"] = UA
    for p in PATHS:
        url = base + p
        try:
            r = s.get(url, timeout=12, allow_redirects=True)
        except Exception as e:
            if p == "":
                out["err"] = type(e).__name__
                break
            continue
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            continue
        text = html.unescape(r.text)
        found = set(re.findall(r'mailto:([^"\'?>\s]+)', text)) | set(EMAIL_RE.findall(text))
        for e in found:
            e = e.strip().strip(".").lower()
            if EMAIL_RE.fullmatch(e):
                out["emails"].setdefault(e, r.url)
        if pick(out["emails"], row["domain"]) and p in ("/careers", "/jobs", "/join-us", "/recrutement"):
            break
    return out


def crawl(args) -> dict:
    con = db()
    rows = con.execute("select * from co where crawled=0 limit ?", (args.limit,)).fetchall()
    found = 0
    with ThreadPoolExecutor(args.workers) as ex:
        for res in ex.map(crawl_one, rows):
            row = next(r for r in rows if r["id"] == res["id"])
            hit = pick(res["emails"], row["domain"])
            if hit:
                found += 1
            con.execute("update co set crawled=1, email=?, email_source=?, emails_all=?, note=?, updated=?, "
                        "status=case when ? then status else 'no_email' end where id=?",
                        (hit[0] if hit else None, hit[1] if hit else None,
                         json.dumps(sorted(res["emails"])), res["err"], now(), bool(hit), res["id"]))
            con.commit()
    left = con.execute("select count(*) from co where crawled=0").fetchone()[0]
    return {"crawled": len(rows), "with_email": found, "left": left}


# ---------------- people: founder / CEO names ----------------
# Founder names come from public registers only: the company's YC page (founders
# listed by YC, with their LinkedIn URL) and the French company register
# (recherche-entreprises.api.gouv.fr, legal directors). LinkedIn itself is never
# scraped; LinkedIn notes are written for the candidate to send by hand.
REG_API = "https://recherche-entreprises.api.gouv.fr/search"
CEO_TITLE = re.compile(r"ceo|chief executive|pr[eé]sident|directeur g[eé]n[eé]ral|managing director|"
                       r"gesch[aä]ftsf[uü]hrer|g[eé]rant", re.I)
LEGAL = re.compile(r"(?<![a-z])(sas|sasu|sa|sarl|eurl|inc|ltd|gmbh|bv|sl|srl|ab|oy|as|hq|labs?)(?![a-z])")
# NAF prefixes plausible for a tech startup (register matches outside these are rejected).
NAF_OK = ("26", "27", "28", "29", "30", "32", "33", "35", "58", "61", "62", "63", "64", "66", "70",
          "71", "72", "73", "74", "82", "85", "86", "46", "47")
NAF_LABEL = {
    "26.11Z": "electronic components", "26.12Z": "electronic boards", "26.20Z": "computer hardware",
    "26.30Z": "communication equipment", "26.51A": "navigation and measuring instruments",
    "26.51B": "measuring and test instruments", "26.60Z": "electromedical equipment",
    "27.11Z": "electric motors and generators", "27.12Z": "electrical distribution equipment",
    "27.90Z": "electrical equipment", "28.99B": "specialised machinery", "29.31Z": "vehicle electronics",
    "29.32Z": "vehicle equipment", "32.50A": "medical devices", "33.20D": "electronic installation",
    "62.01Z": "software development", "62.02A": "IT consulting", "63.11Z": "data processing and hosting",
    "71.12B": "engineering and technical studies", "72.19Z": "research and development",
    "58.29C": "software publishing",
}
HW_NAF = ("26", "27", "28", "29", "32", "33", "71.12B", "72.19Z")


SUBSIDIARY = re.compile(r"(?<![a-z])(france|europe|groupe|group|holding|international|services)(?![a-z])", re.I)


def norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = LEGAL.sub(" ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def person_name(d: dict) -> str:
    first = (d.get("prenoms") or "").split()[0] if d.get("prenoms") else ""
    last = re.sub(r"\s*\(.*?\)", "", d.get("nom") or "")
    return f"{first} {last}".strip().title()


def reg_get(params: dict) -> dict:
    import time
    for i in range(5):
        try:
            r = requests.get(REG_API, params=params, timeout=30, headers={"User-Agent": "startup-outreach/1.0"})
        except Exception:
            time.sleep(2); continue
        if r.status_code == 429:
            time.sleep(1.5 * (i + 1)); continue
        if r.status_code != 200:
            return {"results": []}
        return r.json()
    return {"results": []}


def yc_people(slug: str) -> list[dict]:
    try:
        r = requests.get(f"https://www.ycombinator.com/companies/{slug}", timeout=20, headers={"User-Agent": UA})
        m = re.search(r'data-page="([^"]+)"', r.text)
        co = json.loads(html.unescape(m.group(1)))["props"]["company"] if m else {}
    except Exception:
        return []
    return [dict(name=f["full_name"].strip(), title=(f.get("title") or "").strip(),
                 linkedin=(f.get("linkedin_url") or "").split("?")[0], src="yc")
            for f in co.get("founders") or [] if f.get("full_name") and f.get("is_active", True)]


def register_people(name: str, location: str) -> tuple[str | None, list[dict]]:
    """Exact (normalised) name match, active, plausible tech NAF, in Ile-de-France
    when the company says Paris. Ambiguous matches are dropped, never guessed."""
    key = norm(name)
    if len(key) < 3:
        return None, []
    hits = []
    for x in reg_get({"q": name, "per_page": 10, "etat_administratif": "A"}).get("results", []):
        names = {norm(x.get("nom_complet") or ""), norm(x.get("nom_raison_sociale") or ""), norm(x.get("sigle") or "")}
        sie = x.get("siege") or {}
        if key not in names or not (x.get("activite_principale") or "").startswith(NAF_OK):
            continue
        if place(location) == 0 and (sie.get("departement") or "") not in ("75", "77", "78", "91", "92", "93", "94", "95"):
            continue
        hits.append(x)
    if len(hits) != 1:
        return None, []
    x = hits[0]
    return x["siren"], [dict(name=person_name(d), title=d.get("qualite") or "", linkedin="", src="register")
                        for d in x.get("dirigeants") or []
                        if d.get("type_dirigeant") == "personne physique" and d.get("nom")]


def choose_ceo(ppl: list[dict]) -> dict | None:
    for rx in (CEO_TITLE, re.compile(r"found|fondat", re.I)):
        for p in ppl:
            if rx.search(p["title"]):
                return p
    return ppl[0] if ppl else None


def people_one(row) -> dict:
    ppl = yc_people(row["slug"]) if row["slug"] else []
    siren = None
    if "France" in (row["location"] or "") and not any(CEO_TITLE.search(p["title"]) for p in ppl):
        siren, reg = register_people(row["name"], row["location"] or "")
        yc_names = {norm(p["name"]) for p in ppl}
        ppl += [p for p in reg if norm(p["name"]) not in yc_names]
    return {"id": row["id"], "ppl": ppl, "siren": siren}


def people(args) -> dict:
    con = db()
    rows = con.execute("select * from co where people_checked is null and status not in ('sent','bounced','skipped') "
                       "and source != 'register' limit ?", (args.limit,)).fetchall()
    named = 0
    with ThreadPoolExecutor(args.workers) as ex:
        for res in ex.map(people_one, rows):
            ceo = choose_ceo(res["ppl"])
            # a YC founder's LinkedIn URL carries over when the register named the same person
            if ceo and not ceo["linkedin"]:
                ceo["linkedin"] = next((p["linkedin"] for p in res["ppl"]
                                        if p["linkedin"] and norm(p["name"]) == norm(ceo["name"])), "")
            named += bool(ceo)
            con.execute("update co set founders=?, ceo_name=?, ceo_title=?, ceo_linkedin=?, siren=coalesce(?,siren), "
                        "people_checked=? where id=?",
                        (json.dumps(res["ppl"], ensure_ascii=False), ceo and ceo["name"], ceo and ceo["title"],
                         ceo and ceo["linkedin"], res["siren"], now(), res["id"]))
            con.commit()
    left = con.execute("select count(*) from co where people_checked is null and source != 'register' "
                       "and status not in ('sent','bounced','skipped')").fetchone()[0]
    return {"checked": len(rows), "ceo_found": named, "left": left}


def register(args) -> dict:
    """New source: young, small, active companies in a tech NAF code, straight from
    the French company register, with their legal director. No website or email
    is published there, so these rows feed the LinkedIn note list only."""
    con = db()
    since = args.since
    added = seen = 0
    for naf in args.naf.split(","):
        for page in range(1, args.pages + 1):
            j = reg_get({"activite_principale": naf, "departement": args.dept, "etat_administratif": "A",
                         "tranche_effectif_salarie": "01,02,03,11,12", "per_page": 25, "page": page})
            res = j.get("results", [])
            for x in res:
                seen += 1
                if (x.get("date_creation") or "") < since or x.get("nature_juridique", "").startswith("1"):
                    continue
                ppl = [dict(name=person_name(d), title=d.get("qualite") or "", linkedin="", src="register")
                       for d in x.get("dirigeants") or [] if d.get("type_dirigeant") == "personne physique" and d.get("nom")]
                ceo = choose_ceo(ppl)
                sie = x.get("siege") or {}
                # head office must be in the asked departement (the filter also matches branch offices),
                # the director must run the company (not a liquidator), and groups' subsidiaries are not startups
                if not ceo or not CEO_TITLE.search(ceo["title"]) or sie.get("departement") != args.dept:
                    continue
                if SUBSIDIARY.search(x.get("nom_complet") or "") or x.get("categorie_entreprise") not in (None, "PME"):
                    continue
                code = x.get("activite_principale") or naf
                tier = "hardware" if code.startswith(HW_NAF) else "software" if code.startswith(("58", "62", "63")) else "general"
                cur = con.execute(
                    """insert or ignore into co(name,website,domain,location,description,one_liner,tags,team_size,
                    batch,source,crawled,tier,status,siren,founders,ceo_name,ceo_title,ceo_linkedin,people_checked,updated)
                    values(?,?,?,?,?,?,?,?,?,?,1,?,'linkedin',?,?,?,?,'',?,?)""",
                    ((x.get("nom_complet") or "").title(), "", "siren:" + x["siren"],
                     f"{(sie.get('libelle_commune') or '').title()}, Île-de-France, France" if args.dept in
                     ("75", "77", "78", "91", "92", "93", "94", "95") else f"{(sie.get('libelle_commune') or '').title()}, France",
                     NAF_LABEL.get(code, ""), NAF_LABEL.get(code, ""), code, 0, x.get("date_creation", "")[:4],
                     "register", tier, x["siren"], json.dumps(ppl, ensure_ascii=False), ceo["name"], ceo["title"],
                     now(), now()))
                added += cur.rowcount
            con.commit()
            if len(res) < 25:
                break
    return {"seen": seen, "new": added, "since": since, "dept": args.dept}


def note_for(r) -> str:
    first = (r["ceo_name"] or "").split()[0]
    what = {"hardware": "firmware, electronics testing or Python tooling",
            "software": "Python scripts, automation, testing or data work",
            "general": "testing, research, data or operations tasks"}[r["tier"] or "general"]
    remote = "" if place(r["location"] or "") == 0 else " Remote is fine."
    note = (f"Hi {first}, I'm {pitch('short')}. I'd like to help "
            f"{r['name']} part-time or per task at a student rate: {what}.{remote} Happy to start with a "
            f"small paid trial. Could I send you my CV? {user_profile.names()[0]}")
    if len(note) > 300:
        note = note.replace(" Happy to start with a small paid trial.", "")
    return note[:300]


def linkedin(args) -> dict:
    con = db()
    rows = con.execute("select * from co where ceo_name is not null and status not in ('bounced','skipped')").fetchall()
    for r in rows:
        if not r["tier"]:
            con.execute("update co set tier=? where id=?", (tier_of(r), r["id"]))
    con.commit()
    rows = con.execute("select * from co where ceo_name is not null and status not in ('bounced','skipped')").fetchall()
    # Emailed or emailable companies are lower priority: LinkedIn is the only channel for the rest.
    order = {"no_email": 0, "linkedin": 1, "new": 2, "drafted": 2, "sent": 3}
    rows = sorted(rows, key=lambda r: (order.get(r["status"], 4), place(r["location"] or ""),
                                       {"hardware": 0, "software": 1}.get(r["tier"], 2), r["name"]))
    out = ROOT / "outreach" / "linkedin_notes.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["priority", "company", "ceo", "title", "linkedin", "location", "website", "emailed", "note"])
        for i, r in enumerate(rows, 1):
            w.writerow([i, r["name"], r["ceo_name"], r["ceo_title"], r["ceo_linkedin"] or "",
                        r["location"], r["website"] or "", "yes" if r["status"] == "sent" else "no", note_for(r)])
    return {"file": str(out.relative_to(ROOT)), "rows": len(rows),
            "with_profile_url": sum(1 for r in rows if r["ceo_linkedin"])}


# ---------------- draft ----------------
def contacted() -> tuple[set[str], set[str]]:
    doms, names = set(), set()
    if LOG.exists():
        with open(LOG, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("to_email") and "@" in r["to_email"]:
                    doms.add(r["to_email"].split("@")[1].lower())
                names.add((r.get("company") or "").lower().strip())
    md = ROOT / "outreach" / "startup_outreach.md"
    if md.exists():
        doms |= {e.split("@")[1].lower() for e in EMAIL_RE.findall(md.read_text(encoding="utf-8"))}
    return doms, names


def excluded() -> list[str]:
    if not EXCLUDED.exists():
        return []
    return [l.strip().lower() for l in EXCLUDED.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]


def place(loc: str) -> int:
    if re.search(r"Paris|Île-de-France|Ile-de-France", loc, re.I):
        return 0
    if "France" in loc:
        return 1
    return 2


def first_sentence(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    m = re.match(r"(.{8,220}?[.!?])(\s|$)", text)
    return (m.group(1) if m else text[:200]).rstrip(".!?")


# The skills paragraph is the user's own (profile pitch.en.skills.<tier>: their facts, their words). These defaults
# only say what help is offered, so an unfilled profile never sends someone else's experience.
SKILLS_DEFAULT = {
    "hardware": "I could help with firmware, test benches, instrument scripting, data logging or electronics bring-up.",
    "software": ("I could help with scripts and internal tools, test automation, data cleaning, prototypes or QA on "
                 "your product."),
    "general": ("I am happy to take on whatever a small team needs done: product testing and bug reports, research, "
                "data entry and cleanup, documentation, scripting small automations, or operations tasks."),
}


def skills(tier: str) -> str:
    """The email's skills paragraph: the profile's pitch.en.skills.<tier>, else the neutral default."""
    return user_profile.get(f"pitch.en.skills.{tier}", "") or SKILLS_DEFAULT[tier]


def offer() -> dict:
    """What the email may propose: the "offer" block of user/tracks/startups.json (permit gate). Invoicing
    (per task) and commission stay off until the candidate confirms their permit allows self-employment."""
    try:
        return json.loads(paths.track_file("startups").read_text(encoding="utf-8")).get("offer", {})
    except (OSError, ValueError):
        return {}


def max_hours() -> int:
    """Weekly hours the email offers: limits.max_hours of user/tracks/startups.json (default 30)."""
    try:
        cfg = json.loads(paths.track_file("startups").read_text(encoding="utf-8"))
        return int((cfg.get("limits") or {}).get("max_hours", 30))
    except (OSError, ValueError, TypeError):
        return 30


def offer_line() -> str:
    o = offer()
    if o.get("freelance_invoicing"):
        pay = "paid by the hour, per task" + (", or on commission" if o.get("commission") else "")
        return f"part-time or project-based work at a student rate: {pay}, whichever suits you."
    forms = [x for x, k in (("a part-time student job", "part_time"), ("a short fixed-term contract", "short_contract"),
                            ("an internship agreement", "internship")) if o.get(k, True)]
    joined = ", ".join(forms[:-1]) + " or " + forms[-1] if len(forms) > 1 else forms[0]
    return f"paid work at a student rate, as {joined}, whichever is easiest for you."


def trial_line() -> str:
    if offer().get("freelance_invoicing"):
        return "I am happy to begin with a short paid trial task so you can judge the work first."
    return "I am happy to start with a short first assignment so you can judge the work first."


def make_email(r) -> tuple[str, str]:
    name = r["name"]
    tier = r["tier"]
    where = place(r["location"] or "")
    what = first_sentence(r["one_liner"] or r["description"] or "")
    what = re.sub(r"[^\w\s.,:;&'()/%+\-À-ſ]", "", what).strip()  # emoji and odd symbols
    first_word = what.split()[0] if what else ""
    if re.match(r"(we|our|i|you)(?![a-z])", what, re.I) or (first_word and norm(first_word) == norm(name.split()[0])):
        what = ""  # "We help ...", "Lunavo is ..." read badly inside brackets
    elif first_word[1:].isalpha() and first_word[1:].islower():
        what = what[0].lower() + what[1:]
    hook = (f"I came across {name} ({what}) and I would like to offer my help."
            if what else f"I came across {name} and I would like to offer my help.")
    mode = ("on site in Paris or remotely" if where == 0 else
            "remotely, or on site if that is easier" if where == 1 else "remotely")
    me = user_profile.get("identity.name", "")
    linkedin = re.sub(r"^https?://(www\.)?", "", user_profile.contact("linkedin")).rstrip("/")
    subj = {"hardware": f"Part-time firmware / electronics help for {name} - {me}",
            "software": f"Part-time Python / automation help for {name} - {me}",
            "general": f"Part-time or per-task help for {name} - {me}"}[tier]
    # Greet whoever the address belongs to: a named founder, else the CEO on a shared
    # inbox, else the team (a personal address of someone who is not a listed founder).
    local = (r["email"] or "").split("@")[0].lower()
    founders = json.loads(r["founders"] or "[]")
    owner = next((f for f in founders if f["name"].split() and len(norm(f["name"].split()[0])) > 1
                  and local.startswith(norm(f["name"].split()[0]))), None)
    if owner:
        hello = f"Hello {owner['name'].split()[0]},"
    elif r["ceo_name"] and GENERIC.match(local):
        hello = f"Hello {r['ceo_name'].split()[0]},"
    else:
        hello = f"Hello {name} team,"
    body = (f"{hello}\n\n"
            f"I am {pitch('intro')}. {hook} "
            f"I know early-stage teams often have more work than budget, so I am offering {offer_line()}\n\n"
            f"{skills(tier)}\n\n"
            f"I can work up to {max_hours()} hours a week, {mode}, starting immediately. {trial_line()}\n\n"
            f"My CV is attached. If this is not useful right now, a one-line reply is enough and "
            f"I will not write again.\n\n"
            f"Sincerely,\n{me}\n{PHONE}\n{linkedin}")
    return subj, body


PHONE = ""


def pitch(key: str) -> str:
    """One line about the candidate from the profile (pitch.en.intro / pitch.en.short)."""
    return user_profile.get(f"pitch.en.{key}", "") or user_profile.get("pitch.en.intro", "")


HW_TAGS = re.compile(r"Hardware|Robotics|Hard Tech|(?<![A-Za-z])IoT(?![A-Za-z])|Electronics|Aerospace|Batter|Drone|"
                     r"Energy Storage|Semiconductor|Embedded|(?<![A-Za-z])Space(?![A-Za-z])|Medical Devices|(?<![A-Za-z])EV(?![A-Za-z])", re.I)
SOFT_WORDS = re.compile(r"(?<![A-Za-z])(software|platform|SaaS|app|AI[- ]native|AI employees?|agents?|copilot|"
                        r"marketplace|OS)(?![A-Za-z])", re.I)


BIO = re.compile(r"biotech|therapeut|drug|diagnostic|genom|(?<![a-z])genes?(?![a-z])|protein|blood|cancer|"
                 r"nanomedicine|pharma|anti-aging", re.I)
CORE_HW = re.compile(r"Hardware|Robotics|(?<![A-Za-z])IoT(?![A-Za-z])|Hard Tech|Electronics|Semiconductor|Embedded", re.I)
GENERIC = re.compile(r"^(hello|hi|hey|contact|info|team|founders?|careers?|jobs?|office|admin|hiring|"
                     r"general|mail|enquir\w*|inquir\w*|bonjour|join|work|talent|recrutement|rh|hr)$")
HR_ONLY = re.compile(r"^(careers?|jobs?|hiring|talent|recrutement|rh|hr|join|work|recruit\w*)$")


def tier_of(r) -> str:
    one = r["one_liner"] or ""
    tags = r["tags"] or ""
    if BIO.search(f"{tags} {one}") and not CORE_HW.search(tags):
        return "general"
    if HW_TAGS.search(tags) or (tags and HARDWARE.search(one) and not SOFT_WORDS.search(one)):
        return "hardware"
    blob = f"{one} {r['description']} {r['tags']}"
    return "software" if SOFTWARE.search(blob) else "general"


def founder_email(r) -> str | None:
    """The CEO's own address, only if the company's site published it."""
    if not r["ceo_name"]:
        return None
    parts = [norm(p) for p in r["ceo_name"].split()]
    if len(parts) < 2 or not parts[0]:
        return None
    first, last = parts[0], parts[-1]
    wanted = {first, f"{first}.{last}", f"{first}{last}", f"{first[0]}{last}", f"{first[0]}.{last}"}
    root = ".".join(r["domain"].split(".")[-2:])
    for e in json.loads(r["emails_all"] or "[]"):
        local, _, host = e.lower().partition("@")
        if (host == r["domain"] or host.endswith("." + root) or host == root) and local in wanted:
            return e.lower()
    return None


def draft(args) -> dict:
    global PHONE
    PHONE = user_profile.contact("phone")
    con = db()
    doms, names = contacted()
    excl = excluded()
    n = skipped = 0
    for r in con.execute("select * from co where status in ('new','drafted') and email is not null").fetchall():
        founder = founder_email(r)
        if founder and founder != r["email"]:
            con.execute("update co set email=?, email_source=coalesce(email_source,'') || ' (founder address)' "
                        "where id=?", (founder, r["id"]))
        # Never invent an address (candidate 2026-11-26: guessed first@domain addresses
        # bounced). Only addresses published on the company's own pages are used.
        if HR_ONLY.match((r["email"] or "").split("@")[0].lower()):
            con.execute("update co set status='skipped', note='only an HR/careers inbox published' where id=?",
                        (r["id"],))
            skipped += 1
            continue
        blob = f"{r['name']} {r['one_liner']} {r['description']} {r['tags']}"
        reason = ""
        if DEFENCE.search(blob):
            reason = "defence/surveillance"
        elif any(x and (x in r["name"].lower() or x in r["domain"]) for x in excl):
            reason = "excluded employer"
        elif r["domain"] in doms or r["email"].split("@")[1] in doms or r["name"].lower() in names:
            reason = "already contacted"
        if reason:
            con.execute("update co set status='skipped', note=? where id=?", (reason, r["id"]))
            skipped += 1
            continue
        tier = tier_of(r)
        score = (3 - place(r["location"] or "")) * 10 + {"hardware": 6, "software": 3, "general": 0}[tier]
        score += max(0, 5 - (r["team_size"] or 10) / 6)  # smaller team ranks higher
        con.execute("update co set tier=?, score=? where id=?", (tier, score, r["id"]))
        r = con.execute("select * from co where id=?", (r["id"],)).fetchone()
        subj, body = make_email(r)
        con.execute("update co set subject=?, body=?, status='drafted', updated=? where id=?",
                    (subj, body, now(), r["id"]))
        n += 1
    con.commit()
    return {"drafted": n, "skipped": skipped}


# ---------------- send hand-out / record ----------------
def sent_today() -> int:
    today = dt.date.today().isoformat()
    if not LOG.exists():
        return 0
    with open(LOG, encoding="utf-8") as f:
        return sum(1 for r in csv.DictReader(f) if r["date"] == today and r["status"] == "sent")


def nxt(args) -> dict:
    con = db()
    rows = con.execute("select * from co where status='drafted' and coalesce(team_size,0) <= ? "
                       "order by score desc limit ?", (args.max_team, args.n)).fetchall()
    sha = hashlib.sha256(CV.read_bytes()).hexdigest()
    att = f"sha256:{sha}:{CV.as_posix()}"
    return {"sent_today": sent_today(), "attachment": att, "filename": f"{docbuild.file_stem()}_CV.pdf",
            "emails": [dict(id=r["id"], company=r["name"], ceo=r["ceo_name"], to=r["email"], source=r["email_source"],
                            location=r["location"], tier=r["tier"], subject=r["subject"], body=r["body"])
                       for r in rows]}


def mark(args) -> dict:
    con = db()
    r = con.execute("select * from co where id=?", (args.id,)).fetchone()
    if args.status == "bounced" and r["email_generic"] and r["email"] != r["email_generic"]:
        # the founder guess bounced: requeue to the company's published address
        con.execute("update co set email=email_generic, status='drafted', note='founder guess bounced', "
                    "updated=? where id=?", (now(), args.id))
        con.commit()
        return {"id": args.id, "company": r["name"], "status": "requeued", "to": r["email_generic"]}
    con.execute("update co set status=?, msg_id=coalesce(?,msg_id), note=coalesce(?,note), updated=? where id=?",
                (args.status, args.msg, args.note, now(), args.id))
    con.commit()
    today = dt.date.today().isoformat()
    subprocess.run([sys.executable, str(ROOT / "tools" / "outreach.py"), "log", "--company", r["name"],
                    "--role", "Part-time / per-task work (startup cold outreach)", "--date", today,
                    "--status", args.status, "--to", r["email"] or "", "--source", r["email_source"] or "",
                    "--lang", "en", "--notes", args.note or f"startup_outreach.py {r['tier']} {r['location']}"],
                   check=False, capture_output=True)
    return {"id": args.id, "company": r["name"], "status": args.status}


def stats(_args) -> dict:
    con = db()
    by = dict(con.execute("select status, count(*) from co group by status").fetchall())
    return {"companies": sum(by.values()), "by_status": by, "sent_today_all_outreach": sent_today()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect"); c.add_argument("--source", default="yc", choices=["yc", "seeds"])
    c.add_argument("--seeds"); c.add_argument("--max-team", type=int, default=30)
    c.set_defaults(fn=collect)
    k = sub.add_parser("crawl"); k.add_argument("--limit", type=int, default=50)
    k.add_argument("--workers", type=int, default=8); k.set_defaults(fn=crawl)
    p = sub.add_parser("people"); p.add_argument("--limit", type=int, default=400)
    p.add_argument("--workers", type=int, default=4); p.set_defaults(fn=people)
    g = sub.add_parser("register"); g.add_argument("--dept", default="75")
    g.add_argument("--naf", default="26.11Z,26.12Z,26.20Z,26.30Z,26.51A,26.51B,26.60Z,27.11Z,27.90Z,29.31Z,"
                                    "71.12B,72.19Z,62.01Z,58.29C")
    g.add_argument("--since", default="2021-01-01"); g.add_argument("--pages", type=int, default=8)
    g.set_defaults(fn=register)
    sub.add_parser("linkedin").set_defaults(fn=linkedin)
    sub.add_parser("draft").set_defaults(fn=draft)
    n = sub.add_parser("next"); n.add_argument("--n", type=int, default=10)
    n.add_argument("--max-team", type=int, default=10); n.set_defaults(fn=nxt)
    m = sub.add_parser("mark"); m.add_argument("id", type=int)
    m.add_argument("status", choices=["sent", "bounced", "skipped"])
    m.add_argument("--msg"); m.add_argument("--note"); m.set_defaults(fn=mark)
    sub.add_parser("stats").set_defaults(fn=stats)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(a.fn(a), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
