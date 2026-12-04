"""Amigo's knowledge for new immigrants (olim): creates / updates the sources through the admin API (idempotent).

    python deploy/tools/olim_sources.py --url http://127.0.0.1:8125 --user admin [--replace]      # password prompted (or MKS_ADMIN_PASSWORD)

The source list is AMIGO_NETANYA_Knowledge_Base_v2 (28 public sources, 2026-12-01). The package's seed summaries and
service-scope notes are discovery notes / product requirements, not evidence, and are not indexed.
--replace removes every source that is not in this list, so Amigo answers from this set only.

| Source | Authority | Notes |
|---|---|---|
| Ministry of Aliyah and Integration procedures (gov.il PDFs) AMG-010..012 | 2 official procedures | |
| National Insurance – new immigrants (btl.gov.il) AMG-013..015 | 2 official procedures | |
| Kol Zchut – olim AMG-016..018 | 5 verified professional organization | supplementary, not a government site |
| Netanya municipality – aliyah and integration AMG-023..028 | 4 official municipal information | |
| gov.il pages AMG-001..009, 019..022 | 3 official publications | blocked for automated access (Cloudflare): an administrator saves each page and uploads it |
| Netanya municipality website, crawled (www.netanya.muni.il) | 4 official municipal information | aliyah, arnona, education, welfare, municipal services, the en/fr/ru sites; synced daily |

2026-12-02: the municipality's own website is crawled again (the zip's 6 Netanya pages missed e.g. the arnona discount
for olim, Residents/Arnona/CSRC/RPTD/Pages/OlimDiscounts.aspx).
"""
from __future__ import annotations

import argparse
import getpass
import os
import json
import sys
from pathlib import Path

import httpx

WEEK, DAY = 7 * 24 * 60, 24 * 60
RULES = {"rules_extraction": "heuristic", "rules_max_per_document": 5}
NETANYA = "https://www.netanya.muni.il"
CRAWL = {"exclude_patterns": [r"/News/", r"/City/Events/", r"Search\.aspx", r"/Pages/Forms/", r"PrivacyPolicy"],
         "follow_documents": True, "respect_robots": True}


def _netanya(name: str, sections: list[str], *, categories: list[str], depth: int, pages: int, languages=("he",),
             description: str) -> dict:
    return {"name": name, "type": "website_section", "authority_level": 4, "jurisdiction": "municipal:netanya",
            "categories": categories, "languages": list(languages), "sync_interval_minutes": DAY,
            "description": description,
            "config": {"start_urls": [f"{NETANYA}/{s.strip('/')}/" if "." not in s.rsplit("/", 1)[-1] else f"{NETANYA}/{s}"
                                      for s in sections],
                       "path_prefixes": list(dict.fromkeys(
                           "/" + (s.lower() if s.startswith("Pages/") else
                                  "/".join(p for p in s.split("/")[:2] if p != "Pages").lower() + "/")
                           for s in sections)),
                       "max_depth": depth, "max_pages": pages, **CRAWL, **RULES}}

GOV_MANUAL = {
    "AMG-001": "https://www.gov.il/he/pages/basic_assistance_rules",
    "AMG-002": "https://www.gov.il/he/pages/new-olim-rights-guide?chapterIndex=1",
    "AMG-003": "https://www.gov.il/he/Departments/Topics/assistance_and_benefits",
    "AMG-004": "https://www.gov.il/he/departments/topics/entitlement_calculator/govil-landing-page",
    "AMG-005": "https://www.gov.il/he/Departments/Topics/new_immigrants",
    "AMG-006": "https://www.gov.il/he/pages/new-olim-rights-guide?chapterIndex=7",
    "AMG-007": "https://www.gov.il/he/pages/new-olim-rights-guide?chapterIndex=5",
    "AMG-008": "https://www.gov.il/he/pages/new-olim-rights-guide?chapterIndex=12",
    "AMG-009": "https://www.gov.il/he/pages/olim_soldiers_eligibility_extension",
    "AMG-019": "https://www.gov.il/en/Departments/Units/information_maya",
    "AMG-020": "https://www.gov.il/en/service/about-my-aliyah-app",
    "AMG-021": "https://www.gov.il/es/service/about-my-aliyah-app",
    "AMG-022": "https://www.gov.il/es/departments/units/information_maya",
}

