"""Track: remote (fully remote junior software development). Config: user/tracks/remote.json.

Accepts part-time, full-time (CDD/CDI) and freelance/contract roles from employers anywhere, as long as the role is
fully remote and open to someone living in France. Internships and alternance belong to the internship track.

decide(): already handled -> config excludes (seniority) -> software title -> deal-breakers (shared clearance /
defence / fluent French, internship contract, hybrid or on-site, country-locked, too many years) -> skill fit score.
"""
from __future__ import annotations

import re

from .common import CLEARANCE, DEFENCE, FLUENT_FR, config_gate, fold, handled, limit

DEFAULT_MIN = 45
TITLE_ONLY_SLACK = 15
MAX_YEARS = limit("remote", "max_years", 3)  # "N+ years" above this is a deal-breaker; 2..max is a penalty

TITLE_OK = re.compile(r"develop|developpeu|software|logiciel|engineer|ingenieur|programm|python|c\+\+|backend|back-end|"
                      r"firmware|embedded|embarque|\bai\b|\bml\b|machine learning|llm|automation|qa\b|test|computer vision|"
                      r"robotic|devops|full ?stack|coder")
TITLE_KILL = re.compile(r"sales|marketing|recruit|talent|account|support agent|customer|data entry|annotat|transcri|"
                        r"tutor|teacher|writer|content|translator|\bdesigner\b|ux|ui/ux|seo|community")
# a stack named in the title that the profile must never claim: the role is built around it
TITLE_STACK = re.compile(r"c#|\.net|\bjava\b(?!script)|javascript|typescript|node\.?js|angular|react|vue|php|ruby|golang|"
                         r"\bgo\b|kotlin|swift|flutter|salesforce|\bsap\b|magento|wordpress|shopify|power platform|selenide")
INTERN = re.compile(r"\b(stage|stagiaire|intern|internship|alternance|alternant|apprenti|apprentice|work[- ]study|pfe)\b")

REMOTE = re.compile(r"fully remote|full[- ]remote|100 ?% (remote|teletravail)|remote[- ]first|remote only|work from (home|anywhere)|"
                    r"teletravail (complet|total|integral)|full teletravail|\bremote\b|anywhere")
FULLY = re.compile(r"fully remote|full[- ]remote|100 ?% (remote|teletravail)|remote[- ]first|remote only|work from anywhere|"
                   r"teletravail (complet|total|integral)|full teletravail")
HYBRID = re.compile(r"\bhybrid\b|hybride|\bon[- ]?site\b|sur site|presentiel|\d (days?|jours?) (a|per|par) (week|semaine) "
                    r"(in|au|on)|in[- ]office|au bureau")
# Remote but tied to a country other than France: the employer cannot hire a France resident.
COUNTRY_LOCK = re.compile(r"\b(us|usa|u\.s\.|united states|canada|uk|united kingdom|india|brazil|latam|australia|"
                          r"germany|spain|poland|portugal|netherlands)[ -]?(only|based|residents?)\b|"
                          r"(must|need to) (be )?(located|based|reside|live) in (the )?(us|usa|united states|canada|uk|"
                          r"united kingdom|india|germany|spain|poland|netherlands)|authori[sz]ed to work in the (us|united states|uk)|"
                          r"\bus citizens?\b|remote \((us|usa|uk|canada|india|latam)\)|green card|\bw-?2\b|security clearance")
FOREIGN = re.compile(r"spain|espana|madrid|barcelona|italy|ital|milan|rome|germany|deutschland|berlin|munich|poland|polska|"
                     r"warsaw|warszawa|krakow|ukraine|\bua\b|kyiv|serbia|belgrade|switzerland|zurich|portugal|lisbon|"
                     r"romania|bucharest|netherlands|amsterdam|belgium|brussels|finland|helsinki|sweden|stockholm|"
                     r"czech|prague|hungary|budapest|greece|athens|turkey|istanbul|india|bangalore|pakistan|"
                     r"philippines|brazil|argentina|mexico|colombia|egypt|nigeria|united states|\busa?\b|canada|"
                     r"united kingdom|\buk\b|london|ireland|dublin")
