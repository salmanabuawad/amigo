"""Translate the structured rights records' text fields into the residents' languages, once, with the LOCAL model.

    python deploy/tools/translate_records.py [--lang en,fr,es,ru,am] [--only <record id>]

Writes mks/data/rights/i18n/<lang>.json: {hebrew text: translation}. A translation is kept only when it passes the
checks below; a text without a valid translation stays out of the file, and answers about that record in that language
are written by the model as before (mks/structured_answer.py falls back). Nothing leaves this PC.

Checks (each translation):
  * every number of the Hebrew text (amounts, dates, phones, percentages, ranges) is in the translation;
  * no Hebrew sentence left (Hebrew letters only in a name/address with its reading in brackets);
  * the right script for the language (Cyrillic for Russian, Ethiopic for Amharic, Latin otherwise);
  * not empty, not much longer/shorter than the source.
The translations are machine translations of verified Hebrew facts: they are listed for staff review in
mks/data/rights/i18n/README.md, and the facts' numbers are checked automatically.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks import rights_records as RR  # noqa: E402
from mks.config import get_settings  # noqa: E402

OUT = ROOT / "mks" / "data" / "rights" / "i18n"
NAMES = {"en": "English", "fr": "French", "es": "Spanish", "ru": "Russian", "am": "Amharic"}
FIELDS = ["name_he", "description_he", "documents_he", "procedure_he", "authority_he", "contact_he"]
VFIELDS = ["group_he", "eligibility_he", "exclusions_he", "benefit_he", "duration_he", "applicable_dates_he"]
TERMS = """Official names (write them like this):
- ביטוח לאומי = Bituah Leumi (National Insurance Institute) | Bitouah Leumi (Institut national d'assurance) | Bituaj Leumi (Instituto Nacional de Seguros) | Битуах Леуми (Институт национального страхования) | ቢቱዋህ ሌኡሚ (ብሔራዊ ዋስትና ተቋም)
- משרד העלייה והקליטה = the Ministry of Aliyah and Integration (government ministry)
- אגף הקליטה (בעיריית נתניה) = Netanya municipality's Klita (absorption) department — a different office from the ministry
- ארנונה = arnona (municipal property tax); סל קליטה = absorption basket (sal klita); תעודת עולה = teudat oleh (immigrant certificate)
- תושב חוזר = returning resident (toshav chozer); עולה = oleh (new immigrant); יועץ קליטה = absorption counselor
- הבטחת הכנסה = income support (havtachat hachnasa); קופת חולים = kupat holim (health fund); מעוף = MAOF
- days: א' = Sunday, ב' = Monday, ג' = Tuesday, ד' = Wednesday, ה' = Thursday, ו' = Friday (Israeli week starts Sunday)
- street names: keep the Hebrew and add the Latin reading (Cyrillic for Russian) in brackets
- write ONLY in the target language's own script (and Latin letters for official names); never Chinese, Arabic or any other script"""
PROMPT = ("You translate official Israeli rights information from Hebrew into {lang} for new immigrants. Translate "
          "faithfully and plainly: keep every number, amount, date, percentage, phone number and condition exactly; add "
          "nothing, drop nothing, no explanations. Write every number and date exactly as in the Hebrew (1.1.2022 stays "
          "1.1.2022, 09-9678142 stays 09-9678142); do not turn words into numbers. ראשון, שני, שלישי, רביעי, חמישי "
          "without יום / ימי / א'–ה' are ordinals (first, second, third, fourth, fifth: \"חמישי ואילך\" = the fifth child "
          "and on), never weekdays.\n" + TERMS + "\nYou get a JSON object {{\"1\": hebrew, \"2\": hebrew, "
          "...}}. Answer with the same keys and the {lang} translations: {{\"1\": translation, ...}}.")

_HEB = re.compile(r"[א-ת]")
_SCRIPT = {"ru": re.compile(r"[Ѐ-ӿ]"), "am": re.compile(r"[ሀ-᎟]")}


def atoms(t: str) -> set[str]:
    return RR._atoms(t)


_HE_NUMBER_WORDS = {
    1: r"(?<![א-ת])(אחד|אחת|שנה|חודש|יום|שבוע|הראשון|הראשונה)(?![א-ת])",
    2: r"שנתיים|חודשיים|יומיים|שבועיים|(?<![א-ת])(שניים|שתיים|שני|שתי|השני|השנייה|השניה)(?![א-ת])",
    3: r"(?<![א-ת])(שלוש|שלושה|השלישי|השלישית)(?![א-ת])", 4: r"(?<![א-ת])(ארבע|ארבעה|הרביעי|הרביעית)(?![א-ת])",
    5: r"(?<![א-ת])(חמש|חמישה|החמישי|החמישית)(?![א-ת])", 6: r"(?<![א-ת])(שש|שישה|השישי|השישית)|חצי שנה",
    7: r"(?<![א-ת])(שבע|שבעה|השביעי|השביעית)(?![א-ת])", 8: r"(?<![א-ת])(שמונה|השמיני|השמינית)(?![א-ת])",
    9: r"(?<![א-ת])(תשע|תשעה|התשיעי|התשיעית)(?![א-ת])", 10: r"(?<![א-ת])(עשר|עשרה|העשירי|העשירית)(?![א-ת])",
    12: r"(?<![א-ת])שנה(?![א-ת])", 18: r"שנה וחצי",
}


def ok(he: str, tr: str, lang: str) -> str | None:
    """None when the translation passes; otherwise why not."""
    if not tr or not tr.strip():
        return "empty"
    miss = atoms(he) - atoms(tr)
    if miss:
        return f"numbers missing: {sorted(miss)}"
    extra = atoms(tr) - atoms(he) - atoms(RR._days(he))
    # a number written as a Hebrew word ("שנתיים", "שבעה", "השביעי") may be a digit in the translation
    extra = {n for n in extra if not (n.isdigit() and int(n) in _HE_NUMBER_WORDS
                                      and re.search(_HE_NUMBER_WORDS[int(n)], he))}
    if extra:
        return f"numbers added: {sorted(extra)}"
    from mks.script_check import days_kept, foreign
    from mks.terminology import issues
    sem = issues(he, tr, lang)
    if sem:
        return "terminology: " + "; ".join(sem)
    bad = foreign(tr, lang)
    if bad:
        return f"foreign script: {bad}"
    if not days_kept(he, tr, lang):
        return "weekday range changed (Sunday–Thursday)"
    letters = re.sub(r"[\W\d_]", "", tr)
    heb = len(_HEB.findall(tr))
    want = _SCRIPT.get(lang)
    other = len(letters) - heb
    if want and len(want.findall(tr)) < 0.6 * max(1, other):
        return "wrong script"
    if lang in ("en", "fr", "es") and len(re.findall(r"[A-Za-zÀ-ÿ]", tr)) < 0.6 * max(1, other):
        return "wrong script"
    if not (0.4 * len(he) <= len(tr) <= 4.0 * len(he) + 40):
        return "length"
    return None


def texts() -> list[str]:
    seen: dict[str, None] = {}

    def add(v):
        if isinstance(v, list):
            for x in v:
                add(x)
        elif isinstance(v, str) and v.strip() and v != "None":
            seen.setdefault(v.strip(), None)
    for r in RR.records():
        for f in FIELDS:
            add(r.get(f))
        for v in r.get("variants") or []:
            for f in VFIELDS:
                add(v.get(f))
    return list(seen)


_DAY_NAMES = {   # Hebrew day letters, in the target language (an English hint was copied into Russian answers)
    "en": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    "fr": ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi"],
    "es": ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes"],
    "ru": ["воскресенье", "понедельник", "вторник", "среда", "четверг", "пятница"],
    "am": ["እሁድ", "ሰኞ", "ማክሰኞ", "ረቡዕ", "ሐሙስ", "ዓርብ"],
}


def _days_for(text: str, lang: str) -> str:
    """"א'–ה'" → "א'–ה' (воскресенье–четверг)": the day range's meaning in the language being written."""
    from mks.llm import _DAY_RANGE
    names = _DAY_NAMES.get(lang, _DAY_NAMES["en"])
    order = "אבגדהו"
    return _DAY_RANGE.sub(lambda m: f"{m.group(0)} ({names[order.index(m.group(1))]}–{names[order.index(m.group(2))]})"
                          if m.group(1) in order and m.group(2) in order else m.group(0), text)


def call(batch: list[str], lang: str) -> dict[str, str]:
    s = get_settings()
    src = {str(i + 1): _days_for(t, lang).replace("\"", "״") for i, t in enumerate(batch)}
    from mks.terminology import approved_terms
    system = PROMPT.format(lang=NAMES[lang]) + "\nControlled terms (use exactly these):\n" + approved_terms(lang)
    body = {"model": s.llm_model, "stream": False, "think": False, "keep_alive": "24h",
            "options": {"temperature": 0.0, "num_predict": 3000, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": json.dumps(src, ensure_ascii=False)}]}
    r = httpx.post(f"{s.llm_base_url.rstrip('/').removesuffix('/v1')}/api/chat", json=body, timeout=600)
    raw = ((r.json().get("message") or {}).get("content") or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    try:
        out = json.loads(raw)
    except ValueError:                   # a quote inside a Hebrew abbreviation (מחו"ל) breaks the JSON: read line by line
        out = {m.group(1): m.group(2) for m in re.finditer(r'(?m)^\s*"?(\d+)"?\s*:\s*"(.*)"\s*,?\s*$', raw)}
    return {batch[int(k) - 1]: str(v).strip() for k, v in out.items() if k.isdigit() and 0 < int(k) <= len(batch)
            and isinstance(v, (str, int, float))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="en,fr,es,ru,am")
    ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    all_texts = texts()
    for lang in a.lang.split(","):
        path = OUT / f"{lang}.json"
        done = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        # audit: every kept translation is checked again with the current rules (foreign scripts, weekdays, numbers)
        failed = {he: why for he, tr in done.items() if (why := ok(he, tr, lang)) and he != tr}
        for he in failed:
            done.pop(he)
        if failed:
            print(f"{lang}: audit removed {len(failed)} translations: "
                  + ", ".join(sorted({w.split(':')[0] for w in failed.values()})), flush=True)
            (OUT / f"{lang}.audit.json").write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")
        path.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding="utf-8")
        for t in all_texts:                 # nothing to translate (an amount, a percentage, a phone number)
            if t not in done and not re.search(r"[\u05d0-\u05ea]", t):
                done[t] = t
        todo = [t for t in all_texts if t not in done]
        rejected: dict[str, str] = {}
        t0 = time.time()
        print(f"{lang}: {len(todo)} texts to translate ({len(done)} done)", flush=True)
        # batches of short texts; a long text goes alone
        batches, cur, size = [], [], 0
        for t in sorted(todo, key=len):
            if cur and (len(cur) >= a.batch or size + len(t) > 1500):
                batches.append(cur)
                cur, size = [], 0
            cur.append(t)
            size += len(t)
        if cur:
            batches.append(cur)
        for i, b in enumerate(batches):
            try:
                got = call(b, lang)
            except Exception as e:  # noqa: BLE001
                print(f"  batch {i}: {e}", flush=True)
                got = {}
            for t in b:
                tr = got.get(t)
                why = ok(t, tr or "", lang)
                if why and len(b) > 1:                # one more try on its own
                    try:
                        tr = call([t], lang).get(t)
                        why = ok(t, tr or "", lang)
                    except Exception as e:  # noqa: BLE001
                        why = str(e)
                if why:
                    rejected[t] = why
                else:
                    done[t] = tr
            if i % 10 == 0:
                path.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding="utf-8")
                print(f"  {i + 1}/{len(batches)} batches, {len(done)} kept, {len(rejected)} rejected, "
                      f"{time.time() - t0:.0f} s", flush=True)
        path.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding="utf-8")
        (OUT / f"{lang}.rejected.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{lang}: {len(done)}/{len(all_texts)} kept, {len(rejected)} rejected, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
