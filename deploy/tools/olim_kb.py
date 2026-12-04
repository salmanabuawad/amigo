"""Amigo's knowledge base: only these three sources (owner's list, 2026-12-04).

  1. Netanya municipality - the integration department's own information (text supplied by the owner); the city's
     data prevails over the other sites on duplicates and conflicts (jurisdiction municipal:netanya)
  2. Kol Zchut - the olim portal page          https://www.kolzchut.org.il/he/עולים
  3. gov.il - the new olim rights guide, its 20 chapters
     https://www.gov.il/he/pages/new-olim-rights-guide (gov.il refuses automated access: the chapters are read in a
     browser and saved as text files, then loaded here with their official addresses)

    python deploy/tools/olim_kb.py --govil-dir <folder with ch01.txt .. ch20.txt>

Run with the service's environment (kms.env). Creates the sources that do not exist yet (by name) and queues their
first synchronization. New content waits for approval in the admin portal (approval policy "significant").
"""
from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import select

from mks import audit
from mks.db import session_scope
from mks.lifecycle import enqueue
from mks.models import Collection, KnowledgeSource, SourceStatus, SourceType

NETANYA = [
    {"id": "olim-dept", "title": "אגף הקליטה בעיריית נתניה – ליווי, ייעוץ והכוונה לעולים חדשים ולתושבים חוזרים",
     "text": "עיריית נתניה, באמצעות אגף הקליטה, מעניקה ליווי, ייעוץ והכוונה למיצוי זכויות לעולים חדשים ולתושבים "
             "חוזרים במגוון תחומים: הנחה בארנונה, צה\"ל ושירות לאומי, חינוך והשכלה גבוהה, וייעוץ מול מוסדות ציבור."},
    {"id": "arnona", "title": "הנחה בארנונה לעולים חדשים בעיריית נתניה",
     "text": "הנחה בארנונה: עולה חדש זכאי להנחה בשיעור של 81% על שטח דירה של עד 100 מ\"ר, למשך שנה אחת מתוך 24 "
             "החודשים הראשונים מיום רישומו כעולה (על פי חוק השבות). לפרטים נוספים והגשת בקשה ניתן להיכנס לדף "
             "הנחות לעולים חדשים בארנונה."},
    {"id": "idf", "title": "צה\"ל ושירות לאומי – הכוונה וסיוע לעולים",
     "text": "צה\"ל ושירות לאומי: הכוונה, סיוע והסברה למלש\"בים, חיילים בודדים, בוגרי תכנית נעל\"ה ומתנדבי שירות "
             "לאומי. למידע נוסף בקרו בעמוד מיצוי זכויות וחובות - צה\"ל ושירות לאומי."},
    {"id": "education", "title": "חינוך והשכלה גבוהה – ייעוץ לעולים",
     "text": "חינוך והשכלה גבוהה: ייעוץ ושיבוץ במסגרות חינוך, הערכת השכלה תיכונית מחו\"ל, המרת תארים, הכוון "
             "להכשרה מקצועית, ומענקים ומלגות. לפרטים עיינו בדף הכוונה בנושא חינוך והשכלה גבוהה."},
    {"id": "public-bodies", "title": "ייעוץ מול מוסדות ציבור",
     "text": "ייעוץ מול מוסדות ציבור: סיוע בהתנהלות מול משרדי ממשלה וגופים שונים."},
    {"id": "fair-2026", "title": "יריד מיצוי זכויות ענק לעולים ולתושבים חוזרים – 9.12.2026",
     "text": "אירוע קרוב: יריד מיצוי זכויות ענק. עיריית נתניה ומשרד העלייה והקליטה מזמינים אתכם ליריד בהשתתפות "
             "נציגי ביטוח לאומי, רשות המסים, שירות התעסוקה, משרד התחבורה ועוד.\n"
             "תאריך: יום רביעי, 9.12.2026, בין השעות 10:00–14:00.\n"
             "מיקום: אצטדיון מרים, נתניה (כולל מתחם לילדים ומערך הסעות חינם).\n"
             "לפרטים מלאים: יריד מיצוי זכויות לעולים ותושבים חוזרים."},
    {"id": "contact", "title": "פרטי קשר – אגף הקליטה בעיריית נתניה",
     "text": "פרטי קשר – אגף הקליטה:\nטלפון: 09-9678142\n"
             "כתובת: יואל סולומון 4, קומה 1, נתניה (קבלת קהל בימים א'–ה' בתיאום מראש)\n"
             "מידע כללי נוסף: קליטת עלייה ושילוב חברתי."},
]
KOL_ZCHUT = "https://www.kolzchut.org.il/he/%D7%A2%D7%95%D7%9C%D7%99%D7%9D"
GOVIL = "https://www.gov.il/he/pages/new-olim-rights-guide"


