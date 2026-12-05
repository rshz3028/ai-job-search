"""tools/companies.py + tools/bulk/public_ats.py: source parsing, ATS detection, resolve and pull (all offline)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import companies as C  # noqa: E402
from bulk import public_ats as P  # noqa: E402


class Resp:
    def __init__(self, url, text="", status=200, ctype="text/html"):
        self.url, self.text, self.status_code, self.headers = url, text, status, {"Content-Type": ctype}

    def json(self):
        import json
        return json.loads(self.text)


def fake_web(pages: dict):
    """get(url, timeout) over a dict {url: html | (status, html)}; robots.txt 404 unless given."""
    def get(url, timeout=15):
        v = pages.get(url)
        if v is None:
            return Resp(url, "", 404)
        status, body = v if isinstance(v, tuple) else (200, v)
        return Resp(url, body, status, "text/plain" if url.endswith("robots.txt") else "text/html")
    return get


class FakeLookup:
    def __init__(self, excluded=()):
        self.excluded = {e.lower() for e in excluded}

    def find(self, company, title, url=""):
        if company.lower() in self.excluded:
            return "excluded", {"s": "excluded", "why": f"excluded employer '{company}'", "lbl": company}
        return None


class Base(unittest.TestCase):
    def setUp(self):
        C._robots.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.con = C.connect(Path(self.tmp.name) / "jobs.db")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()


class Detect(unittest.TestCase):
    def test_api_ats_slugs(self):
        cases = {
            '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme">': ("greenhouse", "acme"),
            '<a href="https://jobs.eu.lever.co/acme-x">': ("lever", "acme-x|eu"),
            '<a href="https://jobs.lever.co/acme">': ("lever", "acme"),
            '<a href="https://jobs.ashbyhq.com/acme">': ("ashby", "acme"),
            '<a href="https://acme.recruitee.com/o/x">': ("recruitee", "acme"),
            '<iframe src="https://acme.jobs.personio.com/">': ("personio", "acme|com"),
            '<a href="https://jobs.smartrecruiters.com/AcmeSA/123">': ("smartrecruiters", "AcmeSA"),
            '<a href="https://acme.wd3.myworkdayjobs.com/fr-FR/Ext_Careers">': ("workday", "acme|wd3|Ext_Careers"),
        }
        for html, want in cases.items():
            self.assertEqual(C.detect_ats(html)[:2], want, html)

    def test_label_only_and_none(self):
        self.assertEqual(C.detect_ats('<a href="https://career5.successfactors.eu/career?company=X">')[:2],
                         ("successfactors", ""))
        self.assertEqual(C.detect_ats('<a href="https://apply.workable.com/acme/">')[:2], ("workable", ""))
        self.assertEqual(C.detect_ats('<a href="https://www.linkedin.com/company/acme/jobs">')[0], "")

    def test_company_hosts(self):
        self.assertTrue(C.is_company_host("valeox.com"))
        for d in ("linkedin.com", "fonts.googleapis.com", "t.co", "gmpg.org", "auvergnerhonealpes.gouv.fr"):
            self.assertFalse(C.is_company_host(d), d)

    def test_career_hint_word_bounds(self):
        self.assertIsNone(C.CAREER_HINT.search("/demantelement-et-reemploi"))
        self.assertTrue(C.CAREER_HINT.search("/fr/carrieres"))


class Collect(Base):
    def test_detail_drops_sitewide_links_and_prefers_name_match(self):
        footer = '<a href="https://sponsor-strip.com">S</a>'
        pages = {"https://show.org/list": "".join(f'<a href="/exhibitors/c{i}">c{i}</a>' for i in range(5))}
        for i in range(5):
            pages[f"https://show.org/exhibitors/c{i}"] = (
                f'<h1>Company{i} GmbH</h1>{footer}<a href="https://partner{i}.net">p</a>'
                f'<a href="https://www.company{i}.com/">site</a><a href="https://show.org/x">own</a>')
        rows = C.collect_detail({"list": "https://show.org/list", "detail": "^/exhibitors/"}, fake_web(pages))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], {"name": "Company0 GmbH", "website": "https://www.company0.com/"})

    def test_paginated_list_and_robots_disallow(self):
        pages = {"https://show.org/robots.txt": "User-agent: *\nDisallow: /exhibitors/c1\n",
                 "https://show.org/list?p=1": '<a href="/exhibitors/c0">x</a>',
                 "https://show.org/list?p=2": '<a href="/exhibitors/c1">x</a>',
                 "https://show.org/exhibitors/c0": '<h1>Acme</h1><a href="https://acme.fr">a</a>',
                 "https://show.org/exhibitors/c1": '<h1>Blocked</h1><a href="https://blocked.fr">b</a>'}
        rows = C.collect_detail({"list": "https://show.org/list?p={n}", "pages": [1, 2], "detail": "^/exhibitors/"},
                                fake_web(pages))
        self.assertEqual([r["name"] for r in rows], ["Acme"])

    def test_links_kind(self):
        pages = {"https://fs.org/sponsors": '<a href="https://fs.org/x">own</a><a href="https://acme.com"><img alt="Acme"></a>'
                                            '<a href="https://linkedin.com/x">li</a>'}
        rows = C.collect_links({"list": "https://fs.org/sponsors"}, fake_web(pages))
        self.assertEqual(rows, [{"name": "Acme", "website": "https://acme.com"}])

    def test_store_merges_sources_and_marks_excluded(self):
        lk = FakeLookup({"Thales"})
        C.store(self.con, [{"name": "Acme", "website": "https://www.acme.com"},
                           {"name": "Thales", "website": "https://thalesgroup.com"}], "s1", {"category": "auto"}, lk)
        found, new, excl = C.store(self.con, [{"name": "ACME SA", "website": "https://acme.com/fr"}], "s2",
                                   {"category": "embedded"}, lk)
        self.assertEqual((found, new, excl), (1, 0, 0))
        r = self.con.execute("SELECT * FROM companies WHERE domain='acme.com'").fetchone()
        self.assertEqual((r["sources"], r["categories"], r["status"]), ("s1,s2", "auto,embedded", "new"))
        self.assertEqual(self.con.execute("SELECT status FROM companies WHERE domain='thalesgroup.com'").fetchone()[0],
                         "excluded")


class Resolve(Base):
    def test_careers_page_with_ats(self):
        pages = {"https://acme.com/": '<a href="/fr/carrieres">Carrières</a>',
                 "https://acme.com/fr/carrieres": '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme">'}
        r = C.resolve_one("acme.com", fake_web(pages))
        self.assertEqual((r["status"], r["ats"], r["ats_slug"]), ("resolved", "greenhouse", "acme"))

    def test_custom_careers_site_and_none(self):
        pages = {"https://acme.com/": '<a href="/jobs">Jobs</a>', "https://acme.com/jobs": "<p>send a CV</p>",
                 "https://plain.com/": "<p>hello</p>"}
        self.assertEqual(C.resolve_one("acme.com", fake_web(pages))["status"], "careers")
        self.assertEqual(C.resolve_one("plain.com", fake_web(pages))["status"], "no_careers")
        self.assertEqual(C.resolve_one("gone.com", fake_web(pages))["status"], "unreachable")


class Pull(Base):
    def test_keeps_french_internships_only(self):
        self.con.execute("INSERT INTO companies(domain, name, sources, status, ats, ats_slug) "
                         "VALUES ('acme.com','Acme','fsg','resolved','greenhouse','acme')")
        posts = [{"company": "Acme", "title": "Stage - Ingénieur logiciel embarqué", "url": "https://x/1", "location": "Paris"},
                 {"company": "Acme", "title": "Embedded Intern", "url": "https://x/2", "location": "Munich, Germany"},
                 {"company": "Acme", "title": "Senior Engineer", "url": "https://x/3", "location": "Lyon, France"},
                 {"company": "Acme", "title": "BMS Internship", "url": "https://x/4", "location": ""}]
        s = C.pull(self.con, fetcher=lambda cfg: posts, lookup=FakeLookup())
        self.assertEqual((s["postings"], s["kept"], s["new"]), (4, 2, 2))
        urls = {r[0] for r in self.con.execute("SELECT url FROM postings WHERE stage='found'")}
        self.assertEqual(urls, {"https://x/1", "https://x/4"})

    def test_bulk_cfg(self):
        row = {"ats": "workday", "ats_slug": "acme|wd3|Ext", "name": "Acme", "domain": "acme.com"}
        self.assertEqual(C.bulk_cfg(row)["endpoint"], "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Ext")
        cfg = C.bulk_cfg({**row, "ats": "smartrecruiters", "ats_slug": "AcmeSA"})
        import re
        skip = re.compile(cfg["skip_title"], re.I)
        self.assertTrue(skip.search("Senior Engineer"))
        self.assertFalse(skip.search("Stage BMS"))


class Adapters(unittest.TestCase):
    def test_parsers(self):
        gh = P.greenhouse({"slug": "a", "company": "A"}, get=lambda u: {"jobs": [
            {"title": "Intern", "absolute_url": "https://g/1", "location": {"name": "Paris"}, "content": "&lt;p&gt;x&lt;/p&gt;"}]})
        self.assertEqual((gh[0]["title"], gh[0]["location"], gh[0]["description"]), ("Intern", "Paris", "x"))
        lv = P.lever({"slug": "a", "company": "A", "region": "eu"}, get=lambda u: [
            {"text": "Stage", "hostedUrl": "https://l/1", "categories": {"allLocations": ["Lyon", "Paris"]}}])
        self.assertEqual(lv[0]["location"], "Lyon, Paris")
        ab = P.ashby({"slug": "a", "company": "A"}, get=lambda u: {"jobs": [
            {"title": "T", "jobUrl": "https://a/1", "location": "Paris", "secondaryLocations": [{"location": "Nice"}]}]})
        self.assertEqual(ab[0]["location"], "Paris, Nice")
        rc = P.recruitee({"slug": "a", "company": "A"}, get=lambda u: {"offers": [
            {"title": "T", "careers_url": "https://r/1", "city": "Rouen", "country": "France"}]})
        self.assertEqual(rc[0]["location"], "Rouen, France")
        xml = ("<workzag-jobs><position><id>7</id><name>Praktikum</name><office>Paris</office>"
               "<jobDescriptions><jobDescription><value>&lt;b&gt;d&lt;/b&gt;</value></jobDescription></jobDescriptions>"
               "</position></workzag-jobs>")
        ps = P.personio({"slug": "a", "company": "A"}, get_text=lambda u: xml)
        self.assertEqual((ps[0]["url"], ps[0]["description"]), ("https://a.jobs.personio.de/job/7", "d"))
        self.assertEqual(P.personio({"slug": "a", "company": "A"}, get_text=lambda u: "not xml <"), [])


if __name__ == "__main__":
    unittest.main()