OPEN_EU_LOC = re.compile(r"europe|\beu\b|emea|worldwide|anywhere|global|france")
OPEN_EU = re.compile(r"(remote|anywhere|based|located|work) (in|within|across|from) (the )?(europe|eu\b|emea)|anywhere in (the )?"
                     r"(world|europe)|worldwide|work from anywhere|any (eu |european )?country|eu[- ]based|european time ?zones?|"
                     r"\bcet\b|including france|france,|, france")
YEARS = re.compile(r"\b(\d{1,2}) ?\+? ?(?:years?|ans|annees)(?: of)? (?:of )?(?:professional |hands-on |commercial |relevant )?"
                   r"(?:experience|d.experience|in software|as a)")

DEAL = [CLEARANCE, FLUENT_FR, DEFENCE]
# (regex on folded text, weight, label). Title hits count triple.
POS = [
    (r"python", 8, "Python"), (r"c\+\+|\bcpp\b", 7, "C++"), (r"\bc\b(?! level|#)|langage c\b|embedded c", 4, "C"),
    (r"linux|bash|shell", 5, "Linux"), (r"embedded|embarque|firmware|microcontr|stm32|esp32", 5, "embedded"),
    (r"\bgit\b|github|gitlab", 3, "Git"), (r"docker|container", 4, "Docker"), (r"\bsql\b|sqlite|mysql|postgres", 4, "SQL"),
    (r"pytest|unit test|test automation|automated test|\bqa\b|ci/cd|continuous integration", 5, "testing"),
    (r"\bllm|claude|openai|gpt|agent|genai|generative ai|prompt", 6, "LLM/agents"),
    (r"machine learning|deep learning|pytorch|scikit|tensorflow|\bml\b|\bai\b", 4, "ML"),
    (r"opencv|computer vision|yolo|image processing", 5, "vision"), (r"ros ?2|\bros\b|robot", 4, "robotics"),
    (r"kalman|sensor|signal processing|real[- ]time", 4, "sensors/RT"), (r"opengl|vulkan|graphics", 4, "graphics"),
    (r"pandas|numpy|data pipeline|automation|scripting", 3, "data/automation"), (r"\bapi\b|rest|backend|back-end", 3, "backend"),
    (r"automotive|can bus|vehicle|iot", 3, "auto/IoT"), (r"ffmpeg|video|audio|speech|whisper|tts", 3, "media"),
    (r"junior|entry[- ]level|graduate|new grad|debutant|0-2 years|1-2 years", 6, "junior"),
    (r"english|international", 2, "English"),
    # candidate 2026-11-29: postings that ask for an email or direct contact go first (pipeline.py next orders on it)
    (r"(send|email|e-mail|envoye[rz]?) (your |votre )?(cv|resume|candidature|application)|apply by e-?mail|"
     r"contact (me|us|directly)|reach out (to me|directly)|dm me|[a-z0-9._-]+@[a-z0-9-]+\.[a-z]{2,}", 8, "direct-contact"),
]
PEN = [  # stacks the profile must never claim (user_profile.py show never_claim): penalty, not a hard skip
    (r"javascript|typescript|react|angular|vue\.?js|node\.?js|next\.?js|frontend|front-end", 10, "JS/frontend"),
    (r"\bjava\b|spring boot|kotlin", 8, "Java"), (r"c#|\.net|dotnet|unity3d", 8, "C#/.NET"),
    (r"\bgolang\b|\bgo developer|\bgo\b,", 8, "Go"), (r"\brust\b", 6, "Rust"), (r"\bphp\b|laravel|ruby|rails", 10, "PHP/Ruby"),
    (r"swift|ios|android", 8, "mobile"), (r"salesforce|sap\b|servicenow", 10, "ERP"),
    (r"verilog|vhdl|fpga", 10, "HDL"), (r"kubernetes|terraform|aws|azure|gcp", 3, "cloud"),
]


