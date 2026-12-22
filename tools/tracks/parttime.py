"""Track: part-time student job, Paris region, English-speaking first (hotels and hostels especially).
Config: user/tracks/parttime.json. CV: python tools/parttime_cv.py <Slug>:hotel|hotel_night|hotel_service[:headline].

Hard rules (CLAUDE.md rule 1 and 4, candidate 2026-11-14 / 2026-11-19):
  <= 30 h/week (candidate 2026-11-25; was 20-24), no full-time, no internship/alternance, no teaching or childcare,
  on site in the Paris region.
Language gate (candidate, 2026-11-20): the job must work in English, or need very little French. A posting passes
only if it is written in English / names an English-speaking team, or says basic French is enough; any French
requirement above basic (bilingual, English + French, good/fluent French, B2+) is a deal-breaker.
Any role (candidate, 2026-11-23: "for part times the type of role doesn't matter, as long as I can work it"):
no title whitelist; only management / professional / internship titles are dropped. Hands-on back-of-house jobs
(HANDS_ON) written in French pass with a penalty when they ask for no French; customer-facing French ones do not.
decide(): already handled -> title kill -> deal-breakers -> language gate -> part-time score (TITLE_OK = +5).
"""
from __future__ import annotations

import re

from .common import CLEARANCE, DEFENCE, FLUENT_FR, config_gate, limit, fold, handled

DEFAULT_MIN = 45
TITLE_ONLY_SLACK = 15
MAX_HOURS = limit("parttime", "max_hours", 30)  # config limits.max_hours; never full-time

TITLE_OK = re.compile(
    r"recep|front (office|desk|of house)|night (audit|porter|crew|host|agent)|veilleur|\bhote|\bhost\b|hostess|"
    r"guest|concierge|room service|accueil|hostel|auberge|hotel|bagagiste|porter|lobby|petit.?dejeuner|breakfast|"
    r"\bextra\b|polyvalent|allrounder|all.rounder|sidekick|crew|welcom|chambre|housekeep|valet|"
    # widened 2026-11-20: English-friendly cafés, retail, tourism, airport, general student jobs
    r"barista|\bcafe\b|coffee|serveu|server|waiter|waitress|runner|team member|equipier|"
    r"vendeu|sales (associate|advisor|assistant|consultant)|retail|store (associate|assistant)|boutique|"
    r"conseill\w* de vente|client (advisor|adviser)|cashier|caissi|libraire|bookseller|"
    r"guide|tour\b|tourism|touris|museum|musee|visitor|ticket|billet|event staff|evenementiel|"
    r"duty.?free|airport|aeroport|passenger|passager|customer (service|experience|care)|ambassad|"
    r"student job|job etudiant|english speak|anglophone|"
    # technical part-time jobs (candidate 2026-11-23: "supplement my part time profile with my other technical skills")
    r"technicien|technician|tech support|it support|helpdesk|help desk|service desk|support (informatique|technique|it)|"
    r"informatique|\bit (assistant|student|helper|support)|computer|developer|developpeur|programm|python|software|"
    r"electroni|lab(oratory)? (assistant|technician|helper)|laboratoire|repair|repar|soldering|soudure|"
    r"data (entry|label\w*|annotat\w*|collection)|annotat|tester|testeur|\bqa\b|robot|arduino|"
    r"student (assistant|worker)|research assistant|assistant de recherche|genius|technical")
TITLE_KILL = re.compile(
    r"manager|directeur|director|responsable|chef de (reception|cuisine|partie|brigade)|premier de reception|sous.?chef|"
    r"superviseur|supervisor|gouvernant|comptab|controleur|controller|commercial|"
    r"sales (rep|representative|executive|development|engineer|director|lead)|key account|revenue|credit|"
    r"\bstage\b|stagiaire|intern\b|internship|alternan|apprenti|securite|security|infirm|aide.?soignant|\basv\b|"
    r"cuisinier|\bspa\b|praticien|chauffeur|driver|conducteur|marketing|\bcdi\b.*temps plein|"
    r"analyst|analyste|business|engineer|ingenieur|consultant|\bsenior\b|\blead\b|freelance|head of|"
    r"secretaire|administrati|hotel social|educat")
