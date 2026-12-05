"""Track: speculative outreach to small startups (kind prospects). A target is a company, not a posting.

Collection, address crawling (published addresses on the company's own pages only) and email drafting stay in
tools/startup_outreach.py (outreach/startups.db). find() bridges its drafted companies into data/jobs.db as rows
titled "<Company> (company)" with contact_email / contact_source, so rank, next, status, mark and learn treat this
track like the others. Sending and recording: docs/tracks/startups.md.
"""
from __future__ import annotations

import re
import sqlite3

from .common import CLEARANCE, DEFENCE, ROOT, config_gate, fold, handled, limit, track_config

DEFAULT_MIN = 20
TITLE_ONLY_SLACK = 0
SOURCE_DB = ROOT / "outreach" / "startups.db"
BIG = re.compile(r"\b(cac 40|fortune 500|groupe|group plc|\d{4,} (employees|salaries))\b")


def find(con, source_db=SOURCE_DB) -> tuple[int, int]:
    """Copy drafted companies with a published address from the outreach db into jobs.db (stage found).
    Returns (seen, new). Companies already in jobs.db keep their stage."""
    import jobsdb
    if not source_db.exists():
        print(f"startups find: {source_db.relative_to(ROOT).as_posix()} missing; run "
              "`python tools/startup_outreach.py collect` / `crawl` / `draft` first")
        return 0, 0
    src = sqlite3.connect(source_db)
    src.row_factory = sqlite3.Row
    seen = new = 0
    for r in src.execute("SELECT * FROM co WHERE status='drafted' AND email IS NOT NULL"):
        seen += 1
        url = r["website"] or f"https://{r['domain']}"
        desc = " ".join(x for x in (r["one_liner"], r["description"], r["tags"]) if x)
        new += jobsdb.upsert(con, company=r["name"], title=f"{r['name']} (company)", url=url,
                             location=r["location"] or "", description=desc, portal="startups", track="startups")
        con.execute("UPDATE postings SET contact_email=?, contact_source=?, note=? WHERE url=? AND track='startups'",
                    ((r["email"] or "").lower(), r["email_source"] or "", f"team {r['team_size'] or '?'}; "
                     f"outreach id {r['id']}; tier {r['tier'] or '?'}", url))
    con.commit()
    src.close()
    print(f"startups find: {seen} drafted companies with a published address, {new} new in jobs.db")
    return seen, new


def decide(row, desc: str, lk, min_score: int):
    """(stage, score, hits, flags, reason) for one company row."""
    h = handled(row, lk)
    if h:
        return h
    name = (row["company"] or "").strip()
    why = config_gate("startups", name, desc)
    if why:
        return "discarded", 0, "", "", "deal-breaker: " + why
    text = fold(f"{name} {desc}")
    for rx, label in (DEFENCE, CLEARANCE):
        if re.search(rx, text):
            return "discarded", 0, "", "", f"deal-breaker: {label}"
    keys = row.keys() if hasattr(row, "keys") else []
    if "contact_email" in keys and not row["contact_email"]:
        return "discarded", 0, "", "", "no published address"
    note = row["note"] if "note" in keys else ""
    m = re.search(r"team (\d+)", note or "")
    if BIG.search(text) or (m and int(m.group(1)) > limit("startups", "max_employees", 50)):
        return "discarded", 0, "", "", "deal-breaker: not a small company"
    where = fold(row["location"] or "")
    loc = limit("startups", "location_rx")  # e.g. Paris region only; remove it to include remote targets
    if loc and not re.search(loc, where):
        return "discarded", 0, "", "", f"outside the target area ({(row['location'] or '?')[:30]})"
    score, hits = 0, []
    for s in track_config("startups").get("sectors", []):
        if re.search(s["rx"], text):
            score += s["weight"]
            hits.append(s["name"])
    if re.search(r"paris|ile-de-france", where):
        score += 10
        hits.append("Paris")
    if m:
        score += max(0, 10 - int(m.group(1)) // 5)  # smaller team ranks higher
    if score < min_score:
        return "discarded", score, ", ".join(hits), "", f"low fit {score}"
    return "fit", score, ", ".join(hits), "", ""
