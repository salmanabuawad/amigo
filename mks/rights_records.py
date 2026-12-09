"""Amigo's structured rights records (mks/data/rights/*.json): the verified facts of each right — who, what, how much,
for how long, documents, how and where to apply, official links — each proven by a quote from an official page
(deploy/tools/verify_records.py). The answer pipeline uses them for known rights and deterministic facts; the
retrieved passages add explanation and context.

Also: the 15-domain overview (from the rights-domain registry, not from a similarity search), the clarification
questions asked before an eligibility answer, and the knowledge version that keys the answer cache.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from pathlib import Path

DIR = Path(__file__).resolve().parent / "data" / "rights"
VERIFICATION = DIR / "_verification.json"      # written by deploy/tools/verify_records.py, shipped with the records
_lock = threading.Lock()
_state: dict = {"stamp": None, "records": [], "version": "", "idf": {}}


# ------------------------------------------------------------------------------------------------ loading
def _stamp() -> tuple:
    return tuple(sorted((f.name, f.stat().st_mtime_ns) for f in DIR.glob("*.json")))      # incl. the verification


def he_norm(text: str) -> str:
    """Hebrew spelling variants written alike: abbreviation marks dropped (יע"ל → יעל, צה"ל → צהל) and the full
    spelling's doubled letters single (ייעוץ → יעוץ, קוורה → קורה)."""
    t = re.sub(r"(?<=[\u05d0-\u05ea])[\"'\u05f3\u05f4׳״](?=[\u05d0-\u05ea])", "", text or "")
    return re.sub(r"([יו])\1", r"\1", t)


def _words(text: str) -> list[str]:
    """Search terms: content words, with their light Hebrew stems (הנחה/הנחת/הנחות → הנח; לעולים → עול)."""
    from .retrieval import _HE_STOP, _STOP, he_roots
    out = []
    for w in re.findall(r"\w+", he_norm(text).lower()):
        if len(w) > 1 and w not in _STOP and w not in _HE_STOP and not w.isdigit():
            out += [x for x in he_roots(w) if len(x) > 1]
            if len(w) >= 4 and w[0] in "מבלהושכ" and re.match(r"[\u05d0-\u05ea]", w):
                out += [x for x in he_roots(w[1:]) if len(x) > 2]       # "ממכס" → "מכס", "בארנונה" → "ארנונה"
            out += _SYNONYMS.get(w, []) + _SYNONYMS.get(w[1:], [])   # with or without a prefix letter
    return out


# words residents use for the records' terms (both directions are listed where they differ)
_SYNONYMS = {"קצבה": ["גמל"], "קצבת": ["גמל"], "גמלה": ["קצב"], "גמלת": ["קצב"], "זקנה": ["ותיק", "אזרח"],
             "פנסיה": ["פרישה"], "קופח": ["קופת", "חולים"], "מכס": ["יבוא"], "יבוא": ["מכס"],
             "אולפן": ["עברית"], "חדש": [], "שכירות": ["דירה", "שכר"], "תואר": ["השכלה"]}
_RETURNING = re.compile(r"תושב(ים)? חוזר|תושב(ת|ות) חוזר|toshav|tochav|тошав|returning resident|r[ée]sident de retour|"
                        r"residente (que regresa|retornante)|возвращающ|возвращенц|second time|deuxième fois|segunda vez|"
                        r"בשנית|повторно", re.I)


# field weights: the right's name says what it is; its description and conditions next; procedure details last
_FIELDS = (("name_he", 3.0), ("description_he", 1.5), ("authority_he", 0.8), ("documents_he", 0.6),
           ("procedure_he", 0.6), ("contact_he", 0.5))
_VARIANT_FIELDS = (("group_he", 1.2), ("eligibility_he", 1.0), ("benefit_he", 1.0), ("duration_he", 0.8))


def _weighted_terms(r: dict) -> dict[str, float]:
    terms: dict[str, float] = {}

    def add(text, w):
        for t in _words(" ".join(text) if isinstance(text, list) else str(text or "")):
            terms[t] = max(terms.get(t, 0.0), w)
    for k, w in _FIELDS:
        add(r.get(k), w)
    for v in r.get("variants") or []:
        for k, w in _VARIANT_FIELDS:
            add(v.get(k), w)
    for ln in r.get("links") or []:
        add(ln.get("label_he"), 0.5)
    return terms


def records() -> list[dict]:
    """The records (reloaded when a file changes). Records the verifier rejected are left out."""
    stamp = _stamp()
    if _state["stamp"] == stamp:
        return _state["records"]
    with _lock:
        if _state["stamp"] == stamp:
            return _state["records"]
        recs, raw = [], b""
        rejected: set[str] = set()
        try:
            verification_bytes = VERIFICATION.read_bytes()
            raw += verification_bytes                      # the verification result is part of the records' version
            rep = json.loads(verification_bytes.decode("utf-8"))
            rejected = {k for k, v in rep.items() if not v.get("ok")}
        except Exception:  # noqa: BLE001 - no report yet: the files are trusted as shipped (verified in CI/QA)
            pass
        for f in sorted(DIR.glob("[0-9]*.json")):
            b = f.read_bytes()
            raw += b
            for r in json.loads(b.decode("utf-8")):
                if r.get("id") not in rejected:
                    r["_terms"] = _weighted_terms(r)
                    recs.append(r)
        n = max(1, len(recs))
        df: dict[str, int] = {}
        for r in recs:
            for w in r["_terms"]:
                df[w] = df.get(w, 0) + 1
        _state.update(stamp=stamp, records=recs, version=hashlib.sha256(raw).hexdigest()[:12],
                      idf={w: math.log(1 + n / c) for w, c in df.items()})
        return recs


def version() -> str:
    records()
    return _state["version"]


def by_id(rid: str) -> dict | None:
    return next((r for r in records() if r.get("id") == rid), None)


# subtopics inside a domain (external QA d11-02: an exemption-period question answered from the vehicle record):
# (the record's own words in its name, the resident's words in six languages)
SUBTOPICS = {
    "vehicle": (r"רכב|מכונית|אופנוע", r"רכב|מכונית|אופנוע|\bcar\b|vehicle|motorcycle|voiture|véhicule|moto\b|coche|auto\b|"
                                         r"vehículo|машин|автомоб|мотоцикл|መኪና"),
    "household": (r"חפצי בית|ריהוט|מכשירי חשמל|מטען|משלוח", r"חפצי|ריהוט|מכשיר|משלוח|מטען|household|belongings|furniture|"
                  r"appliance|shipment|container|affaires|meubles|électroménager|envoi|cosas|muebles|enseres|envío|"
                  r"вещ|мебел|техник|контейнер|посылк|ዕቃ"),
    "mortgage": (r"משכנתא", r"משכנתא|mortgage|prêt immobilier|hypoth|hipoteca|ипотек"),
    "public_housing": (r"דיור ציבורי", r"דיור ציבורי|עמידר|public housing|logement social|vivienda pública|социальн\w* жиль"),
    "purchase": (r"מס רכישה", r"רכישה|לקנות|קונ(ה|ים)|purchase|buy|achat|acheter|compra|comprar|покупк|купи"),
    "voucher": (r"שובר|פרטי", r"שובר|וואוצ|פרטי|voucher|private|privé|privado|ваучер|частн"),
    # a right's rule for going abroad (the basket while travelling) answers only a question about going abroad
    # (rights suite 2026-12-09: "how many months is the basket paid?" got the travel-abroad procedure)
    "abroad": (r"יציאה לחו\"?ל|לחו\"?ל וחזרה", r"חו\"?ל|abroad|travel|leave (the )?(country|israel)|étranger|voyag|"
               r"extranjero|viaj|за границ|выезж|выезд|ውጭ አገር"),
}
SUBTOPIC_PENALTY, SUBTOPIC_BOOST = 0.45, 1.3
_PUBLIC_TOO = re.compile(r"ציבורי|ממשלתי|public|p[úu]blic|государствен|общественн", re.I)   # "privadas y públicas"
DEFAULT_SUBTOPICS = {"household"}      # what "customs exemption" means unless a car is named

MIN_COVER = 0.3        # the record must contain this share of the question's (rarity-weighted) words
MIN_SCORE = 8.0        # and match strongly enough (measured 2026-12-05: every right record ≥ 8.5; "capital of France" 1.4)
DOMAIN_BOOST = 1.35    # the registry's keywords named the record's domain
INCOME_TEST_PENALTY = 0.7   # an income-tested record, when the question does not mention income
MONEY_SHORT_BOOST = 1.3     # … and first when the resident says money is short (then both rights are given)
_MONEY_SHORT = re.compile(r"אין לי כסף|אין כסף|לא יכול(ה)? לשלם|קשה לי לשלם|מצב כלכלי|הכנסה נמוכה|אין לי הכנס|"
                          r"no money|can'?t (afford|pay)|cannot (afford|pay)|low income|no income|pas d'argent|pas les moyens|"
                          r"sin dinero|no puedo pagar|нет денег|не могу (за)?платить|низк\w* доход|ገንዘብ የለኝ", re.I)