def score(title: str, body: str, location: str = ""):
    """(score, hits, flags, dead). dead=True means a deal-breaker; flags[0] is its reason."""
    ft, fb, fl = fold(title), fold(body), fold(location)
    if re.search(r"status: (closed|expired)", fb):
        return 0, [], ["expired"], True
    if INTERN.search(ft):
        return 0, [], ["internship/alternance (internship track)"], True
    for rx, why in DEAL:
        m = re.search(rx, fb) or re.search(rx, ft)
        if m and not (why == "defence/nuclear" and not re.search(rx, ft) and len(re.findall(rx, fb)) < 2):
            return 0, [], [why], True
    if len(re.findall(r"[Ѐ-ӿ]", body)) > 150:
        return 0, [], ["posting in Cyrillic (local-language role)"], True
    allt = f"{ft} \n {fl} \n {fb}"
    if COUNTRY_LOCK.search(allt):
        return 0, [], ["remote locked to another country"], True
    if HYBRID.search(f"{ft} {fl}") and not FULLY.search(allt):
        return 0, [], ["hybrid/on-site"], True
    if fb and HYBRID.search(fb) and not REMOTE.search(f"{ft} {fl}") and not FULLY.search(fb):
        return 0, [], ["hybrid/on-site"], True
    years = [int(y) for y in YEARS.findall(fb) if int(y) < 30]
    if years and min(years) > MAX_YEARS:
        return 0, [], [f"{min(years)}+ years required"], True
    s, hits, flags = 15, [], []
    for rx, w, lab in POS:
        if re.search(rx, ft):
            s += 3 * w
            hits.append(lab.upper())
        elif fb and re.search(rx, fb):
            s += w
            hits.append(lab)
    if years and min(years) >= 2:
        s -= 8
        flags.append(f"{min(years)}y")
    if fb and not REMOTE.search(allt):
        s -= 15  # portal filter said remote but the text does not: read before applying
        flags.append("remote?")
    core = re.split(r"sign in to read and join|\bsee also\b|similar jobs", fb)[0]  # drop board footers ("remote worldwide jobs")
    if FOREIGN.search(fl) and not OPEN_EU_LOC.search(fl) and not OPEN_EU.search(core):
        s -= 20  # located in one foreign country with no Europe/worldwide wording: usually a local contract
        flags.append("foreign-loc")
    for rx, w, lab in PEN:
        n = len(re.findall(rx, fb)) + 2 * len(re.findall(rx, ft))
        if n:
            s -= w if n < 3 else int(w * 1.5)
            flags.append(lab)
    return max(0, min(100, s)), hits, flags, False


def decide(row, desc: str, lk, min_score: int):
    """Return (stage, score, hits, flags, reason)."""
    v = handled(row, lk)
    if v:
        return v
    t = row["title"] or ""
    why = config_gate("remote", t, desc)
    if why:
        return "discarded", 0, "", "", "deal-breaker: " + why
    ft = fold(t)
    if not TITLE_OK.search(ft) or TITLE_KILL.search(ft):
        return "discarded", None, "", "", "not a software-development title"
    m = TITLE_STACK.search(t.lower())
    if m:
        return "discarded", 0, "", "", f"deal-breaker: title stack {m.group(0)} (not claimable)"
    keys = row.keys() if hasattr(row, "keys") else []
    loc = (row["location"] if "location" in keys else "") or ""
    s, hits, flags, dead = score(t, desc or "", loc)
    if dead:
        return "discarded", 0, "", ",".join(flags), "deal-breaker: " + (flags[0] if flags else "?")
    flag_txt = ",".join(flags + ([] if desc else ["title-only"]))
    if s < (min_score if desc else min_score - TITLE_ONLY_SLACK):
        return "discarded", s, ",".join(hits), flag_txt, f"low fit {s}"
    return "fit", s, ",".join(hits), flag_txt, ""
