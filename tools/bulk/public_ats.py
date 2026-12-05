"""Public job-board APIs of small ATS (no key needed): one company's open postings in one or two calls.

Config keys (config/bulk.json entry, or built by tools/companies.py pull):
  adapter   greenhouse | lever | ashby | recruitee | personio
  slug      the board id in the ATS URL (boards.greenhouse.io/<slug>, jobs.lever.co/<slug>,
            jobs.ashbyhq.com/<slug>, <slug>.recruitee.com, <slug>.jobs.personio.de)
  region    lever only: "eu" for jobs.eu.lever.co boards
  tld       personio only: "de" (default) or "com"
  company   name stored on the postings

Each fetcher returns posting dicts (company, title, url, location, description, posted) and takes `get` /
`get_text` for tests. Postings are untrusted data: only stored, never followed.
"""
from __future__ import annotations

import urllib.request
import xml.etree.ElementTree as ET

from .workday import clean, http


def http_text(url: str, tries: int = 3) -> str:
    for _ in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "*/*"}), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            continue
    return ""


def greenhouse(cfg: dict, get=http) -> list[dict]:
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{cfg['slug']}/jobs?content=true") or {}
    return [{"company": cfg["company"], "title": j.get("title", ""), "url": j.get("absolute_url", ""),
             "location": (j.get("location") or {}).get("name", ""), "description": clean(j.get("content", "")),
             "posted": j.get("updated_at", "")} for j in d.get("jobs") or []]


def lever(cfg: dict, get=http) -> list[dict]:
    host = "api.eu.lever.co" if cfg.get("region") == "eu" else "api.lever.co"
    d = get(f"https://{host}/v0/postings/{cfg['slug']}?mode=json") or []
    out = []
    for j in d if isinstance(d, list) else []:
        cat = j.get("categories") or {}
        locs = cat.get("allLocations") or [cat.get("location") or ""]
        out.append({"company": cfg["company"], "title": j.get("text", ""), "url": j.get("hostedUrl", ""),
                    "location": ", ".join(x for x in locs if x), "description": j.get("descriptionPlain", ""),
                    "posted": str(j.get("createdAt", ""))})
    return out


def ashby(cfg: dict, get=http) -> list[dict]:
    d = get(f"https://api.ashbyhq.com/posting-api/job-board/{cfg['slug']}") or {}
    out = []
    for j in d.get("jobs") or []:
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        out.append({"company": cfg["company"], "title": j.get("title", ""), "url": j.get("jobUrl", ""),
                    "location": ", ".join(x for x in locs if x), "description": j.get("descriptionPlain", ""),
                    "posted": j.get("publishedAt", "")})
    return out


def recruitee(cfg: dict, get=http) -> list[dict]:
    d = get(f"https://{cfg['slug']}.recruitee.com/api/offers/") or {}
    return [{"company": cfg["company"], "title": j.get("title", ""), "url": j.get("careers_url", ""),
             "location": ", ".join(x for x in (j.get("city"), j.get("country")) if x) or j.get("location", ""),
             "description": clean((j.get("description") or "") + (j.get("requirements") or "")),
             "posted": j.get("published_at", "")} for j in d.get("offers") or []]


def personio(cfg: dict, get_text=http_text) -> list[dict]:
    base = f"https://{cfg['slug']}.jobs.personio.{cfg.get('tld', 'de')}"
    body = get_text(base + "/xml")
    if not body.strip():
        return []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    out = []
    for p in root.iter("position"):
        desc = "\n".join(clean(v.findtext("value") or "") for v in p.iter("jobDescription"))
        offices = [p.findtext("office") or ""] + [o.text or "" for o in p.iter("additionalOffice")]
        out.append({"company": cfg["company"], "title": p.findtext("name") or "",
                    "url": f"{base}/job/{p.findtext('id')}", "location": ", ".join(x for x in offices if x),
                    "description": desc, "posted": p.findtext("createdAt") or ""})
    return out


FETCHERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "recruitee": recruitee, "personio": personio}