# Direct service-level sources verified on 2026-12-02; URLs are discovery seeds,
# never evidence until the original full page is successfully ingested and approved.
GOV_MANUAL.update({
    "AMG-029": "https://www.gov.il/he/pages/olim-rental-assistance?chapterIndex=1",
    "AMG-030": "https://www.gov.il/he/pages/olim-rental-assistance?chapterIndex=2",
    "AMG-031": "https://www.gov.il/he/service/service_entitlement_calculator",
    "AMG-032": "https://www.gov.il/he/pages/receiving_immigrants_at_the_airport",
    "AMG-033": "https://www.gov.il/he/pages/koronavacherim",
    "AMG-034": "https://www.gov.il/he/pages/regulated_professions",
    "AMG-035": "https://www.gov.il/he/pages/informationforstudents",
    "AMG-036": "https://www.gov.il/he/pages/introducing_innovative_reforms",
    "AMG-037": "https://www.gov.il/he/pages/income-tax-guide-for--tax-relief-and-tax-coordination?chapterIndex=1",
    "AMG-038": "https://www.gov.il/he/pages/olim_rental_aid",
    "AMG-039": "https://www.gov.il/he/pages/olim_benefits_purchasing_appartment",
    "AMG-040": "https://www.gov.il/he/pages/preparatory_programs_students?chapterIndex=1",
    "AMG-041": "https://www.gov.il/he/pages/health-system-in-israel?chapterIndex=7",
})

