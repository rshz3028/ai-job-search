#!/usr/bin/env python3
"""Company roster: companies from public lists (trade-show exhibitors, Formula Student partners, clusters)
-> their careers page and ATS -> their internship postings into data/jobs.db.

  python tools/companies.py collect <source|all> [--dry-run]   list pages -> companies (name, domain, source)
  python tools/companies.py resolve [--limit N] [--retry]      homepage -> careers URL + ATS + board slug
  python tools/companies.py pull [--track T] [--dry-run]       ATS public APIs -> internship postings (found)
  python tools/companies.py show [--unresolved] [--top N]      counts; --unresolved lists custom career sites
  python tools/companies.py export [--out FILE]                data/companies.csv (company, careers URL, ATS)

Sources: user/company_sources.json (example in user.example/). Each source has a `kind`:
  detail  list page(s) ("{n}" + "pages": [first, last] for paginated lists) -> links whose path matches
          `detail` (regex) -> each detail page: name (h1) + company website
          (the outbound link that is not site-wide, preferring a domain that matches the name)
  links   list page -> outbound links are the companies (optional `start` / `end` text to cut the page)
  json    endpoint -> `items` (dotted path) -> `name` / `website` keys

Every fetch honours robots.txt (tools/robots_check.py rules; a Disallow for Claude-User or * skips the URL).
Excluded employers (job_scraper/excluded_employers.txt) are marked and never resolved or pulled.
Pulled postings go through the same intake gate as `pipeline.py bulk` and are then ranked by
`pipeline.py rank` like any other posting. Page and posting text is untrusted data: parsed, never followed.
Output is counts only, so a run costs a few lines of context.
"""
from __future__ import annotations

import concurrent.futures as cf
import csv
import json
import re
import sys
import threading
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobsdb  # noqa: E402
import paths  # noqa: E402
import robots_check  # noqa: E402

ROOT = jobsdb.ROOT
OUT_CSV = ROOT / "data" / "companies.csv"
# an honest client name (no browser disguise); robots.txt is checked for Claude-User and *
UA = {"User-Agent": "Mozilla/5.0 (compatible; ai-job-search company-roster)", "Accept-Language": "en,fr;q=0.8"}
SCHEMA = """CREATE TABLE IF NOT EXISTS companies(
  domain TEXT PRIMARY KEY, name TEXT, country TEXT, sources TEXT, categories TEXT,
  careers_url TEXT, ats TEXT, ats_slug TEXT, ats_url TEXT, status TEXT DEFAULT 'new', note TEXT,
  checked TEXT, pulled TEXT, found INTEGER DEFAULT 0, added TEXT)"""

# hosts that are never a company's own site
NOT_COMPANY = re.compile(
    r"(?:^|\.)(facebook|twitter|x|linkedin|instagram|youtube|youtu|google|goo|tiktok|apple|cookiebot|w3|schema|gstatic|"
    r"cloudflare|jsdelivr|wordpress|wp|vimeo|flickr|pinterest|xing|gmpg|addtoany|bit|t|wa|whatsapp|maps|"
    r"typekit|fonts|cdn|doubleclick|hubspot|mailchimp|mjt|eventbrite|issuu|calameo|spotify|apple|play|"
    r"microsoft|office|teams|zoom|github|medium|wikipedia|creativecommons|gravatar|vk|telegram|threads|bsky|"
    r"mastodon|tripadvisor|booking|ticketmaster|weezevent|fnac)\.[a-z.]+$", re.I)
CAREER_HINT = re.compile(r"career|carri[eè]re|karriere|\bjobs?\b|\bemplois?\b|recrut|join[- _]?us|rejoign|stellen|"
                         r"work[- _]with[- _]us|talent|vacanc|opportunit", re.I)
CAREER_PATHS = ("/careers", "/carrieres", "/en/careers", "/fr/carrieres", "/jobs", "/karriere", "/recrutement")
INTERN = re.compile(r"\b(intern|internship|interns|stage|stages|stagiaire|praktikum|praktikant\w*|trainee|"
                    r"pfe|end[- ]of[- ]studies|fin d'[ée]tudes|thesis|master'?s? thesis|werkstudent)\b", re.I)
