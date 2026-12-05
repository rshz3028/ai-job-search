"""Arbeitnow (arbeitnow.com): public JSON job-board API, Germany/EU and remote. Worked example of a portal plugin."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (compatible; job-search-pipeline)"


def search(query: str, page: int, cfg: dict) -> list[dict]:
    url = "https://www.arbeitnow.com/api/job-board-api?" + urllib.parse.urlencode({"page": page})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    words = [w for w in query.lower().split() if len(w) > 2]
    out = []
    for j in data.get("data", []):
        hay = f"{j.get('title', '')} {' '.join(j.get('tags', []))}".lower()
        if words and not any(w in hay for w in words):
            continue
        out.append({"company": j.get("company_name", ""), "title": j.get("title", ""), "url": j.get("url", ""),
                    "location": ("Remote " if j.get("remote") else "") + (j.get("location") or ""),
                    "posted": str(j.get("created_at", ""))})
    return out