def sources(govil_dir: Path) -> list[dict]:
    chapters = []
    for f in sorted(govil_dir.glob("ch*.txt")):
        lines = f.read_text(encoding="utf-8").split("\n")
        title, url, text = lines[0].strip(), lines[1].strip(), "\n".join(lines[3:]).strip()
        if title and text:
            chapters.append({"id": f.stem, "title": f"מדריך הזכויות לעולים חדשים – {title}", "text": text,
                             "url": url or GOVIL})
    return [
        {"name": "עיריית נתניה – אגף הקליטה", "type": SourceType.manual, "authority_level": 4,
         "jurisdiction": "municipal:netanya", "categories": ["עולים", "עיריית נתניה"], "languages": ["he"],
         "description": "The integration department's own information (supplied by the owner, 2026-12-04). "
                        "Prevails over the other sites on duplicates and conflicts.",
         "config": {"entries": NETANYA, "rules_extraction": "heuristic"}},
        {"name": "כל זכות – עולים", "type": SourceType.url, "authority_level": 5, "jurisdiction": "national",
         "categories": ["עולים", "זכויות"], "languages": ["he"], "sync_interval_minutes": 7 * 24 * 60,
         "description": "Kol Zchut's olim portal page (supplementary, not a government site).",
         "config": {"urls": [KOL_ZCHUT], "rules_extraction": "heuristic"}},
        {"name": "gov.il – מדריך הזכויות לעולים חדשים", "type": SourceType.manual, "authority_level": 3,
         "jurisdiction": "national", "categories": ["עולים", "זכויות"], "languages": ["he"],
         "description": f"The Ministry of Aliyah and Integration's rights guide, {len(chapters)} chapters, read from "
                        f"{GOVIL} (gov.il refuses automated access).",
         "config": {"entries": chapters, "rules_extraction": "heuristic"}},
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--govil-dir", required=True, type=Path)
    a = ap.parse_args()
    from mks.connectors.registry import get_connector
    with session_scope() as db:
        coll = db.scalar(select(Collection).where(Collection.key == "public"))
        for spec in sources(a.govil_dir):
            if db.scalar(select(KnowledgeSource).where(KnowledgeSource.name == spec["name"],
                                                       KnowledgeSource.removed_at.is_(None))):
                print(f"exists   {spec['name']}")
                continue
            config = get_connector(spec["type"]).validate_config(dict(spec["config"]))
            config["rules_extraction"] = spec["config"].get("rules_extraction", "heuristic")
            s = KnowledgeSource(name=spec["name"], description=spec["description"], type=spec["type"], config=config,
                                collection_id=coll.id, categories=spec["categories"], languages=spec["languages"],
                                authority_level=spec["authority_level"], jurisdiction=spec["jurisdiction"],
                                approval_policy="significant", sync_interval_minutes=spec.get("sync_interval_minutes"),
                                created_by="olim_kb")
            db.add(s)
            db.flush()
            audit.record(db, "olim_kb", "source.created", "source", s.id, name=s.name, type=s.type.value,
                         authority=s.authority_level)
            enqueue(db, "sync_source", {"trigger": "created"}, source_id=s.id, requested_by="olim_kb")
            s.status = SourceStatus.queued
            n = len(config.get("entries", config.get("urls", [])))
            print(f"created  #{s.id} {s.name} ({n} {'entries' if 'entries' in config else 'pages'})")


if __name__ == "__main__":
    main()