_INCOME_Q = re.compile(r"הכנס|משכורת|שכר|מבחן|income|salary|earn|revenu|salaire|ingreso|salario|доход|зарплат|ገቢ|ደመወዝ", re.I)
CITY_BOOST = 1.2       # the question names Netanya and the record is the city's own


_ASPECT_WORDS: set[str] = set()


def _aspect_words() -> set[str]:
    return set(_words("כתובת הכתובת טלפון הטלפון מספר מספרים שעות שעה ימים יום קבלת קהל פתוח פתוחה איפה היכן מיקום "
                      "פקס מייל דואר אלקטרוני מתי עד מתי כמה זמן מסמכים המסמכים "
                      # everyday words of a request ("אין לי כסף לשלם ארנונה" matched the health-insurance exemption on
                      # "אין … לשלם", not arnona; owner 2026-12-09)
                      "אין כסף לשלם שלם "
                      # "the city" is Netanya, said in any question ("ראש העיר", "על העיר נתניה" matched the IDF-guidance
                      # record, one of the few with the word)
                      "העיר עיר"))


# an age of 60 or more, or "retired / pensioner", says the resident is (nearly) a senior citizen: the senior records
# answer ("à partir de 60 ans, une réduction de l'arnona" got no answer on the kiosk, owner 2026-12-09)
_SENIOR = re.compile(r"(?:בן|בת|גיל|בגיל|age[d]?|âge|edad|возраст\w*)\s*(?:של\s*)?(?:6\d|[7-9]\d|1[01]\d)\b|"
                     r"\b(?:6\d|[7-9]\d)\s*(?:ans|years?|años|лет|года|год|ዓመት|שנה|שנים)|"
                     r"פנסיונר|גמלאי|קצבת זקנה|pension(?:er|ers|ner|nés?)?\b|retire[ed]|retrait[ée]|jubilad|пенси|пожил|ጡረ",
                     re.I)