# Back-of-house / hands-on work that runs fine with basic French (warehouse, stock, cleaning, kitchen, assembly, lab)
HANDS_ON = re.compile(
    r"entrepot|logisti|preparat|manutention|manutentionnaire|magasinier|inventaire|mise en rayon|libre.?service|"
    r"\bels\b|employe (de )?(rayon|commerce|magasin)|nettoyage|proprete|menage|plonge|commis|aide.?cuisin|equipier|"
    r"livr|warehouse|picker|packer|packing|\bstock|cleaning|cleaner|kitchen|dishwash|agent de quai|conditionn|emballage|"
    r"\btri\b|recolte|vendange|cueill|montage|assembl|cabl|electroni|technicien|technician|laboratoire|\blab\b|"
    r"agent de production|operateur|operat\w+ de production|ouvrier|jardin|espaces verts|demenag|inventor")
FR_HANDS_ON_PENALTY = 10
# explicit part-time evidence only ("week-end" alone is not: full-time hotel jobs list weekend shifts)
PART_TIME = re.compile(r"part[- ]?time|temps partiel|mi-temps|\bextra(s)?\b|job etudiant|student job|"
                       r"contrat (d.?)?extra|vacation")
NO_PT_PENALTY = 25  # no part-time evidence and no hours stated: keep only strong English/hotel matches, flagged
FULL_TIME = re.compile(r"temps (plein|complet)|full[- ]time|\b(35|37|39) ?h(eures)?\b|35 hours|40 hours")
HOURS = re.compile(r"\b(\d{1,2}) ?(?:h|heures|hours|hrs)\b ?(?:/|par|per|a la|a|each|every)? ?(?:semaine|week|hebdo)")
DEAL = [
    (r"alternance|(contrat|offre|poste|formation) (d.?|en )?apprentissage|en apprentissage|apprenti\b|work[- ]study|convention de stage", "not a job (alternance/internship)"),
    (r"baby.?sit|garde d.?enfants?|nounou|creche|petite enfance|childcare|nanny|professeur|enseignant|teacher|"
     r"teaching|tutor|soutien scolaire|ecole bilingue|animat\w* (enfants|periscolaire)", "teaching/childcare"),
    (r"caces (\w+ )?(exige|obligatoire|indispensable|requis)|permis b (exige|obligatoire|indispensable|requis)|vehicule (personnel|indispensable)|driving licen[cs]e required",
     "car/licence required"),
    CLEARANCE,
    FLUENT_FR,
    (r"maitris\w* (imperativement |parfaitement )?(le |du |de la langue )?francais|"
     r"(bonne|parfaite|excellente) maitrise (du|de la langue) francais|parler couramment (le )?francais|parle\w* (le )?francais couramment",
     "fluent French required"),
    (r"carte (professionnelle )?cnaps|\bssiap\b", "security card required"),
    DEFENCE,
]
# French above basic level (checked only when FR_LITTLE does not match)
FR_NEED = re.compile(
    r"(english|anglais)\W+(and |et |& )?(french|francais)|(french|francais)\W+(and |et |& )?(english|anglais)|"
    r"bilingu|(good|strong|excellent|very good|professional|fluent|perfect|working|native)( command| knowledge| level)?"
    r"( of| in)?( spoken| written)? (french|francais)|(bon|tres bon|excellent|parfait) niveau (de |d.)?francais|"
    r"francais (courant|exige|requis|obligatoire|indispensable|imperatif|parle et ecrit|lu.? ecrit)|"
    r"(french|francais)( level)? ?:? ?(b2|c1|c2)|\b(b2|c1|c2) (in |en )?(french|francais)|"
    r"maitris\w* (du |de la langue |le )?francais|french (is )?(mandatory|required|essential|needed)|"
    r"(must|should|need to) speak french|proficient in the local language|french[- ]speaking (required|candidate|profile)|francophone (exige|requis)")
# French basic / optional / either-or: allowed
FR_LITTLE = re.compile(
    r"(basic|some|conversational|elementary|beginner|limited|notions? (of|de))( level of| knowledge of)? (french|francais)|"
    r"(french|francais) (is |would be )?(a plus|an asset|a bonus|helpful|appreciated|optional|not (required|necessary|mandatory)|"
    r"apprecie|souhaite|un plus|un atout|n.est pas (obligatoire|necessaire|requis|exige))|"
    r"no french (required|needed|necessary)|(without|sans) (speaking )?(french|parler francais)|"
    r"(french|francais) (a1|a2)|\b(a1|a2) (in |en )?(french|francais)|"
    r"(english|anglais) (or|ou) (french|francais)|(french|francais) (or|ou) (english|anglais)")
