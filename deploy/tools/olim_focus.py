"""Select from Muni360's organized netanya.muni.il records what matters to a new immigrant (oleh).

    python deploy/tools/olim_focus.py ~/muni360/data/sources/organized/records.jsonl olim-netanya.jsonl

Kept: aliyah / integration / ulpan pages, olim discounts, resident services and registrations (arnona, education,
welfare, health, parking, sanitation), the site's questions and answers, forms, department contacts, and the
English / French / Russian pages. Dropped: news, events, tenders and job ads, and city pages unrelated to settling in.
"""
from __future__ import annotations

import json
import re
import sys

OLIM = re.compile(r"עולה|עולים|עלייה|עליה|קליטה|אולפן|תושב חוזר|תושבים חוזרים|aliyah|oleh|olim|immigra|ulpan|"
                  r"alya|immigr|nouveaux? immigrant|репатри|алия|ульпан", re.I)
SERVICES = re.compile(r"ארנונה|הנחה בארנונה|הנחות|רישום|זכאות|זכויות|סיוע|מלגה|תו חניה|חניה לתושב|פינוי|גזם|"
                      r"פסולת|מוקד|106|אישור תושב|תושבות|דיור|שכר דירה|קבלת קהל|פרטי התקשרות|שאלה:|"
                      r"arnona|discount|registration|rights|parking permit|welfare", re.I)
KEEP_CATEGORIES = {"תושבים", "שאלות ותשובות", "טפסים", "מחלקות העירייה", "Netanya Municipality", "fr", "ru",
                   "שירותים", "זימון תורים"}
DROP_CATEGORIES = {"חדשות ועדכונים", "אירועים", "מכרזים ודרושים"}


def relevant(r: dict) -> bool:
    cat = r.get("category") or ""
    if cat in DROP_CATEGORIES or "/news/" in (r.get("url") or "").lower():
        return False
    head = f"{r.get('title', '')}\n{(r.get('text') or '')[:1500]}\n{r.get('url') or ''}"
    if OLIM.search(head):
        return True
    if cat in ("שאלות ותשובות", "Netanya Municipality", "fr", "ru"):
        return True
    if cat in KEEP_CATEGORIES:  # services, forms, departments: only the practical ones
        lead = f"{r.get('title', '')}\n{(r.get('text') or '')[:300]}"
        return bool(SERVICES.search(lead))
    return False


def main(src: str, dst: str) -> None:
    kept = total = 0
    with open(src, encoding="utf-8") as fin, open(dst, "w", encoding="utf-8") as fout:
        for line in fin:
            if not line.strip():
                continue
            total += 1
            r = json.loads(line)
            if relevant(r):
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                kept += 1
    print(f"kept {kept} of {total} records -> {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