def find(query: str, domains: list[str], k: int = 2, city_named: bool = False) -> list[dict]:
    """The records a question is about, searched over every record (name, description, conditions, benefit,
    documents…), each word weighted by how rare it is among the records. The rights domains the registry's
    keywords found are a boost, not a filter; a record must cover a fair share of the question's words, so a
    question about something else gets none."""
    if _SENIOR.search(query):
        query = f"{query} אזרח ותיק"
    recs = records()
    idf = _state["idf"]
    if not _ASPECT_WORDS:
        _ASPECT_WORDS.update(_aspect_words())
    returning = bool(_RETURNING.search(query))
    # words that say what kind of fact is wanted (address, phone, days, hours, documents…) do not say which right:
    # "the Klita department's address" is not about the "first steps" record's address registration
    qw = set(_words(query)) - _ASPECT_WORDS
    known = [w for w in qw if w in idf]
    top_idf = max(idf.values()) if idf else 1.0
    # a Hebrew word no record has ("מזג", "אוויר") is part of the question too: it counts against the coverage
    # (other scripts do not: the question's Hebrew translation stands for them)
    unknown_he = [w for w in qw if w not in idf and re.match(r"[\u0590-\u05FF]", w) and len(w) > 2]
    total = sum(idf[w] for w in known) + top_idf * len(unknown_he) / 2
    if not total:
        return []
    distinctive = math.log(1 + len(recs) / max(1, 0.2 * len(recs)))   # a word in at most a fifth of the records
    scored = []
    qn = he_norm(query)
    for r in recs:
        terms = r["_terms"]
        hit = [w for w in known if w in terms]
        alias = any(he_norm(a) in qn for a in r.get("aliases_he") or [])
        if not alias and not any(idf[w] >= distinctive for w in hit):   # "נתניה", "עולים" alone say nothing
            continue
        cover = sum(idf[w] for w in hit) / total
        score = sum(idf[w] * terms[w] for w in hit)
        if str(r.get("domain")) in domains:
            score *= DOMAIN_BOOST
            cover *= DOMAIN_BOOST
        if city_named and str(r.get("geography", "")).endswith("netanya"):
            score *= CITY_BOOST
        # a record for returning residents answers an oleh's question only when the question says so
        if _for_returning(r) and not returning:           # returning residents' right: not for an oleh's question
            continue
        # a right about one subtopic (vehicles, mortgage…) answers a question that names it, not a general one
        for key, (rec_pat, q_pat) in SUBTOPICS.items():
            if re.search(rec_pat, r.get("name_he") or ""):
                if key == "voucher" and _PUBLIC_TOO.search(query):
                    continue                  # "private and public schools": not only the private-school voucher
                if re.search(q_pat, query, re.I):
                    score *= SUBTOPIC_BOOST
                elif key not in DEFAULT_SUBTOPICS:     # the general right of its domain is not penalized
                    score *= SUBTOPIC_PENALTY
        # a name residents use for this office or right ("אגף הקליטה"): the question is about this record
        if any(he_norm(a) in qn for a in r.get("aliases_he") or []):
            score, cover = max(score, MIN_SCORE) * 3, max(cover, 1.0)
        if cover >= MIN_COVER and score >= MIN_SCORE:
            scored.append((score, cover, r))
    if not city_named:
        # the granting office's own rule wins (owner): when a national record of the same domain also matches, the
        # city's record is preferred as if the question named Netanya (2026-12-08: a returning resident's arnona
        # question got the national guide's 90% first, not Netanya's 81%)
        city = lambda r: str(r.get("geography", "")).endswith("netanya")   # noqa: E731
        national = {str(r.get("domain")) for _, _, r in scored if not city(r)}
        scored = [(sc * CITY_BOOST if city(r) and str(r.get("domain")) in national else sc, cv, r)
                  for sc, cv, r in scored]
    # an income-tested benefit leads only when the question is about income (2026-12-08: "what arnona discount for my
    # 120 m²?" was answered with the income-test table's 90% as if everyone got it): when a record of the same domain
    # that is not income-tested also matched, it comes first
    if not _INCOME_Q.search(query) and not _MONEY_SHORT.search(query):
        tested = lambda r: bool(re.search(r"מבחן הכנסה|הכנסה חודשית", " ".join(   # noqa: E731
            [str(r.get("name_he") or "")] + [str(e) for v in r.get("variants") or [] for e in v.get("eligibility_he") or []])))
        plain = {str(r.get("domain")) for _, _, r in scored if not tested(r)}
        scored = [(sc * INCOME_TEST_PENALTY if tested(r) and str(r.get("domain")) in plain else sc, cv, r)
                  for sc, cv, r in scored]
    if _MONEY_SHORT.search(query):
        tested_r = lambda r: bool(re.search(r"מבחן הכנסה|הכנסה חודשית", " ".join(   # noqa: E731
            [str(r.get("name_he") or "")] + [str(e) for v in r.get("variants") or [] for e in v.get("eligibility_he") or []])))
        plain_domains = {str(r.get("domain")) for _, _, r in scored if not tested_r(r)}   # the question's subject
        scored = [(sc * MONEY_SHORT_BOOST if tested_r(r) and str(r.get("domain")) in plain_domains else sc, cv, r)
                  for sc, cv, r in scored]
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return []
    scored = _netanya_rules(scored)
    top = scored[0][0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    # how sure the search is: the share of the question the record covers, and its lead over the next record
    return [{**r, "_cover": round(cv, 3), "_lead": round(sc / second, 2) if second else 99.0} if i == 0 else r
            for i, (sc, cv, r) in enumerate(scored) if sc >= 0.6 * top][:k]


def _netanya_rules(scored: list[tuple]) -> list[tuple]:
    """Netanya's numbers only (owner 2026-12-08: "stick to Netanya numbers"): a national record whose resolved conflict
    says the city's own record applies to Netanya residents (arnona: the national "up to 90%" → Netanya's 81%) is
    replaced by that record, in its place; never both."""
    have = {r["id"] for _, _, r in scored}
    out = []
    for sc, cv, r in scored:
        if not str(r.get("geography", "")).endswith("netanya"):
            own = [x for c in r.get("conflicts") or [] if c.get("resolved")
                   for x in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+", str(c.get("resolution_he") or ""))
                   if (rec := by_id(x)) and str(rec.get("geography", "")).endswith("netanya")]
            if own:
                if own[0] not in have:
                    have.add(own[0])
                    out.append((sc, cv, by_id(own[0])))
                continue
        out.append((sc, cv, r))
    return out


# ------------------------------------------------------------------------------------------------ for the model
def context(recs: list[dict], start: int = 1) -> str:
    """The records as numbered reference data for the model (Hebrew, as verified). The first record — the right
    asked about — in full; the others in brief (name, description, benefit), to fit the model's context."""
    out = []
    for i, r in enumerate(recs, start):
        if i > start:
            brief = [f"<<<[{i}] {r.get('name_he')} ({r.get('source_authority') or ''})", r.get("description_he") or ""]
            for v in (r.get("variants") or [])[:2]:
                if v.get("benefit_he"):
                    brief.append(f"{v.get('group_he') or ''}: {v['benefit_he']}")
            if r.get("contact_he"):
                brief.append(f"contact: {r['contact_he']}")
            out.append(_days("\n".join(x for x in brief if x)) + "\n>>>")
            continue
        lines = [f"<<<[{i}] {r.get('name_he')} ({r.get('source_authority') or r.get('authority_he') or ''}; "
                 f"{'Netanya' if str(r.get('geography', '')).endswith('netanya') else 'national'})"]
        if r.get("description_he"):
            lines.append(r["description_he"])
        for v in r.get("variants") or []:
            seg = [f"group: {v.get('group_he')}" if v.get("group_he") else ""]
            if v.get("eligibility_he"):
                seg.append("eligible if: " + "; ".join(v["eligibility_he"]))
            if v.get("exclusions_he"):
                seg.append("not eligible: " + "; ".join(v["exclusions_he"]))
            if v.get("benefit_he"):
                seg.append(f"benefit: {v['benefit_he']}")
            if v.get("duration_he"):
                seg.append(f"duration: {v['duration_he']}")
            if v.get("applicable_dates_he"):
                seg.append(f"applies: {v['applicable_dates_he']}")
            lines.append(" | ".join(s for s in seg if s))
        for note in r.get("_applies") or []:
            lines.append(f"APPLIES TO THIS RESIDENT (their stated situation) — state it: {note}")
        if r.get("_exclusion"):
            lines.append("EXCLUSION THAT APPLIES TO THIS RESIDENT (they said so): the official condition is "
                         f"'{r['_exclusion']}' — tell them plainly, first, that by this condition the right is not given "
                         "in their situation; do not ask about it")
        if r.get("documents_he"):
            lines.append("REQUIRED DOCUMENTS: " + "; ".join(r["documents_he"]))
        if r.get("procedure_he"):
            lines.append("how to apply: " + " → ".join(r["procedure_he"]))
        if r.get("authority_he"):
            lines.append(f"responsible: {r['authority_he']}")
        if r.get("contact_he"):
            lines.append(f"contact: {r['contact_he']}")
        if r.get("apply_url"):
            lines.append("an online application form exists (its link is shown with the sources)")
        if "רשות האוכלוסין" in " ".join(lines):
            # residents call it by its ministry ("МВД", "Ministerio del Interior"); the model must know they are one
            lines.append("term: רשות האוכלוסין = the Population and Immigration Authority, the office of the Ministry of "
                         "the Interior (משרד הפנים, МВД, Ministerio del Interior, ministère de l'Intérieur) that issues ID "
                         "cards — a question about the Ministry of the Interior's office is about this office")
        for c in r.get("conflicts") or []:
            if c.get("resolved"):
                continue          # the record holds the resolved value; the note names rejected values (*2310)
            else:
                lines.append(f"UNRESOLVED: official sources differ ({'; '.join(c.get('values') or [])}); "
                             f"say so and tell the resident to verify with: {c.get('verify_with_he') or 'the responsible office'}")
        out.append(_days("\n".join(lines)) + "\n>>>")
    return "\n\n".join(out)


def _days(text: str) -> str:
    from .llm import _days as days
    return days(text)


def fallback_text(recs: list[dict]) -> str:
    """Without the model: the right's verified record itself (Hebrew), plainly."""
    return context(recs[:1]).replace("<<<", "").replace(">>>", "").strip()


def _unresolved(conflicts) -> list:
    return [c for c in conflicts or [] if not c.get("resolved")]


def text_for_grounding(recs: list[dict]) -> str:
    """Every fact of the records (the answer's numbers are checked against it)."""
    # resolved conflicts are left out: their notes quote the rejected values, which must never be "grounded"
    return "\n".join(json.dumps({k: (_unresolved(v) if k == "conflicts" else v) for k, v in r.items()
                                 if not k.startswith("_") and k != "evidence"},
                                ensure_ascii=False) for r in recs)


_links: dict = {"stamp": None, "ok": {}}


def link_ok(url: str | None) -> bool:
    """Only an address the link check confirmed works (deploy/tools/validate_links.py → _links.json) is cited."""
    if not url:
        return False
    f = DIR / "_links.json"
    try:
        stamp = f.stat().st_mtime_ns
        if _links["stamp"] != stamp:
            _links.update(stamp=stamp, ok=json.loads(f.read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001 - no link check shipped: cite nothing rather than an unchecked address
        return False
    return bool(_links["ok"].get(url))


def sources(recs: list[dict], start: int = 1) -> list[dict]:
    """Source entries for the answer: the official information page, and the application form when there is one —
    only addresses that are on an official page and that the link check confirmed."""
    out = []
    for i, r in enumerate(recs, start):
        info = r.get("info_url") if link_ok(r.get("info_url")) else None
        out.append({"n": i, "title": r.get("name_he"), "url": info, "kind": "info",
                    "authority": r.get("source_authority") or r.get("authority_he"), "authority_level": None,
                    "effective_date": r.get("last_verified"), "excerpt": r.get("description_he") or "",
                    "under_review": any(not c.get("resolved") for c in r.get("conflicts") or []),
                    "source_id": None, "document_id": None, "category": f"domain:{r.get('domain')}",
                    "record_id": r.get("id"), "apply_url": r.get("apply_url") if link_ok(r.get("apply_url")) else None})
    return out


def unresolved(recs: list[dict]) -> bool:
    return any(not c.get("resolved") for r in recs for c in r.get("conflicts") or [])


# ------------------------------------------------------------------------------------------------ resident texts
OVERVIEW_INTRO = {
    "he": "כעולים חדשים יש לכם זכויות ב-15 תחומים:",
    "en": "As new immigrants you have rights in 15 areas:",
    "fr": "En tant que nouveaux immigrants, vous avez des droits dans 15 domaines :",
    "es": "Como nuevos inmigrantes, tienen derechos en 15 áreas:",
    "ru": "У новых репатриантов есть права в 15 областях:",
    "am": "እንደ አዲስ ስደተኞች በ15 ዘርፎች መብቶች አሉዎት፦",
}
OVERVIEW_OUTRO = {
    "he": "על איזה תחום תרצו לשמוע? אפשר לומר את המספר או את שם התחום.",
    "en": "Which area would you like to hear about? You can say its number or its name.",
    "fr": "Quel domaine vous intéresse ? Vous pouvez dire son numéro ou son nom.",
    "es": "¿Sobre qué área quiere saber más? Puede decir su número o su nombre.",
    "ru": "О какой области рассказать подробнее? Можно назвать её номер или название.",
    "am": "ስለ የትኛው ዘርፍ መስማት ይፈልጋሉ? ቁጥሩን ወይም ስሙን መናገር ይችላሉ።",
}
OVERVIEW_TITLE = {"he": "תחומי הזכויות של עולים חדשים", "en": "Rights areas for new immigrants",
                  "fr": "Domaines de droits des nouveaux immigrants", "es": "Áreas de derechos de los nuevos inmigrantes",
                  "ru": "Области прав новых репатриантов", "am": "የአዲስ ስደተኞች የመብት ዘርፎች"}


def domain_labels(db, lang: str) -> list[tuple[str, str]]:
    """[(domain id, its name in the language)] in the registry's order — staff-approved translations, English when a
    language has none yet, Hebrew last."""
    from sqlalchemy import select

    from . import rights as R
    tr = R._tr_map(db, lang) if lang != "he" else {}
    tr_en = R._tr_map(db, "en") if lang not in ("he", "en") else {}
    out = []
    for d in db.scalars(select(R.RightsDomain).where(R.RightsDomain.enabled.is_(True)).order_by(R.RightsDomain.position)):
        h = R.src_hash(d.name_he)
        t = tr.get(h)
        if t is None or t.status != "approved":
            t = tr_en.get(h)
        out.append((d.id, t.text if t is not None and t.status == "approved" else d.name_he))
    return out


AMBIGUOUS_INTRO = {
    "he": "אשמח לעזור. כדי לתת תשובה מדויקת, על איזה תחום מדובר?",
    "en": "I'd be glad to help. To give you an accurate answer, which area is it about?",
    "fr": "Avec plaisir. Pour vous répondre précisément, de quel domaine s'agit-il ?",
    "es": "Con gusto le ayudo. Para darle una respuesta precisa, ¿de qué área se trata?",
    "ru": "С удовольствием помогу. Чтобы ответить точно, о какой области идёт речь?",
    "am": "ለመርዳት ደስተኛ ነኝ። ትክክለኛ መልስ ለመስጠት፣ ስለ የትኛው ዘርፍ ነው?",
}


def overview(db, lang: str, ambiguous: bool = False) -> str:
    labels = domain_labels(db, lang)
    items = "\n".join(f"{i}. {name}" for i, (_, name) in enumerate(labels, 1))
    if ambiguous:
        return f"{AMBIGUOUS_INTRO.get(lang, AMBIGUOUS_INTRO['en'])}\n{items}"
    intro = OVERVIEW_INTRO.get(lang, OVERVIEW_INTRO["en"]).replace("15", str(len(labels)))
    return f"{intro}\n{items}\n{OVERVIEW_OUTRO.get(lang, OVERVIEW_OUTRO['en'])}"


CLARIFY = {
    "aliyah_date": {"he": "מתי עליתם לישראל (חודש ושנה)?", "en": "When did you immigrate to Israel (month and year)?",
                    "fr": "Quand avez-vous fait votre alyah (mois et année) ?", "es": "¿Cuándo inmigró a Israel (mes y año)?",
                    "ru": "Когда вы репатриировались (месяц и год)?", "am": "ወደ እስራኤል መቼ ተሰደዱ (ወርና ዓመት)?"},
    "age_group": {"he": "באיזו קבוצת גיל אתם (למשל מתחת ל-18, 18–67, מעל גיל הפרישה)?",
                  "en": "What is your age group (for example under 18, 18–67, or above retirement age)?",
                  "fr": "Quelle est votre tranche d'âge (par exemple moins de 18 ans, 18–67 ans, au-delà de l'âge de la retraite) ?",
                  "es": "¿En qué grupo de edad está (por ejemplo, menor de 18, 18–67, o mayor de la edad de jubilación)?",
                  "ru": "К какой возрастной группе вы относитесь (например, до 18, 18–67, старше пенсионного возраста)?",
                  "am": "የዕድሜ ክልልዎ የትኛው ነው (ለምሳሌ ከ18 በታች፣ 18–67፣ ከጡረታ ዕድሜ በላይ)?"},
    "housing_status": {"he": "אתם שוכרים דירה או גרים בדירה בבעלותכם?", "en": "Are you renting, or do you own your home?",
                       "fr": "Êtes-vous locataire ou propriétaire de votre logement ?", "es": "¿Alquila o es propietario de su vivienda?",
                       "ru": "Вы снимаете жильё или живёте в собственной квартире?", "am": "ቤት ተከራይተዋል ወይስ የራስዎ ቤት ነው?"},
    "children": {"he": "יש לכם ילדים? אם כן, בני כמה?", "en": "Do you have children? If so, how old are they?",
                 "fr": "Avez-vous des enfants ? Si oui, quel âge ont-ils ?", "es": "¿Tiene hijos? Si es así, ¿qué edad tienen?",
                 "ru": "Есть ли у вас дети? Если да, сколько им лет?", "am": "ልጆች አሉዎት? ካሉ ዕድሜያቸው ስንት ነው?"},
    "employment_status": {"he": "אתם עובדים כרגע, מחפשים עבודה, או עצמאים?", "en": "Are you currently employed, looking for work, or self-employed?",
                          "fr": "Travaillez-vous actuellement, cherchez-vous un emploi, ou êtes-vous indépendant ?",
                          "es": "¿Trabaja actualmente, busca empleo o es autónomo?",
                          "ru": "Вы сейчас работаете, ищете работу или работаете как самозанятый?",
                          "am": "አሁን ተቀጥረው ይሰራሉ፣ ሥራ እየፈለጉ ነው ወይስ የራስዎ ሥራ አለዎት?"},
    "family_status": {"he": "מה המצב המשפחתי שלכם (יחיד/ה, זוג, הורה יחיד)?", "en": "What is your family situation (single, couple, single parent)?",
                      "fr": "Quelle est votre situation familiale (seul, en couple, parent isolé) ?",
                      "es": "¿Cuál es su situación familiar (soltero, en pareja, padre o madre solo)?",
                      "ru": "Какое у вас семейное положение (один/одна, пара, родитель-одиночка)?",
                      "am": "የቤተሰብ ሁኔታዎ ምንድን ነው (ብቻዎን፣ ባለትዳር፣ ብቸኛ ወላጅ)?"},
    "apartment_size": {"he": "מה שטח הדירה במטרים רבועים?", "en": "What is the size of your apartment in square meters?",
                       "fr": "Quelle est la surface de votre logement en mètres carrés ?", "es": "¿Cuántos metros cuadrados tiene su vivienda?",
                       "ru": "Какова площадь вашей квартиры в квадратных метрах?", "am": "የቤትዎ ስፋት ስንት ካሬ ሜትር ነው?"},
    "military_status": {"he": "אתם לפני גיוס, בשירות, או אחרי השירות?", "en": "Are you before enlistment, serving now, or after your service?",
                        "fr": "Êtes-vous avant l'incorporation, en service, ou après votre service ?",
                        "es": "¿Está antes del alistamiento, sirviendo ahora o después del servicio?",
                        "ru": "Вы до призыва, сейчас служите или уже после службы?", "am": "ከምልመላ በፊት፣ በአገልግሎት ላይ፣ ወይስ ከአገልግሎት በኋላ ነዎት?"},
    "student_status": {"he": "אתם לומדים או מתכננים ללמוד במוסד להשכלה גבוהה?", "en": "Are you studying, or planning to study, at a higher-education institution?",
                       "fr": "Étudiez-vous, ou prévoyez-vous d'étudier, dans un établissement d'enseignement supérieur ?",
                       "es": "¿Estudia o piensa estudiar en una institución de educación superior?",
                       "ru": "Вы учитесь или планируете учиться в высшем учебном заведении?", "am": "በከፍተኛ ትምህርት ተቋም እየተማሩ ነው ወይስ ለመማር አቅደዋል?"},
    "health_status": {"he": "האם יש מצב רפואי או נכות שרלוונטיים לשאלה?", "en": "Is there a medical condition or disability relevant to your question?",
                      "fr": "Y a-t-il un problème de santé ou un handicap lié à votre question ?",
                      "es": "¿Hay alguna condición médica o discapacidad relevante para su pregunta?",
                      "ru": "Есть ли заболевание или инвалидность, важные для вашего вопроса?", "am": "ለጥያቄዎ የሚመለከት የጤና ሁኔታ ወይም አካል ጉዳት አለ?"},
}

# what the resident already told (in the question or earlier in the conversation): no need to ask again
_KNOWN = {
    "aliyah_date": r"(19|20)\d\d|עלי(תי|נו)|עליתי|immigrat|arriv|made aliyah|olé|alyah|llegu|inmigr|репатриир|приехал|ተሰደድ|መጣሁ|\b\d+\s*(months?|חודשים|mois|meses|месяц)",
    "age_group": r"\b(בן|בת|aged?|âgée?|tengo)\s*\d+|\b\d+\s*(years? old|ans|años|лет|שנים)|פנסיונ|pension|retrait|jubil|пенси|ጡረ",
    "housing_status": r"שוכר|שכירות|שכר דירה|בבעלות|דיור ציבורי|דירה משלי|public housing|logement social|vivienda pública|"
                      r"социальн\w* жиль|rent|loyer|alquiler|аренд|съём|съем|own (a|my)|locataire|propriétaire|alquil|propietari|снима|аренд|собствен|ተከራ",
    "children": r"ילד|children|kids?|enfants?|hijos?|дет|ребён|ልጅ",
    "employment_status": r"הכנסה|הכנסות|income|revenu|ingreso|доход|ገቢ የለኝ|עובד|מובטל|עצמאי|employ|work|job|travail|emploi|trabaj|empleo|работ|ሥራ|ስራ",
    "family_status": r"נשוי|נשואה|רווק|גרוש|אלמנ|הורה יחיד|חד[- ]?הורי|אם יחידנית|אב יחידני|married|single|divorc|widow|"
                     r"marié|célibataire|parent isolé|mère seule|casad|solter|viud|madre sola|padre solo|женат|замуж|одинок|"
                     r"мать-одиночка|отец-одиночка|ያገባ|ያላገባ|ነጠላ|ባለትዳር|ብቸኛ ወላጅ",
    "apartment_size": r"\d+\s*(מ\"?ר|מטר|m2|m²|sqm|square|mètres|metros|кв|ካሬ)",
    "military_status": r"חייל|גיוס|שירות|soldier|army|idf|armée|soldado|ejército|солдат|арми|ወታደ",
    "student_status": r"סטודנט|לומד|ללמוד|לימודי|תואר|אוניברסיט|מכללה|student|studies|study|degree|universit|college|"
                      r"étudiant|études|diplôme|licence|estudiant|estudi|carrera|título|студент|учёб|учеб|вуз|диплом|ተማሪ|ዲግሪ|ዩኒቨርሲቲ",
    "health_status": r"נכות|חול|disab|sick|handicap|malad|discapacid|enferm|инвалид|болез|አካል ጉዳ",
}


def known_facts(texts: list[str]) -> set[str]:
    joined = " ".join(texts)
    return {k for k, pat in _KNOWN.items() if re.search(pat, joined, re.I)}


_EXCEPTION = r"הכנסה נמוכה|קצבאות? קיום|הבטחת הכנסה"
_ORIGIN = r"אתיופיה|מתימן|תימן|בני מנשה|חבר העמים|מזרח אירופה|ארצות הברית|ארה\"ב|מצרפת|מבריטניה|מאנגליה|מקנדה|מארגנטינה|מרוסיה|מאוקראינה"
_ORIGIN_SAID = (r"אתיופ|תימן|מנשה|ethiop|[ée]thiop|etiop|эфиоп|ኢትዮጵ|yemen|y[ée]men|йемен|menash|менаше|"
                r"ארצות הברית|ארה\"ב|אמריק|\bus\b|\busa\b|united states|america|[ée]tats-unis|estados unidos|сша|америк|አሜሪካ|"
                r"צרפת|france|francia|франц|בריטניה|אנגליה|\buk\b|britain|england|קנדה|canada|канад|ארגנטינה|argentin|"
                r"רוסיה|russia|росси|אוקראינה|ukrain|украин|"
                r"חבר העמים|ussr|cis\b|ex-urss|снг|советск")


# a rule for olim from particular countries applies to a resident from THAT country (the rule for Ethiopia, Yemen and
# Bnei Menashe is not an Argentinian's: external QA ind-16)
ORIGINS = {
    "ethiopia": (r"אתיופ", r"אתיופ|ethiop|[ée]thiop|etiop|эфиоп|ኢትዮጵ"),
    "yemen": (r"תימן", r"תימן|yemen|y[ée]men|йемен|የመን"),
    "bnei_menashe": (r"מנשה", r"מנשה|menash|менаше"),
    "cis": (r"חבר העמים|מזרח אירופה|רוסיה|אוקראינה", r"חבר העמים|רוסיה|אוקראינה|ussr|\bcis\b|ex-urss|снг|советск|росси|russia|"
            r"украин|ukrain|ucrania|бывш"),
    "usa": (r"ארצות הברית|ארה\"ב", r"ארצות הברית|ארה\"ב|אמריק|\busa?\b|united states|america|[ée]tats-unis|estados unidos|"
            r"сша|америк|አሜሪካ"),
    "france": (r"צרפת", r"צרפת|france|francia|франц|ፈረንሳይ"),
    "uk": (r"בריטניה|אנגליה", r"בריטניה|אנגליה|\buk\b|britain|england|angleterre|inglaterra|британ|англи"),
    "canada": (r"קנדה", r"קנדה|canada|canad[aá]|канад"),
    "argentina": (r"ארגנטינה", r"ארגנטינה|argentin|аргентин"),
}


def _origins_in(group: str) -> set[str]:
    return {k for k, (g, _) in ORIGINS.items() if re.search(g, group)}


def _origins_said(text: str) -> set[str]:
    return {k for k, (_, s) in ORIGINS.items() if re.search(s, text, re.I)}


def resident_group_variant(v: dict, told: list[str]) -> bool:
    """A variant for a special group or origin the resident said they belong to (their own rule)."""
    group = re.sub(r"\([^)]*\)|כולל[^,;]*", "", str(v.get("group_he") or ""))
    if any(re.search(pat, group) and mentions_group(told, key) for key, (pat, _) in SPECIAL_GROUPS.items()):
        return True
    return bool(_origins_in(group) & _origins_said(" ".join(told)))


def _exception_variant(v: dict, told: list[str]) -> bool:
    """A variant for a special group (soldiers, seniors, disability, students, single parents, low income) that the
    resident has not said they belong to."""
    # "(כולל מקבלי הבטחת הכנסה)" widens a general group; it does not make it a special one
    group = re.sub(r"\([^)]*\)|כולל[^,;]*", "", str(v.get("group_he") or ""))
    said = " ".join(told)
    for key, (rec_pat, _) in SPECIAL_GROUPS.items():
        if re.search(rec_pat, group) and not mentions_group(told, key):
            return True
    if _origins_in(group) and not (_origins_in(group) & _origins_said(said)):
        return True                     # a rule for olim from particular countries, for a resident who did not say so
    # "recipients of subsistence allowances and low-income people" is a special group; "an oleh with no or low
    # income" is the right's main rule (health-insurance and National Insurance exemptions)
    benefit_recipients = re.search(r"מקבל|נתמכ|קצבאות קיום|דמי קיום|הבטחת הכנסה", group)
    return (bool(re.search(_EXCEPTION, group) or benefit_recipients)
            and bool(benefit_recipients or not re.search(r"עול", group))
            and not re.search(r"הכנסה|קצב|קיום|נתמכ|income|revenu|ingreso|доход|ገቢ|subsist", said, re.I))


_ACTION_Q = re.compile(r"מה (לעשות|עושים|עליי לעשות|צריך לעשות|אפשר לעשות)|למי (לפנות|פונים)|what (should|do|can|must) (i|we) do|"
                       r"que (dois-je|devons-nous|faut-il) faire|que faire|qué (hago|debo hacer|tengo que hacer|puedo hacer)|"
                       r"что (делать|мне делать|нужно сделать|нам делать)|ምን (ላድርግ|ማድረግ|እናድርግ)", re.I)


def clarification(recs: list[dict], told: list[str], lang: str) -> str | None:
    """The one question that tells which of a right's eligibility variants applies to the resident, when they have
    not said it yet (only for the right asked about; never an identifying detail)."""
    have = known_facts(told)
    if told and _ACTION_Q.search(told[0]):
        return None                                   # "what should I do": the steps apply to every group
    if told:
        from .structured_answer import aspects
        if aspects(told[0]) & {"amount", "duration", "date", "documents", "procedure", "contact"}:
            return None                               # a specific fact was asked: the answer states it for every group
    # a question is asked only while it can still tell the GENERAL rules apart. Special-case variants (soldiers,
    # seniors, low income, …) are exceptions the answer states; asking the resident about them after a complete
    # answer is an unnecessary question (external QA d02-01, d02-02, d02-08). One general rule left (after the aliyah
    # date, the resident's stated situation, an exclusion) needs no question.
    if not recs:
        return None
    allv = recs[0].get("variants") or []
    if any(resident_group_variant(v, told) for v in allv):
        return None                                   # the resident said which group: their rule is known
    main = [v for v in allv if not _exception_variant(v, told)]
    if len(main) <= 1:
        return None
    if len({(str(v.get("benefit_he")), str(v.get("duration_he"))) for v in main}) <= 1:
        return None                                   # the rules do not differ in what the answer states
    # only a question about what the rules' groups differ by: "when did you immigrate" does not tell "no income" from
    # "receives subsistence payments" (external QA d08-09)
    groups = " ".join(str(v.get("group_he") or "") for v in main)
    for r in recs[:1]:
        for v in main:
            for key in v.get("clarify") or []:
                if key in CLARIFY and key not in have and re.search(_GROUP_DIM.get(key, r"$^"), groups):
                    return CLARIFY[key].get(lang, CLARIFY[key]["en"])
    return None


# the words in a rule's group name that show which of the resident's details the rules differ by
_GROUP_DIM = {
    "aliyah_date": r"עלו|עלה|(19|20)\d\d|מעמד|שנים מ|חודשים מ",
    "age_group": r"גיל|בני \d|מעל \d|מתחת ל|קטינ|ותיק|פנסי|פרישה",
    "housing_status": r"שוכר|שכירות|בעלות|דיור|דירה|בית",
    "children": r"ילד|הורים|הורה",
    "employment_status": r"עובד|מובטל|עצמאי|שכיר|הכנסה|מעסיק|עסק",
    "family_status": r"יחיד|זוג|משפחה|נשוי|הורה יחיד|חד[- ]הורי",
    "apartment_size": r"מ\"ר|מטר",
    "military_status": r"חייל|שירות|צבא|משוחרר|גיוס",
    "student_status": r"סטודנט|לומד|לימודים|תואר",
    "health_status": r"נכות|נכה|סיעוד|חול|רפואי",
}


# ------------------------------------------------------------------------------------------------ aliyah date
_MONTHS = {
    1: r"ינואר|january|jan\b|janvier|enero|январ|ጥር", 2: r"פברואר|february|feb\b|février|fevrier|febrero|феврал|የካቲት",
    3: r"מרץ|מרס|march|mars|marzo|март|መጋቢት", 4: r"אפריל|april|avril|abril|апрел|ሚያዝያ",
    5: r"מאי|\bmay\b|\bmai\b|mayo|ма[йя]|ግንቦት", 6: r"יוני|june|juin|junio|июн|ሰኔ",
    7: r"יולי|july|juillet|julio|июл|ሐምሌ", 8: r"אוגוסט|august|août|aout|agosto|август|ነሐሴ",
    9: r"ספטמבר|september|septembre|septiembre|сентябр|መስከረም", 10: r"אוקטובר|october|octobre|octubre|октябр|ጥቅምት",
    11: r"נובמבר|november|novembre|noviembre|ноябр|ኅዳር|ህዳር", 12: r"דצמבר|december|décembre|decembre|diciembre|декабр|ታኅሣሥ|ታህሳስ",
}
_AGO = re.compile(r"(?:לפני|before|ago|il y a|hace|назад|በፊት)\D{0,12}?(\d{1,2})\s*(חודש|months?|mois|mes|месяц|ወር|שנ|years?|ans?|año|год|лет|ዓመት)|"
                  r"(\d{1,2})\s*(חודש|months?|mois|mes|месяц|ወር|שנ|years?|ans?|año|год|лет|ዓመት)\w*\s*(ago|назад|በፊት)", re.I)
_ARRIVAL = re.compile(r"עלי(תי|נו|ת)|עלה|עלתה|immigrat|arriv|made aliyah|moved to israel|came to israel|aliyah in|"
                      r"alyah|arriv[ée]|llegu|lleg[óo]|inmigr|aliá|репатриир|приехал|переехал|ተሰደድ|መጣሁ|መጣን|መጥተናል|መጥቻለሁ|"
                      r"መጣች|መጣ |ገባሁ|ገባን|ገብተናል|ገብቻለሁ|ወደ እስራኤል", re.I)


_NUMBER_WORDS = [
    (r"שנתיים", "2 שנים"), (r"חודשיים", "2 חודשים"), (r"חצי שנה", "6 חודשים"), (r"לפני שנה", "לפני 1 שנים"),
    (r"לפני חודש\b", "לפני 1 חודשים"),
    (r"\b(a|one) (year|month)s? ago", r"1 \2 ago"), (r"\byear and a half ago", "18 month ago"),
    (r"\bгод назад", "1 год назад"), (r"\bмесяц назад", "1 месяц назад"), (r"полгода", "6 месяц"),
    (r"\bil y a un an\b", "il y a 1 an"), (r"\bhace un año\b", "hace 1 año"),
]
_DIGIT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six ": 6, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
                "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6,
                "שלוש": 3, "שלושה": 3, "ארבע": 4, "ארבעה": 4, "חמש": 5, "חמישה": 5, "שש": 6, "שישה": 6}


def _number_words(t: str) -> str:
    """"two years ago" / "לפני שנתיים" / "два года назад" → digits, for the aliyah-date reading."""
    for pat, rep in _NUMBER_WORDS:
        t = re.sub(pat, rep, t, flags=re.I)
    for w, n in _DIGIT_WORDS.items():
        t = re.sub(rf"(?<![\w-]){re.escape(w.strip())}(?=\s+(שנים|חודשים|years?|months?|ans|mois|años|meses|год|лет|месяц))",
                   str(n), t, flags=re.I)
    return t


_IN_IL = r"(?:בארץ|בישראל|in israel|in the country|en isra[eë]l|en israel|в израиле|в стране|በእስራኤል|በአገሪቱ)"
_YRS = r"(?:שנים|שנה|years?|ans|años|лет|года?|ዓመት|አመት)"
_LIVED = re.compile(
    rf"{_IN_IL}\s*(?:כבר|already|depuis|desde hace|уже)?\s*(\d{{1,2}})\s*{_YRS}|"
    rf"(\d{{1,2}})\s*{_YRS}\s*(?:כבר\s*)?{_IN_IL}|"
    rf"(?:lived|living|live|vivons|vivimos|vivo|живём|живем|живу|גרים|גר|גרה)\s*{_IN_IL}\s*(?:for|depuis|desde hace|уже|כבר)?\s*(\d{{1,2}})\s*{_YRS}",
    re.I)


def aliyah_date(texts: list[str]):
    """When the resident immigrated, as they said it (a date range: a month, or a whole year), or None. Only from a
    sentence about arriving / immigrating."""
    from datetime import date, timedelta
    today = date.today()
    for t in reversed(texts):
        lived = _LIVED.search(_number_words(t))
        if lived:                     # "we have lived in Israel for 11 years": immigrated about 11 years ago
            n = int(next(g for g in lived.groups() if g and g.isdigit()))
            d = today - timedelta(days=n * 365)
            return (d - timedelta(days=183), d + timedelta(days=183))
        if not _ARRIVAL.search(t):
            continue
        t = _number_words(t)
        m = _AGO.search(t)
        if m:
            n = int(m.group(1) or m.group(3))
            unit = (m.group(2) or m.group(4) or "").lower()
            days = n * 30 if re.match(r"חודש|month|mois|mes|месяц|ወር", unit) else n * 365
            d = today - timedelta(days=days)
            return (d - timedelta(days=31), d + timedelta(days=31))
        y = re.search(r"(19[89]\d|20[0-3]\d)", t)
        if not y:
            continue
        year = int(y.group(1))
        for mon, pat in _MONTHS.items():
            if re.search(pat, t, re.I):
                start = date(year, mon, 1)
                end = (date(year + (mon == 12), mon % 12 + 1, 1) - timedelta(days=1))
                return (start, end)
        return (date(year, 1, 1), date(year, 12, 31))
    return None


_D = r"(\d{1,2})[./](\d{1,2})[./](\d{4})"


def _bounds(v: dict):
    """A variant's aliyah-date window from its own words ("עלו עד 29.2.2024", "עלו החל מ-1.3.2024")."""
    from datetime import date
    text = " ".join(str(x) for x in [v.get("applicable_dates_he"), v.get("group_he"), *(v.get("eligibility_he") or [])] if x)
    lo = hi = None
    m = re.search(r"(?:עד|until|up to)\s*(?:תאריך\s*)?(?:ה-?)?" + _D, text)
    if m:
        hi = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.search(r"(?:החל\s*מ-?|מ-|מתאריך|from)\s*(?:ה-?)?" + _D, text)
    if m:
        lo = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return lo, hi


def for_aliyah_date(r: dict, when) -> dict:
    """The record with only the variants whose aliyah-date window the resident's date can fall in (a variant without
    a date window always stays; when the date fits several, all of them stay)."""
    a_lo, a_hi = when
    keep = []
    from .applicability import aliyah_window
    for v in r.get("variants") or []:
        lo, hi = aliyah_window(v)
        if (lo and a_hi < lo) or (hi and a_lo > hi):
            continue
        keep.append(v)
    if len(keep) == len(r.get("variants") or []):
        return r
    return {**r, "variants": keep, "_date_no_match": not keep}


# ------------------------------------------------------------------------------------------------ completeness
# whole words only: "час" is inside "частный" (private), "የት" begins "የትምህርት" (education), "ימים" ends "קיימים"
_CONTACT_Q = re.compile(r"(?<![א-ת])[הבלומשכ]{0,2}(טלפון|מספר(?! ה?(נפשות|ילדים|חודשים|שנים))|כתובת|איפה|שעות|ימים|מתי פתוח|"
                        r"קבלת קהל|פתוחים|פתוחה|דוא\W{0,2}ל|מייל|אימייל)|\b(e-?mail|courriel|correo)\b|почт\w*|ኢሜይል|"
                        r"\b(phone|number|address|where|hours|days|open|téléphone|adresse|horaires|jours|teléfono|"
                        r"dirección|horario|días|d[oó]nde|телефон\w*|адрес\w*|час(ы|ов|ам)?|дни|дней|где|находится|расположен\w*)\b|"
                        r"(?<!\w)où(?!\w)|se trouve|"
                        r"ስልክ|አድራሻ|ሰዓት|ቀናት|(?<![\u1200-\u137F])የት(?![\u1200-\u137F])", re.I)
_NUMS = re.compile(r"\d[\d,.:/\-]*\d|\d")


def _for_returning(r: dict) -> bool:
    """A record for returning residents: its name says so, or every eligibility variant is theirs."""
    groups = [str(v.get("group_he") or "") for v in r.get("variants") or []]
    # singular or plural ("תקופת המתנה … – תושבים חוזרים" was missed and answered an oleh's general health question)
    returning = re.compile(r"תושב(?:ים|ת|ות)? חוזר(?:ים|ת|ות)?")
    name = r.get("name_he") or ""
    # "… לעולים ולתושבים חוזרים" is for olim too (not "… – תושבים חוזרים (עולים פטורים)")
    for_olim = re.compile(r"עולים(?! פטורים)|עולה חדש|לעולה|עולה(?= )")
    return (bool(returning.search(name)) and not for_olim.search(name)) or (
        bool(groups) and all(returning.search(g) and not for_olim.search(g) for g in groups))


_CAP = re.compile(r"(?:לא\s+(?:עולה|יעלה|תעלה|עולים)\s+על|עד|מעל|יותר\s+מ-?|לא\s+יותר\s+מ-?)\s*(\d{1,3}(?:,\d{3})+|\d{4,})\s*(?:₪|ש\"ח|שקל)")


def mandatory_conditions(v: dict) -> list[str]:
    """A variant's conditions that limit the benefit by an amount ("מחיר הדירה לא עולה על 20,183,565 ₪"): whoever
    states the benefit must state them (external QA d10-08: the purchase-tax cap was left out)."""
    return [str(e) for e in v.get("eligibility_he") or [] if _CAP.search(str(e))]


def unstated_caps(rec: dict, answer: str) -> list[str]:
    """The cap conditions of the variants whose benefit the answer states, when the cap amount is not said as a
    condition (in a sentence that is not a list of rates): a bracket boundary alone is not the condition."""
    have = set(_atoms(answer))
    sents = [re.sub(r"[,\s.]", "", x) for x in re.split(r"(?<=[.!?;።])\s+|\n+", answer) if "%" not in x]
    out = []
    for v in rec.get("variants") or []:
        ben = _atoms(str(v.get("benefit_he") or ""))
        if len(ben) < 2 or len(ben & have) < 0.75 * len(ben):
            continue
        for cond in mandatory_conditions(v):
            amounts = {n.replace(",", "") for n in _atoms(cond)
                       if not re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{2,4}", n) and len(n.replace(",", "")) >= 5}
            if any(not any(n in x for x in sents) for n in amounts) and cond not in out:
                out.append(cond)
    return out


def caps(v: dict) -> list[tuple[str, int]]:
    """(condition text, the amount it caps at) for "not exceeding / up to N ₪" conditions."""
    out = []
    for e in mandatory_conditions(v):
        m = _CAP.search(e)
        if m and not re.search(r"מעל|יותר\s+מ", m.group(0)):
            out.append((e, int(m.group(1).replace(",", ""))))
    return out


def key_facts(rec: dict, intent: str, question: str) -> list[tuple[str, str]]:
    """The record's facts an answer to this question must state, as (text for the model, the fact's own text): its
    contact details for a contact question; otherwise the benefit and duration of each eligibility variant (at most
    three, those sharing the most words with the question first). Only facts with a number are checked."""
    if intent in ("overview", "ambiguous"):
        return []
    if _CONTACT_Q.search(question) and rec.get("contact_he"):
        return [(rec["contact_he"], rec["contact_he"])]
    qw = set(_words(question))
    returning = bool(_RETURNING.search(question))

    def rank(v):
        g = " ".join(str(x) for x in [v.get("group_he"), *(v.get("eligibility_he") or [])] if x)
        theirs = "תושב חוזר" in g or "תושבים חוזרים" in g
        return (theirs and not returning, -len(qw & set(_words(g))))
    # only the rules that can apply to this resident: their own group's (when they said it), otherwise the general
    # rules — not every special group's or origin's (an answer listing them all is both irrelevant and, before this,
    # was still judged incomplete)
    allv = rec.get("variants") or []
    mine = [v for v in allv if resident_group_variant(v, [question])]
    main = [v for v in allv if not _exception_variant(v, [question])] or allv
    variants = sorted(mine or main, key=rank)[:3]
    out = []
    for v in variants:
        texts = [v.get("benefit_he"), v.get("duration_he"),
                 # a condition with a deadline or a period ("בתוך 12 חודשים מיום קבלת מעמד עולה") is a key fact too
                 *[e for e in (v.get("eligibility_he") or []) if re.search(r"\d+\s*(חודש|שנ|ימים|יום)", str(e))],
                 # and so is a condition capping the benefit by an amount (external QA d10-08)
                 *mandatory_conditions(v)]
        for t in texts:
            if t and _NUMS.search(str(t)):
                g = v.get("group_he")
                out.append((f"{g}: {t}" if g else str(t), str(t)))
    return out


def _atoms(t: str) -> set[str]:
    """A text's numbers, ranges split ("8:00-19:00" → 8:00, 19:00; "09-9678142" → 09, 9678142)."""
    out = set()
    for n in _NUMS.findall(t):
        for part in re.split(r"[-–/]", n.replace(",", "")):
            part = part.strip(".:")
            if part:
                out.add(part)
    return out


_DAYS_Q = re.compile(r"ימים|יום|באילו|מתי|days?|hours|open|jours|horaires|días|horario|дни|час|ቀናት|ሰዓት", re.I)
_SUNDAY = re.compile(r"\bsunday|\bdimanche|\bdomingo|воскресен|እሁድ|እሑድ|ראשון|א['׳]", re.I)


_TIME_HE = r"(שנ|חודש|ימים|יום|שבוע)"
_TIME_ANY = (r"שנ|חודש|ימים|יום|שבוע|year|month|day|week|an(s|née)?\b|mois|jour|semaine|año|mes|día|semana|"
             r"год|лет|месяц|дн|недел|ዓመት|ዓመታት|አመት|ዕድሜ|ወር|ወራት|ቀን|ቀናት|ሳምንት")
_MONEY_ANY = r"₪|%|ש\"?ח|shekel|nis|ils|шек|шекел|ሰቅል|por ?ciento|pour ?cent|процент"


def _unit_bound(own: str, answer: str, first_only: bool = False) -> bool:
    """A duration's number must be in an answer sentence with a time word; an amount's or rate's with ₪ / % — "3
    shipments" does not state "within 3 years"."""
    sents = [x for x in re.split(r"(?<=[.!?։።])\s+|\n+", answer) if x.strip()]
    for m in re.finditer(r"(\d[\d,.]*)\s*(%|₪|ש\"?ח)?\s*(" + _TIME_HE[1:-1] + r")?", own):
        n, money, time_ = m.group(1).rstrip(".,").replace(",", ""), m.group(2), m.group(3)
        if not (money or time_):
            continue
        unit = _MONEY_ANY if money else _TIME_ANY
        if not any(n in re.sub(r"(?<=\d),(?=\d{3})", "", x) and re.search(unit, x, re.I) for x in sents):
            return False
        if first_only:                 # the main figure is stated with its unit ("42 months"; "3.5 years" restates it)
            return True
    return True


def missing_facts(facts: list[tuple[str, str]], answer: str, question: str = "") -> list[str]:
    """The facts (texts for the model) of which the answer states less than three quarters of the numbers; a
    Sunday–Thursday reception (א'–ה') asked about but not named in the answer counts as missing too."""
    have = _atoms(answer)
    out = []
    for text, own in facts:
        need = _atoms(own)
        days = bool(re.search(r"א['׳]\s*[-–]\s*[ד-ה]['׳]", own)) and bool(_DAYS_Q.search(question))
        # stated: three quarters of its numbers, or its main (first) number and half of them ("42 months" for
        # "42 months (3.5 years)") — 2026-12-08: a raw copy of the period was appended after the answer gave it
        main = _atoms((_NUMS.findall(own) or [""])[0])
        full = len(need & have) >= 0.75 * len(need)
        said = full or bool(main and main <= have and len(need & have) >= 0.5 * len(need))
        if (need and not said) or (days and not _SUNDAY.search(answer)) \
                or not _unit_bound(own, answer, first_only=not full):
            out.append(text)
    return out


def covered_variants(rec: dict, answer: str) -> list[dict]:
    """The record's variants whose benefit the answer already states (three quarters of its numbers or more)."""
    have = _atoms(answer)
    out = []
    for v in rec.get("variants") or []:
        ben = _atoms(str(v.get("benefit_he") or ""))
        if ben and len(ben & have) >= 0.75 * len(ben):
            out.append(v)
    return out


def variant_of(rec: dict, fact: str) -> dict | None:
    """The variant a key fact (as key_facts / missing_facts give it: the fact, or "group: fact") belongs to."""
    for v in rec.get("variants") or []:
        for t in [v.get("benefit_he"), v.get("duration_he"), *(v.get("eligibility_he") or [])]:
            if t and (fact == str(t) or fact.endswith(": " + str(t))):
                return v
    return None


def coverage(query: str, rec: dict) -> float:
    """How much of the question's (rarity-weighted, Hebrew) words the record contains: 0..1."""
    records()
    idf = _state["idf"]
    qw = set(_words(query))
    known = [w for w in qw if w in idf]
    top_idf = max(idf.values()) if idf else 1.0
    unknown_he = [w for w in qw if w not in idf and re.match(r"[\u0590-\u05FF]", w) and len(w) > 2]
    total = sum(idf[w] for w in known) + top_idf * len(unknown_he) / 2
    if not total:
        return 0.0
    return sum(idf[w] for w in known if w in rec["_terms"]) / total


# ------------------------------------------------------------------------------------------------ resident context
# What the resident said about themselves (this question and the earlier ones): applied to a right's stated exclusions
# deterministically, and never asked again. Each: (the resident's words in six languages, the records' Hebrew wording).
CIRCUMSTANCES = {
    "public_housing": (r"דיור ציבורי|דירת עמידר|עמידר|עמיגור|public housing|social housing|logement social|HLM|vivienda pública|"
                       r"vivienda social|социальн\w* жиль|государственн\w* жиль|амидар", r"דיור (ה)?ציבורי"),
    "owns_home": (r"(יש לי|בבעלותי|קניתי|רכשתי) דירה|דירה (משלי|בבעלותי)|i own (an|my|a) (apartment|flat|home|house)|"
                  r"(je suis|nous sommes) propriétaires?|soy propietari|tengo (un )?(piso|departamento|apartamento) propio|"
                  r"у меня (есть )?(своя )?квартира|в собственности", r"בבעלות\w* דירה|דירה בבעלות"),
}
_NEG = r"(אין|אינ\w*|לא|שאינ\w*|שאין|ללא)"


# circumstances that pick out a special rule inside a right (they do not exclude): its wording is marked for the model
APPLIES = {
    "single_parent": (r"חד[- ]?הורי|הור(ה|ים) (יחיד|עצמאי)|אמא? יחידנית|אב יחידני|single (parent|mother|father)|parent isolé|"
                      r"mère seule|madre sola|padre solo|madre soltera|одинок\w* (мать|отец|родител)|мать-одиночка|ብቸኛ ወላጅ",
                      r"הור(ה|ים) עצמאי|הור(ה|ים) יחיד|חד[- ]?הורי"),
    "returning_again": (r"בשנית|פעם שנייה|second time|deuxième fois|segunda vez|повторно|во второй раз|ሁለተኛ ጊዜ",
                        r"בשנית|תושב חוזר"),
    "income_support": (r"הבטחת הכנסה|קצבת קיום|income support|havtaj|הכנסה נמוכה|low income|faible revenu|bajos ingresos|низк\w* доход",
                       r"הבטחת הכנסה|קצבאות קיום|הכנסה נמוכה"),
}


def applies_to_resident(rec: dict, texts: list[str]) -> list[str]:
    """The record's own phrases that concern the resident's stated situation ("הורים עצמאיים – עד סוף השנה השישית")."""
    joined = " ".join(texts)
    out = []
    for key, (res_pat, rec_pat) in APPLIES.items():
        if not re.search(res_pat, joined, re.I):
            continue
        for v in rec.get("variants") or []:
            for f in ("group_he", "duration_he", "benefit_he"):
                for part in re.split(r"[;()]", str(v.get(f) or "")):
                    if re.search(rec_pat, part) and part.strip() not in out:
                        out.append(part.strip())
    return out[:3]


def circumstances(texts: list[str]) -> set[str]:
    joined = " ".join(texts)
    return {k for k, (pat, _) in CIRCUMSTANCES.items() if re.search(pat, joined, re.I)}


def excluded_variants(rec: dict, have: set[str]) -> list[tuple[dict, str]]:
    """The record's variants a stated circumstance excludes, with the condition's own words: an exclusion naming it,
    or an eligibility condition requiring its absence ("שאין בבעלותם דירה", "אינם מתגוררים בדיור ציבורי")."""
    out = []
    for v in rec.get("variants") or []:
        for key in have:
            words = CIRCUMSTANCES[key][1]
            hit = next((x for x in (v.get("exclusions_he") or []) if re.search(words, x)), None) or next(
                (x for x in (v.get("eligibility_he") or []) if re.search(words, x) and re.search(_NEG, x)), None)
            if hit:
                out.append((v, hit))
                break
    return out


# a right meant for a special group is a secondary reference only when the question mentions that group
SPECIAL_GROUPS = {
    "disability": (r"נכ(ה|ות|ים)|סיעוד|עיוור|תלות בזולת", r"נכ(ה|ות|ים)|סיעוד|עיוור|disab|handicap|blind|aveugle|ciego|discapac|инвалид|слеп|አካል ጉዳ"),
    "seniors": (r"גיל פרישה|אזרח(ים)? ותיק|זקנה|פנסי", r"פרישה|ותיק|זקנ|פנסי|senior|retire|pension|elderly|retrait|jubil|пенси|пожил|ጡረ"),
    "soldiers": (r"חייל|צה\"?ל|גיוס|שירות לאומי", r"חייל|צבא|צהל|גיוס|מתגייס|התגייס|לגייס|שירות לאומי|soldier|army|idf|enlist|draft|"
                 r"armée|soldat|incorporation|soldado|ejército|alistamiento|солдат|арми|призыв|ወታደ"),
    "students": (r"סטודנט|תואר|מוסד להשכלה", r"סטודנט|תואר|student|étudiant|estudiant|студент|ተማሪ|universit"),
    "single_parent": (r"הור(ה|ים) (יחיד|עצמאי)|חד[- ]?הורי", r"חד[- ]?הורי|הורה (יחיד|עצמאי)|single (parent|mother|father)|parent isolé|mère seule|madre sola|одинок|ብቸኛ ወላጅ"),
}


def special_group(rec: dict) -> str | None:
    """The special group every variant of the record is for (None for a general right)."""
    groups = [" ".join(str(x) for x in [v.get("group_he"), *(v.get("eligibility_he") or [])] if x)
              for v in rec.get("variants") or []]
    if not groups:
        return None
    for key, (rec_pat, _) in SPECIAL_GROUPS.items():
        if all(re.search(rec_pat, g) for g in groups) or re.search(rec_pat, rec.get("name_he") or ""):
            return key
    return None


def mentions_group(texts: list[str], key: str) -> bool:
    return bool(re.search(SPECIAL_GROUPS[key][1], " ".join(texts), re.I))


def for_audience(rec: dict, texts: list[str]) -> dict:
    """The record without its returning-residents rules when the question is an oleh's (a car-import record's
    returning-resident window must not reach an oleh's answer); unchanged when the question speaks of returning."""
    if _RETURNING.search(" ".join(texts)):
        return rec
    keep = [v for v in rec.get("variants") or [] if not re.search(r"תושב(ים)? חוזר|סטודנט(ים)? חוזר", str(v.get("group_he") or ""))]
    return rec if not keep or len(keep) == len(rec.get("variants") or []) else {**rec, "variants": keep}


def documents_missing(rec: dict, answer: str) -> bool:
    """A Hebrew how-to answer that names none of the record's documents (other languages: the prompt asks for them)."""
    docs = rec.get("documents_he") or []
    if not docs or not re.search(r"[\u05d0-\u05ea]{3}", answer):
        return False
    keys = {w for d in docs for w in re.findall(r"[\u05d0-\u05ea]{4,}", d)[:2]}
    return not any(k in answer for k in keys)


# Hebrew words of the official addresses and offices in the records, in Latin and Cyrillic letters (BUG-008)
_TRANSLIT = {"נתניה": ("Netanya", "Нетания"), "יואל": ("Yoel", "Йоэль"), "סולומון": ("Solomon", "Соломон"),
             "קומה": ("floor", "этаж"), "שדרות": ("Sderot", "Сдерот"), "בן": ("Ben", "Бен"), "צבי": ("Tsvi", "Цви"),
             "הרצל": ("Herzl", "Герцль"), "רחוב": ("St.", "ул."), "טשרניחובסקי": ("Tchernichovsky", "Черниховски"),
             "שמעון": ("Shimon", "Шимон"), "ברכה": ("Bracha", "Браха"), "הרב": ("HaRav", "ха-Рав"), "קוק": ("Kook", "Кук"),
             "הצורן": ("HaTzoran", "ха-Цоран"), "יהודה": ("Yehuda", "Иегуда"), "הנשיא": ("HaNasi", "ха-Наси"),
             "מעלית": ("elevator", "лифт"), "מתנ\"ס": ("community center", "матнас"), "נאות": ("Neot", "Неот"),
             "אצטדיון": ("Stadium", "стадион"), "מרים": ("Miriam", "Мириам")}
_HE_SPAN = re.compile(r"(?<![\u05d0-\u05ea(])((?:[\u05d0-\u05ea\"']+\s*,?\s*\d*\s*,?\s*){2,})")


def transliterate(sentence: str, language: str) -> str:
    """A Hebrew address kept in a non-Hebrew answer gets its Latin (Cyrillic for Russian) reading in parentheses, when
    every word of it is a known address word."""
    if language in ("he", None) or "(" in sentence and re.search(r"\([A-Za-zА-Яа-я]", sentence):
        return sentence
    col = 1 if language == "ru" else 0

    def rep(m):
        span = m.group(1).rstrip(" ,")
        words = re.findall(r"[\u05d0-\u05ea\"']+|\d+", span)
        heb = [w for w in words if not w.isdigit()]
        if not heb or any(w not in _TRANSLIT for w in heb):
            return m.group(0)
        out = " ".join(_TRANSLIT[w][col] if w in _TRANSLIT else w for w in words)
        return f"{span} ({out}) " if m.group(1).endswith(" ") else f"{span} ({out})"
    return _HE_SPAN.sub(rep, sentence, count=2)