EN_TEAM = re.compile(r"english[- ]speaking|anglophone|working language is english|(team|we) (works?|speaks?) (in )?english|"
                     r"(work|travail\w*) (in|en) (english|anglais)|english only|non.?french speakers?")
# "anglais courant" in a French-written posting is not enough: the job still runs in French
EN_WORDS = re.compile(r"\b(the|and|you|your|with|our|we|will|for|guests?)\b")
FR_WORDS = re.compile(r"\b(le|la|les|et|vous|votre|nous|des|pour|avec|clients?)\b")
POS = [  # (regex, weight, label) on folded description
    (r"english[- ]speaking|anglophone|working language is english|team works in english", 15, "English team"),
    (r"english|anglais", 5, "English"),
    (r"international (guests|clientele|team|travell)|clientele internationale|from all over the world|nationalities", 5, "international"),
    (r"hotel|hostel|auberge|aparthotel|hospitality|hotellerie", 10, "hotel"),
    (r"recep|front (office|desk)|check.?in|guest", 8, "front desk"),
    (r"night|nuit", 3, "night"),
    (r"\bextra(s)?\b|flexible|weekend|week-end", 3, "flexible"),
    (r"embedded|electroni|arduino|soldering|soudure|python|linux|\bc\+\+|hardware|it support|helpdesk|help desk|"
     r"computer|informatique|robot|oscillosc|multimet|technical support", 10, "technical skills"),
    (r"no experience|sans experience|debutant|beginners? welcome|we will train|formation assuree", 5, "no exp needed"),
]
PEN = [
    (r"([2-9]|\d{2}) ?(ans|years|year|an)s? (d.?experience|of experience|minimum)|experience (de |of )?([2-9]) (ans|years)", 8, "2+ yrs exp"),
    (r"\bopera\b|protel|fidelio|\bmews\b|apaleo", 2, "PMS named"),
]
PARIS = re.compile(r"paris|ile.?de.?france|greater paris|hauts.?de.?seine|seine.?saint.?denis|val.?de.?marne|"
                   r"\b(75|77|78|91|92|93|94|95)\d{3}\b|\bidf\b|la defense|neuilly|charenton|saint.?ouen|puteaux|bagnolet|chessy|serris|"
                   r"bussy|tremblay|gentilly|montrouge|malakoff|suresnes|asnieres|colombes|bobigny|aubervilliers|"
                   r"villejuif|creteil|nogent|rosny|cergy|versailles|massy|vincennes|montreuil|saint.?denis|boulogne|"
                   r"issy|levallois|clichy|pantin|ivry|nanterre|courbevoie|rueil|noisy|marne.?la.?vallee|roissy|orly|"
                   # within ~200 km of Paris (candidate 2026-11-23: "a radius of 200km around paris"); Lille and Tours are just outside
                   r"reims|epernay|chalons|troyes|soissons|laon|saint.?quentin|chateau.?thierry|compiegne|beauvais|creil|senlis|"
                   r"chantilly|amiens|rouen|evreux|vernon|le havre|caen|lisieux|chartres|dreux|orleans|blois|montargis|"
                   r"auxerre|sens\b|le mans|alencon|\boise\b|\baisne\b|\beure\b|eure.?et.?loir|loiret|yonne|\baube\b|"
                   r"\bsomme\b|seine.?maritime|\bmarne\b")

# Regions around Paris. LinkedIn applies the track's linkedin_distance_mi radius itself, so a LinkedIn posting
# located in one of these regions is inside the radius even when the town is not in PARIS above.
NEAR_REGIONS = re.compile(r"normand|hauts.?de.?france|centre.?val.?de.?loire|grand est|bourgogne|pays de la loire|valenciennes")


def _desc_body(desc: str) -> str:
    """Drop LinkedIn's metadata lines ('Employment: Full-time' is often wrong for part-time posts)."""
    return "\n".join(l for l in desc.splitlines() if not re.match(r"\s*(Employment|Seniority|Industries|Status):", l))