SOURCES = [
    {"name": "עיריית נתניה – הנחת ארנונה לעולים (מקור ישיר)", "type": "url", "authority_level": 4,
     "jurisdiction": "municipal:netanya", "categories": ["ארנונה", "עולים"], "languages": ["he"],
     "sync_interval_minutes": DAY, "description": "Direct benefit conditions and application instructions.",
     "config": {"urls": [NETANYA + "/Residents/Arnona/CSRC/RPTD/Pages/OlimDiscounts.aspx",
                         NETANYA + "/Residents/AliyahandIntegration/InfoCenter/Pages/PropertyTax.aspx"], **RULES}},
    {"name": "משרדי ממשלה – שירותים לעולים (מקורות ישירים)", "type": "url", "authority_level": 3,
     "jurisdiction": "national", "categories": ["עולים", "דיור", "תעסוקה", "מיסוי", "סטודנטים"],
     "languages": ["he"], "sync_interval_minutes": DAY,
     "description": "Direct service pages; if blocked, upload full originals to the manual source.",
     "config": {"urls": [v for k, v in GOV_MANUAL.items() if int(k.split('-')[1]) >= 29], **RULES}},
    {"name": "ביטוח לאומי – מענק לימודים לעולים", "type": "url", "authority_level": 3,
     "jurisdiction": "national", "categories": ["עולים", "ילדים", "מענק לימודים"], "languages": ["he"],
     "sync_interval_minutes": DAY, "description": "Official application form; not a complete eligibility policy.",
     "config": {"urls": ["https://www.btl.gov.il/טפסים%20ואישורים/tfassim-mekuvanim/Pages/MAANAKLIMUD.aspx"], **RULES}},
    {"name": "משרד העלייה והקליטה – נהלים (PDF)", "type": "url", "authority_level": 2,
     "jurisdiction": "national", "categories": ["עולים", "סל קליטה", "דיור"], "languages": ["he"],
     "sync_interval_minutes": DAY,
     "description": "AMG-010 absorption basket procedure 14.211, AMG-011 basic assistance rules 1.001, "
                    "AMG-012 rental assistance procedure 429.",
     "config": {"urls": [
         "https://www.gov.il/BlobFolder/generalpage/procedures_draft_3/he/14.211.pdf",
         "https://www.gov.il/BlobFolder/generalpage/procedures_draft_1/he/1.001_0.pdf",
         "https://www.gov.il/BlobFolder/policy/housing_procedures/he/429.pdf",
     ], **RULES}},
    {"name": "ביטוח לאומי – עולים חדשים", "type": "url", "authority_level": 2,
     "jurisdiction": "national", "categories": ["עולים", "ביטוח לאומי", "ביטוח בריאות"], "languages": ["he"],
     "sync_interval_minutes": DAY,
     "description": "AMG-013 new immigrants overview, AMG-014 health fund registration, AMG-015 insurance contributions.",
     "config": {"urls": [
         "https://www.btl.gov.il/ZcuyotAsdience/oleChdash/Pages/default.aspx",
         "https://www.btl.gov.il/Insurance/Health_Insurance/RishumKupot/Pages/olim.aspx",
         "https://www.btl.gov.il/ZcuyotAsdience/oleChdash/Pages/rishum.aspx",
     ], **RULES}},
    {"name": "כל זכות – עולים", "type": "url", "authority_level": 5,
     "jurisdiction": "national", "categories": ["עולים", "זכויות", "מס הכנסה", "חינוך"], "languages": ["he"],
     "sync_interval_minutes": DAY,
     "description": "Supplementary (validate against official procedures): AMG-016 olim directory, "
                    "AMG-017 income tax credit points, AMG-018 immigrant students.",
     "config": {"urls": [
         "https://www.kolzchut.org.il/he/עולים",
         "https://www.kolzchut.org.il/he/נקודות_זיכוי_ממס_הכנסה_לעולה_חדש",
         "https://www.kolzchut.org.il/he/תלמידים_עולים_ותושבים_חוזרים",
     ], **RULES}},
    {"name": "עיריית נתניה – קליטת עלייה", "type": "url", "authority_level": 4,
     "jurisdiction": "municipal:netanya", "categories": ["עולים", "עיריית נתניה", "אולפן", "חינוך"],
     "languages": ["he"], "sync_interval_minutes": DAY,
     "description": "AMG-023..028: aliyah and integration, about the department, primary consultation, information "
                    "center, school absorption support, enrichment for immigrant children.",
     "config": {"urls": [
         "https://www.netanya.muni.il/aliyahandintegration",
         "https://www.netanya.muni.il/Residents/AliyahandIntegration/Pages/About.aspx",
         "https://www.netanya.muni.il/Residents/AliyahandIntegration/InfoCenter/Pages/PrimaryConsultation.aspx",
         "https://www.netanya.muni.il/Residents/AliyahandIntegration/InfoCenter/Pages/default.aspx",
         "https://www.netanya.muni.il/Residents/Education/SecondaryEducation/MER/Pages/Maatefet.aspx",
         "https://www.netanya.muni.il/Residents/AliyahandIntegration/Pages/EAIYC.aspx",
     ], **RULES}},
    _netanya("עיריית נתניה – אתר: קליטת עלייה", ["Residents/AliyahandIntegration/Pages/default.aspx"],
             categories=["עולים", "עיריית נתניה", "קליטת עלייה", "תעסוקה", "דיור"], depth=4, pages=300,
             description="Crawl of the aliyah and integration department: information center, rights, employment, "
                         "housing, ulpan, youth."),
    _netanya("עיריית נתניה – אתר: ארנונה", ["Residents/Arnona/CSRC/RPTD/Pages/default.aspx",   # discounts first
                                           "Residents/Arnona/Pages/default.aspx"],
             categories=["ארנונה", "הנחות", "עיריית נתניה"], depth=4, pages=300,
             description="Crawl of the arnona (municipal property tax) section: discounts (incl. olim), payment, "
                         "tax order, forms."),
    _netanya("עיריית נתניה – אתר: חינוך", ["Residents/Education/Pages/default.aspx"],
             categories=["חינוך", "גני ילדים", "בתי ספר", "עיריית נתניה"], depth=3, pages=500,
             description="Crawl of the education section: registration, kindergartens, schools, immigrant pupils."),
    _netanya("עיריית נתניה – אתר: רווחה", ["Residents/Welfare/Pages/default.aspx"],
             categories=["רווחה", "סיוע", "עיריית נתניה"], depth=3, pages=300,
             description="Crawl of the welfare and social security section."),
    _netanya("עיריית נתניה – אתר: שירותים עירוניים",
             ["Pages/Services.aspx", "CityHall/ServicesInnovation/Pages/default.aspx",
              "City/garbagedisposal/Pages/default.aspx", "City/ParkingAndTraffic/Pages/default.aspx",
              "Residents/VeterinaryService/Pages/default.aspx", "City/PublicHealth/Pages/healthcare.aspx"],
             categories=["שירותים עירוניים", "עיריית נתניה"], depth=2, pages=300,
             description="Crawl of municipal services: service centers, 106 hotline, payments, garbage, parking, "
                         "veterinary service, public health."),
    _netanya("עיריית נתניה – אתר באנגלית, צרפתית ורוסית", ["en/Pages/default.aspx", "fr/Pages/default.aspx",
                                                         "RU/Pages/default.aspx"],
             categories=["עיריית נתניה", "עולים"], depth=3, pages=300, languages=("en", "fr", "ru"),
             description="The municipality's English, French and Russian pages."),
    {"name": "gov.il – דפים להעלאה ידנית", "type": "files", "authority_level": 3,
     "jurisdiction": "national", "categories": ["עולים", "זכויות"], "languages": ["he", "en", "es"],
     "description": "gov.il blocks automated access. Save each page in a browser (PDF or HTML) and upload it here:\n"
                    + "\n".join(f"{k} {v}" for k, v in GOV_MANUAL.items()),
     "config": {**RULES}},
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8125")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", help="prefer the prompt or MKS_ADMIN_PASSWORD: a flag ends up in shell history")
    ap.add_argument("--files-dir", default=".", help="where olim-netanya.jsonl is")
    ap.add_argument("--policy", default="significant", choices=["all", "significant", "none"], help="approval policy; review significant changes")
    ap.add_argument("--replace", action="store_true", help="remove every source that is not in this list")
    a = ap.parse_args()
    a.password = a.password or os.environ.get("MKS_ADMIN_PASSWORD") or getpass.getpass(f"{a.user} password: ")
    c = httpx.Client(base_url=a.url, timeout=120)
    tok = c.post("/api/auth/login", json={"username": a.user, "password": a.password}).raise_for_status().json()["token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    existing = {s["name"]: s for s in c.get("/api/admin/sources").raise_for_status().json()}
    if a.replace:
        keep = {spec["name"]: spec["type"] for spec in SOURCES}
        for name, s in existing.items():
            if keep.get(name) != s["type"]:  # not in the list, or same name with a different source type
                c.delete(f"/api/admin/sources/{s['id']}").raise_for_status()
                print(f"removed  #{s['id']} {name}")
        existing = {k: v for k, v in existing.items() if keep.get(k) == v["type"]}
    for spec in SOURCES:
        spec = dict(spec)
        upload = spec.pop("upload", None)
        body = {"collection": "public", "approval_policy": a.policy, **spec}
        if spec["name"] in existing:
            sid = existing[spec["name"]]["id"]
            patch = {k: v for k, v in body.items() if k not in ("type", "collection")}
            c.patch(f"/api/admin/sources/{sid}", json=patch).raise_for_status()
            print(f"updated  #{sid} {spec['name']}")
        else:
            r = c.post("/api/admin/sources", json=body)
            if r.status_code >= 400:
                sys.exit(f"{spec['name']}: {r.text}")
            sid = r.json()["id"]
            print(f"created  #{sid} {spec['name']}")
        if upload:
            path = Path(a.files_dir) / upload
            r = c.post(f"/api/admin/sources/{sid}/files",
                       files=[("files", (upload, path.read_bytes(), "application/json"))]).raise_for_status().json()
            print("         upload:", json.dumps(r["files"], ensure_ascii=False)[:200])
        elif spec["type"] != "files":
            c.post(f"/api/admin/sources/{sid}/sync")


if __name__ == "__main__":
    main()