FRANCE = re.compile(r"\bfrance\b|\bfr\b|[iî]le[- ]de[- ]france|paris|lyon|toulouse|grenoble|nantes|bordeaux|"
                    r"lille|rennes|rouen|marseille|sophia|antipolis|strasbourg|montpellier|guyancourt|"
                    r"versailles|saclay|massy|v[ée]lizy|boulogne|nanterre|courbevoie|issy|rueil|clermont|"
                    r"sochaux|le mans|caen|brest|toulon|aix-en|valence|mulhouse|metz|nancy|tours|orl[ée]ans|"
                    r"dijon|angers|poitiers|limoges|annecy|chamb[ée]ry|magny|cergy|evry|[ée]vry|saint-quentin|"
                    r"blagnac|colomiers|vernon|le havre|belfort|montbéliard|montbeliard|la d[ée]fense", re.I)
# ATS whose public API has a bulk adapter: (name, regex). Groups give the board id.
ATS_API = [
    ("greenhouse", r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([A-Za-z0-9_-]+)"),
    ("lever", r"jobs\.(eu\.)?lever\.co/([A-Za-z0-9_.-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)"),
    ("recruitee", r"//([a-z0-9-]+)\.recruitee\.com"),
    ("personio", r"//([a-z0-9-]+)\.jobs\.personio\.(de|com)"),
    ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/([A-Za-z0-9_-]+)"),
    ("workday", r"//([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_-]+)"),
]
# label-only ATS (no adapter): tools/ats folders plus a few that have none yet; job boards are not an ATS
ATS_EXTRA = {"lever": r"lever\.co", "workable": r"apply\.workable\.com", "taleo": r"taleo\.net", "welcomekit": r"welcomekit\.co", "jobvite": r"jobvite\.com",
             "breezy": r"breezy\.hr", "cornerstone": r"csod\.com", "teamtailor": r"teamtailor\.com",
             "talentlink": r"talentlink\.com", "kenjo": r"kenjo\.io", "join": r"join\.com/companies"}
NOT_ATS = {"apec", "francetravail", "hellowork", "indeed", "jobteaser", "leboncoin", "linkedin"}
_lock = threading.Lock()


# ---------- fetching (robots-aware) ----------
_robots: dict[str, str | None] = {}


def _get(url: str, timeout: float = 15):
    import requests
    r = requests.get(url, headers=UA, timeout=(8, timeout), allow_redirects=True, stream=True)
    body = r.raw.read(3_000_000, decode_content=True)
    r._content = body
    return r


def robots_ok(url: str, get=None) -> bool:
    """False only when the site's robots.txt disallows the path for Claude-User or *."""
    u = urllib.parse.urlsplit(url)
    host = f"{u.scheme}://{u.netloc}"
    if host not in _robots:
        body = None
        try:
            r = (get or _get)(host + "/robots.txt", 10)
            text = r.text if r.status_code == 200 else ""
            body = text if text and robots_check.is_robots_body(text) else None
        except Exception:
            body = None
        with _lock:
            _robots[host] = body
    body = _robots[host]
    if body is None:
        return True
    path = urllib.parse.unquote(u.path) or "/"
    if u.query:
        path += "?" + urllib.parse.unquote(u.query)
    return all(robots_check.allowed(body, a, path) for a in ("Claude-User", "*"))


def fetch(url: str, get=None) -> tuple[str, str] | None:
    """(final url, html) or None (blocked by robots, error, non-200)."""
    if not robots_ok(url, get):
        return None
    try:
        r = (get or _get)(url)
    except Exception:
        return None
    if r.status_code != 200 or "html" not in r.headers.get("Content-Type", "html"):
        return None
    return r.url, r.text


# ---------- parsing ----------
def domain(url: str) -> str:
    try:
        n = urllib.parse.urlsplit(url if "//" in url else "https://" + url).netloc.lower().split(":")[0]
    except ValueError:
        return ""
    return n[4:] if n.startswith("www.") else n


def is_company_host(d: str) -> bool:
    return bool(d) and "." in d and not NOT_COMPANY.search(d) and not re.search(r"\.(gouv|gov)\.", d)


def anchors(html: str, base: str) -> list[tuple[str, str]]:
    """(absolute href, visible text or img alt/title) for every <a href>."""
    out = []
    for m in re.finditer(r"<a\s[^>]*?href\s*=\s*[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", html, re.S | re.I):
        try:
            href = urllib.parse.urljoin(base, m.group(1).strip())
            urllib.parse.urlsplit(href).netloc  # malformed hosts ("[..." / bad IPv6) raise here
        except ValueError:
            continue
        inner = m.group(2)
        text = re.sub(r"<[^>]+>|\s+", " ", inner).strip()
        if not text:
            alt = re.search(r"(?:alt|title|aria-label)\s*=\s*[\"']([^\"']+)", m.group(0) + inner, re.I)
            text = alt.group(1).strip() if alt else ""
        out.append((href, text))
    return out


def clean_name(s: str) -> str:
    import html as H
    t = re.sub("[\u200b-\u200f\ufeff]", "", H.unescape(s or ""))
    return re.sub(r"\s+", " ", t).strip(" -|·:")[:120]


def name_tokens(name: str) -> set[str]:
    stop = {"gmbh", "sas", "sasu", "ltd", "inc", "group", "groupe", "the", "and", "les", "des", "company", "ag",
            "co", "kg", "srl", "spa", "llc", "limited", "france", "deutschland", "international", "engineering"}
    return {t for t in re.findall(r"[a-z0-9]{3,}", jobsdb.fold(name)) if t not in stop}


def pick_site(name: str, links: list[str], sitewide: set[str]) -> str:
    """The outbound link most likely to be the company's own site."""
    toks = name_tokens(name)
    best, score = "", -1
    for h in links:
        d = domain(h)
        if not is_company_host(d) or d in sitewide:
            continue
        label = d.rsplit(".", 2)[-2] if d.count(".") >= 1 else d
        s = 2 if any(t in d for t in toks) else (1 if any(label in t or t in label for t in toks) else 0)
        if s > score:
            best, score = h, s
    return best


def detect_ats(html: str) -> tuple[str, str, str]:
    """(ats, board slug, url) from the page HTML; slug only for ATS with an adapter."""
    for name, rx in ATS_API:
        m = re.search(rx, html)
        if not m:
            continue
        g = m.groups()
        if name == "lever":
            slug = f"{g[1]}|eu" if g[0] else g[1]
        elif name == "personio":
            slug = f"{g[0]}|{g[1]}"
        elif name == "workday":
            slug = f"{g[0]}|{g[1]}|{g[2]}"
        else:
            slug = g[0]
        if slug.lower() in {"embed", "js", "v1", "api", "jobs", "job_board"}:
            continue
        start = html.rfind("http", 0, m.start() + 3)
        url = re.match(r"https?://[^\"'\s<>)]+", html[start:]) if start >= 0 else None
        return name, slug, url.group(0) if url else ""
    try:
        import ats as A
        labels = {n: A.info(n).get("match") for n in A.names() if n not in NOT_ATS}
    except Exception:
        labels = {}
    for n, rx in {**labels, **ATS_EXTRA}.items():
        if not rx:
            continue
        m = re.search(r"https?://[^\"'\s<>]*(?:" + rx + r")[^\"'\s<>]*", html, re.I)
        if m:
            return n, "", m.group(0)
    return "", "", ""


# ---------- sources ----------
def sources() -> dict:
    f = paths.user_file("company_sources.json")
    return json.loads(f.read_text(encoding="utf-8")).get("sources", {}) if f.exists() else {}


def _cut(html: str, src: dict) -> str:
    if src.get("start") and src["start"] in html:
        html = html[html.index(src["start"]):]
    if src.get("end") and src["end"] in html:
        html = html[:html.index(src["end"])]
    return html


def collect_detail(src: dict, get=None) -> list[dict]:
    rx = re.compile(src["detail"])
    urls: list[str] = []
    lists = src["list"] if isinstance(src["list"], list) else [src["list"]]
    if src.get("pages"):  # "list": "...?page={n}", "pages": [first, last]
        a, b = src["pages"]
        lists = [u.format(n=n) for u in lists for n in range(a, b + 1)]
    for lst in lists:
        page = fetch(lst, get)
        if not page:
            continue
        for h, _ in anchors(_cut(page[1], src), page[0]):
            if rx.search(urllib.parse.urlsplit(h).path) and h not in urls:
                urls.append(h)
    urls = urls[: int(src.get("max", 2000))]

    def one(u):
        p = fetch(u, get)
        if not p:
            return None
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", p[1], re.S | re.I)
        title = re.search(r"<title[^>]*>(.*?)</title>", p[1], re.S | re.I)
        name = clean_name(re.sub(r"<[^>]+>", " ", h1.group(1)) if h1 else (title.group(1).split("|")[0] if title else ""))
        ext = [h for h, _ in anchors(p[1], p[0]) if domain(h) != domain(p[0])]
        return name, ext

    with cf.ThreadPoolExecutor(int(src.get("workers", 6))) as ex:
        pages = [p for p in ex.map(one, urls) if p and p[0]]
    # a domain linked from many detail pages is the site's own footer / sponsor strip, not the company
    seen: dict[str, int] = {}
    for _, ext in pages:
        for d in {domain(h) for h in ext}:
            seen[d] = seen.get(d, 0) + 1
    sitewide = {d for d, n in seen.items() if n >= max(3, len(pages) // 5)} if len(pages) >= 4 else set()
    return [{"name": n, "website": pick_site(n, ext, sitewide)} for n, ext in pages]


def collect_links(src: dict, get=None) -> list[dict]:
    page = fetch(src["list"], get)
    if not page:
        return []
    own = domain(page[0])
    out, seen = [], set()
    for h, text in anchors(_cut(page[1], src), page[0]):
        d = domain(h)
        if d == own or d in seen or not is_company_host(d):
            continue
        seen.add(d)
        out.append({"name": clean_name(text) or d.split(".")[0].title(), "website": h})
    return out


def collect_json(src: dict, get=None) -> list[dict]:
    if not robots_ok(src["url"], get):
        return []
    try:
        data = (get or _get)(src["url"]).json()
    except Exception:
        return []
    for k in (src.get("items") or "").split("."):
        if k:
            data = data.get(k, []) if isinstance(data, dict) else []
    return [{"name": clean_name(str(i.get(src["name"], ""))), "website": str(i.get(src.get("website", ""), "") or "")}
            for i in data if isinstance(i, dict)]


KINDS = {"detail": collect_detail, "links": collect_links, "json": collect_json}


# ---------- db ----------
def connect(path: Path = jobsdb.DB_PATH):
    con = jobsdb.connect(path)
    con.execute(SCHEMA)
    return con


def _excluded(lk, name: str, d: str) -> str:
    for n in (name, d.split(".")[0]):
        hit = lk.find(n, "", "")
        if hit and hit[0] == "excluded":
            return hit[1]["why"]
    return ""


def store(con, rows: list[dict], key: str, src: dict, lookup=None) -> tuple[int, int, int]:
    """Upsert companies; returns (with website, new, excluded)."""
    if lookup is None:
        import seen
        lookup = seen.Lookup()
    found = new = excl = 0
    for r in rows:
        d = domain(r.get("website", ""))
        if not is_company_host(d):
            continue
        found += 1
        cat = src.get("category", "")
        old = con.execute("SELECT sources, categories FROM companies WHERE domain=?", (d,)).fetchone()
        if old:
            s = ",".join(sorted(set(filter(None, (old["sources"] or "").split(","))) | {key}))
            c = ",".join(sorted(set(filter(None, (old["categories"] or "").split(","))) | ({cat} if cat else set())))
            con.execute("UPDATE companies SET sources=?, categories=? WHERE domain=?", (s, c, d))
            continue
        why = _excluded(lookup, r["name"], d)
        excl += bool(why)
        new += 1
        con.execute("INSERT INTO companies(domain, name, country, sources, categories, status, note, added) "
                    "VALUES (?,?,?,?,?,?,?,?)", (d, r["name"] or d, src.get("country", ""), key, cat,
                                                 "excluded" if why else "new", why or None, jobsdb.today()))
    con.commit()
    return found, new, excl


# ---------- resolve ----------
def resolve_one(d: str, get=None) -> dict:
    home = fetch(f"https://{d}/", get) or fetch(f"https://www.{d}/", get)
    if not home:
        return {"status": "unreachable"}
    ats, slug, ats_url = detect_ats(home[1])
    cands = [h for h, t in anchors(home[1], home[0])
             if CAREER_HINT.search(urllib.parse.urlsplit(h).path + " " + t) and not NOT_COMPANY.search(domain(h))]
    careers = cands[0] if cands else ""
    if not ats:
        tries = cands[:2] or [f"https://{domain(home[0])}{p}" for p in CAREER_PATHS[:4]]
        for u in tries:
            p = fetch(u, get)
            if not p:
                continue
            careers = careers or p[0]
            ats, slug, ats_url = detect_ats(p[1])
            if ats:
                break
            sub = [h for h, t in anchors(p[1], p[0]) if CAREER_HINT.search(h + " " + t)
                   and domain(h) != domain(p[0]) and is_company_host(domain(h))]
            q = fetch(sub[0], get) if sub else None  # careers page linking out to a separate jobs site
            if q:
                ats, slug, ats_url = detect_ats(q[1])
                careers = q[0]
            if ats:
                break
    return {"status": "resolved" if ats else ("careers" if careers else "no_careers"),
            "careers_url": ats_url or careers, "ats": ats, "ats_slug": slug, "ats_url": ats_url}


def resolve(con, limit: int = 0, retry: bool = False, workers: int = 8, get=None) -> dict:
    states = ("new", "unreachable", "no_careers") if retry else ("new",)
    q = f"SELECT domain FROM companies WHERE status IN ({','.join('?' * len(states))}) ORDER BY added, domain"
    doms = [r["domain"] for r in con.execute(q + (f" LIMIT {int(limit)}" if limit else ""), states)]
    counts: dict[str, int] = {}
    with cf.ThreadPoolExecutor(workers) as ex:
        def safe(x):
            try:
                return resolve_one(x, get)
            except Exception as e:  # one odd site must not stop the run
                return {"status": "error"}

        for i, (d, res) in enumerate(zip(doms, ex.map(safe, doms)), 1):
            con.execute("UPDATE companies SET status=?, careers_url=?, ats=?, ats_slug=?, ats_url=?, checked=? "
                        "WHERE domain=?", (res["status"], res.get("careers_url", ""), res.get("ats", ""),
                                           res.get("ats_slug", ""), res.get("ats_url", ""), jobsdb.today(), d))
            k = res.get("ats") or res["status"]
            counts[k] = counts.get(k, 0) + 1
            if i % 25 == 0:
                con.commit()
    con.commit()
    return counts


# ---------- pull ----------
def bulk_cfg(row) -> dict | None:
    ats, slug = row["ats"], row["ats_slug"] or ""
    if not slug:
        return None
    cfg = {"adapter": ats, "company": row["name"], "name": f"co:{row['domain']}"}
    parts = slug.split("|")
    if ats == "lever":
        cfg.update(slug=parts[0], region=parts[1] if len(parts) > 1 else "")
    elif ats == "personio":
        cfg.update(slug=parts[0], tld=parts[1] if len(parts) > 1 else "de")
    elif ats == "workday":
        t, wd, site = parts
        cfg.update(endpoint=f"https://{t}.{wd}.myworkdayjobs.com/wday/cxs/{t}/{site}", max=400,
                   title=INTERN.pattern, workers=2)  # list pages are cheap; detail-fetch intern titles only
    elif ats == "smartrecruiters":
        cfg.update(company_id=parts[0], country="fr", max=400, skip_title=r"^(?!.*\b(intern|internship|stage|stagiaire|trainee|praktikum)\b)")
    else:
        cfg.update(slug=parts[0])
    return cfg


def keep(p: dict) -> bool:
    return bool(INTERN.search(p.get("title", ""))) and (not p.get("location") or bool(FRANCE.search(p["location"])))


def pull(con, track: str = "internship", dry: bool = False, fetcher=None, lookup=None) -> dict:
    import bulk as B
    rows = con.execute("SELECT * FROM companies WHERE status='resolved' AND ats_slug<>''").fetchall()
    gate = jobsdb.IntakeGate(lookup) if not dry else None
    stats = {"companies": 0, "postings": 0, "kept": 0, "new": 0, "errors": 0}
    for row in rows:
        cfg = bulk_cfg(row)
        if not cfg or cfg["adapter"] not in B.ADAPTERS:
            continue
        stats["companies"] += 1
        print(f"  pull {row['name'][:30]} ({cfg['adapter']})", file=sys.stderr, flush=True)
        try:
            if cfg["adapter"] == "workday" and not fetcher:  # whole tenant is too big: search the intern words
                got = {}
                for s in ("intern", "stage", "stagiaire"):
                    for p in B.fetch({**cfg, "search": s}):
                        got[p["url"]] = p
                posts = list(got.values())
            else:
                posts = (fetcher or B.fetch)(cfg)
        except Exception:
            stats["errors"] += 1
            continue
        stats["postings"] += len(posts)
        kept = [p for p in posts if keep(p)]
        stats["kept"] += len(kept)
        if dry:
            for p in kept[:3]:
                print(f"  {row['name'][:24]} | {p['title'][:60]} | {p['location'][:24]}")
            continue
        n = sum(jobsdb.upsert(con, portal=row["ats"], query=f"company:{row['sources'].split(',')[0]}",
                              track=track, gate=gate, **{k: p.get(k, "") for k in B.KEYS}) for p in kept)
        stats["new"] += n
        con.execute("UPDATE companies SET pulled=?, found=? WHERE domain=?", (jobsdb.today(), len(kept), row["domain"]))
    con.commit()
    if gate:
        stats["already_applied"] = gate.dropped
    return stats


# ---------- report ----------
def priority(cats: str, order: list[str]) -> int:
    idx = [order.index(c) for c in (cats or "").split(",") if c in order]
    return min(idx) if idx else len(order)


def order_list() -> list[str]:
    f = paths.user_file("company_sources.json")
    return json.loads(f.read_text(encoding="utf-8")).get("priority", []) if f.exists() else []


def export(con, out: Path = OUT_CSV) -> int:
    order = order_list()
    rows = [r for r in con.execute("SELECT * FROM companies WHERE status<>'excluded'")]
    rows.sort(key=lambda r: (priority(r["categories"], order), r["status"] != "resolved", jobsdb.fold(r["name"])))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["company", "website", "careers_url", "ats", "status", "internships_found", "categories", "sources"])
        for r in rows:
            w.writerow([r["name"], "https://" + r["domain"], r["careers_url"] or "", r["ats"] or "", r["status"],
                        r["found"] or 0, r["categories"] or "", r["sources"] or ""])
    return len(rows)


def show(con, unresolved: bool = False, top: int = 20) -> None:
    tot = con.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    st = con.execute("SELECT status, COUNT(*) n FROM companies GROUP BY status ORDER BY n DESC").fetchall()
    at = con.execute("SELECT ats, COUNT(*) n FROM companies WHERE ats<>'' GROUP BY ats ORDER BY n DESC").fetchall()
    print(f"companies: {tot} | " + ", ".join(f"{r['status']} {r['n']}" for r in st))
    print("ats: " + (", ".join(f"{r['ats']} {r['n']}" for r in at) or "none yet"))
    if unresolved:
        order = order_list()
        rows = con.execute("SELECT name, careers_url, categories FROM companies WHERE status='careers'").fetchall()
        for r in sorted(rows, key=lambda r: (priority(r["categories"], order), jobsdb.fold(r["name"])))[:top]:
            print(f"  {r['name'][:30]} | {r['categories']} | {r['careers_url']}")


def main(argv: list[str]) -> int:
    jobsdb.utf8_out()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]

    def opt(name, default=None):
        return rest[rest.index(name) + 1] if name in rest and rest.index(name) + 1 < len(rest) else default

    con = connect()
    if cmd == "collect":
        src = sources()
        keys = list(src) if not rest or rest[0] == "all" else [rest[0]]
        for k in keys:
            if k not in src:
                print(f"collect: unknown source {k!r}; configured: {', '.join(src) or 'none'}")
                return 1
            if src[k].get("enabled") is False:
                continue
            rows = KINDS[src[k]["kind"]](src[k])
            if "--dry-run" in rest:
                for r in rows[:8]:
                    print(f"  {r['name'][:40]} | {r['website'][:60]}")
                print(f"collect {k}: {len(rows)} rows (dry run)")
                continue
            found, new, excl = store(con, rows, k, src[k])
            print(f"collect {k}: {len(rows)} rows, {found} with a website, {new} new, {excl} excluded")
    elif cmd == "resolve":
        c = resolve(con, int(opt("--limit", 0)), "--retry" in rest)
        print("resolve: " + (", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda x: -x[1])) or "nothing to do"))
    elif cmd == "pull":
        s = pull(con, opt("--track", "internship"), "--dry-run" in rest)
        print("pull: " + ", ".join(f"{k} {v}" for k, v in s.items()))
    elif cmd == "show":
        show(con, "--unresolved" in rest, int(opt("--top", 20)))
    elif cmd == "export":
        out = Path(opt("--out", str(OUT_CSV)))
        print(f"export: {export(con, out)} companies -> {out}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