def score(title: str, desc: str, location: str, lang_gate: bool = True, radius_searched: bool = False):
    ft, fb, fl = fold(title), fold(_desc_body(desc)), fold(location)
    if re.search(r"status: (closed|expired)", fold(desc)):
        return 0, [], ["expired"], True
    if not fl and desc != title and not PARIS.search(fb) and not PARIS.search(ft):
        return 0, [], ["no location near Paris"], True
    if fl and not PARIS.search(fl) and not PARIS.search(ft) and not (radius_searched and NEAR_REGIONS.search(fl)):
        return 0, [], ["more than 200 km from Paris"], True
    # "La Défense" is the business district, not the defence industry
    fb_deal = re.sub(r"(paris |puteaux |courbevoie )?la defense(?! (nationale|des armees|du territoire))", "ldf", fb)
    ft_deal = re.sub(r"(paris |puteaux |courbevoie )?la defense(?! (nationale|des armees|du territoire))", "ldf", ft)
    for rx, why in DEAL:
        if re.search(rx, fb_deal) or re.search(rx, ft_deal):
            if why == "defence/nuclear" and len(re.findall(rx, fb_deal)) < 2 and not re.search(rx, ft_deal):
                continue
            return 0, [], [why], True
    en_posting = len(EN_WORDS.findall(fb)) > 1.5 * max(1, len(FR_WORDS.findall(fb)))
    little = FR_LITTLE.search(fb) or FR_LITTLE.search(ft)
    if lang_gate and not little and (FR_NEED.search(fb) or FR_NEED.search(ft)):
        return 0, [], ["French above basic required"], True
    fr_hands_on = False
    if lang_gate and not (en_posting or little or EN_TEAM.search(fb) or EN_TEAM.search(ft)):
        if not HANDS_ON.search(ft):
            return 0, [], ["French-language job, no English signal"], True
        fr_hands_on = True
    hours = [int(h) for h in HOURS.findall(fb + " " + ft)]
    pt = PART_TIME.search(ft) or PART_TIME.search(fb) or (hours and min(hours) <= MAX_HOURS)
    # candidate 2026-11-27: full-time is fine for hands-on jobs (0 permit hours used, permit ends Feb 2027)
    ft_ok = bool(HANDS_ON.search(ft))
    if hours and min(hours) > MAX_HOURS and not ft_ok:
        return 0, [], [f"{min(hours)} h/week"], True
    full = not pt and FULL_TIME.search(fb + " " + ft)
    if full and not ft_ok:
        return 0, [], ["full-time"], True
    s, hits, flags = 40, [], []
    if full:
        flags.append("full-time (hands-on)")
    elif pt:
        s += 15
        hits.append("part-time" + (f" {min(hours)}h" if hours else ""))
    else:
        s -= NO_PT_PENALTY
        flags.append("hours unknown")
    if en_posting:
        s += 15
        hits.append("posting in English")
    for rx, w, lab in POS:
        if re.search(rx, fb) or re.search(rx, ft):
            s += w
            hits.append(lab)
    if fr_hands_on:
        s -= FR_HANDS_ON_PENALTY
        flags.append("French posting (hands-on)")
    if TITLE_OK.search(ft):
        s += 5
        hits.append("suited role")
    for rx, w, lab in PEN:
        if re.search(rx, fb):
            s -= w
            flags.append(lab)
    return max(0, min(100, s)), hits, flags, False


def decide(row, desc: str, lk, min_score: int):
    """Return (stage, score, hits, flags, reason)."""
    v = handled(row, lk)
    if v:
        return v
    t = row["title"] or ""
    why = config_gate("parttime", t, desc)
    if why:
        return "discarded", 0, "", "", "deal-breaker: " + why
    ft = fold(t)
    if TITLE_KILL.search(ft):
        return "discarded", None, "", "", "management/professional/internship title"
    s, hits, flags, dead = score(t, desc or t, row["location"] or "", lang_gate=bool(desc),
                                 radius_searched=("portal" in row.keys() and row["portal"] == "linkedin"))
    if dead:
        return "discarded", 0, "", ",".join(flags), "deal-breaker: " + (flags[0] if flags else "?")
    flag_txt = ",".join(flags + ([] if desc else ["title-only"]))
    if not desc:
        flag_txt = ",".join(filter(None, [flag_txt, "language unchecked"]))
    if s < (min_score if desc else min_score - TITLE_ONLY_SLACK):
        return "discarded", s, ",".join(hits), flag_txt, f"low fit {s}"
    return "fit", s, ",".join(hits), flag_txt, ""
