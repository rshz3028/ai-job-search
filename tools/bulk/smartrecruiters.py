"""SmartRecruiters adapter: one company's postings from the public SmartRecruiters API (no key needed).

Config keys (config/bulk.json):
  company_id   the id in jobs.smartrecruiters.com/<company_id>/... (e.g. "AccorHotel")
  country      ISO code filter, e.g. "fr"
  cities       list of city names to query (each one is a separate list call); omit for the whole country
  skip_title   optional regex: postings whose title matches are not fetched (managers, apprentices, 39h CDI...)
  company_field optional customField label whose value names the site (e.g. the hotel); used as company
  max          optional cap on postings fetched (default 1000)
  workers      optional parallel detail fetches (default 6)

List: GET /v1/companies/<id>/postings?country&city&limit=100&offset -> content[], totalFound.
Detail: GET /v1/companies/<id>/postings/<posting id> -> name, location, customField[], jobAd.sections{}.
"""
from __future__ import annotations

import concurrent.futures as cf
import re

from .workday import clean, http

API = "https://api.smartrecruiters.com/v1/companies/{cid}/postings"
PAGE = 100


def list_ids(cfg: dict, get=http) -> list[str]:
    base, cap = API.format(cid=cfg["company_id"]), int(cfg.get("max", 1000))
    skip = re.compile(cfg["skip_title"], re.I) if cfg.get("skip_title") else None
    ids: list[str] = []
    for city in cfg.get("cities") or [None]:
        off = 0
        while len(ids) < cap:
            q = f"?limit={PAGE}&offset={off}" + (f"&country={cfg['country']}" if cfg.get("country") else "")
            if city:
                q += "&city=" + city.replace(" ", "%20")
            d = get(base + q)
            page = (d or {}).get("content") or []
            ids += [p["id"] for p in page
                    if p.get("id") and p["id"] not in ids and not (skip and skip.search(p.get("name", "")))]
            off += PAGE
            if not page or off >= (d or {}).get("totalFound", 0):
                break
    return ids[:cap]


def to_posting(d: dict, cfg: dict) -> dict:
    fields = {c.get("fieldLabel"): c.get("valueLabel") for c in d.get("customField") or []}
    site = fields.get(cfg.get("company_field", ""), "") if cfg.get("company_field") else ""
    secs = (d.get("jobAd") or {}).get("sections") or {}
    desc = "\n".join(clean((secs.get(k) or {}).get("text", ""))
                     for k in ("jobDescription", "qualifications", "additionalInformation"))
    sched = fields.get("Job Schedule") or (d.get("typeOfEmployment") or {}).get("label") or ""
    loc = d.get("location") or {}
    return {"company": f"{cfg['company']} - {site}" if site else cfg["company"],
            "title": d.get("name", ""),
            "url": f"https://jobs.smartrecruiters.com/{cfg['company_id']}/{d.get('id')}",
            "location": loc.get("fullLocation") or loc.get("city") or "",
            "description": (f"Schedule: {sched}\n" if sched else "") + desc,
            "posted": d.get("releasedDate", "")}


def fetch(cfg: dict, get=http) -> list[dict]:
    base = API.format(cid=cfg["company_id"])
    ids = list_ids(cfg, get)
    with cf.ThreadPoolExecutor(int(cfg.get("workers", 6))) as ex:
        details = list(ex.map(lambda i: get(f"{base}/{i}"), ids))
    return [to_posting(d, cfg) for d in details if d and d.get("name")]
