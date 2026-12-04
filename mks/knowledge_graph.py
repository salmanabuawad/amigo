"""The municipal knowledge graph shown in the resident app: AMIGO in the centre, the organizations that answer residents
(the 13 organizations of the 2026 rights fair, the Netanya municipality, a generic "official source"), the services each
organization actually has approved knowledge records in, links between organizations that cover the same service, and a
lookup that maps a retrieved source (title, URL, source id) to its organization and service.

Built only from the knowledge itself — no invented departments, services or rules:
  * knowledge/fair-2026/amigo-{municipal,national}.jsonl, the active records (provider, provider_id, category, title, url, contact)
  * knowledge/fair-2026/fair-routing.json (the 13 organizations; booth numbers/locations are NOT verified and never used)
  * the knowledge sources registered in the database (name → organization, website sections by host/path)
The labels in six languages are translations of those names and of the record categories.
Stored as the app setting "knowledge_graph"; generator: deploy/tools/build_knowledge_graph.py."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

LANGS = ("he", "en", "fr", "es", "ru", "am")
ICONS = ("plane", "stethoscope", "briefcase", "graduation", "building", "hands", "coins", "idcard", "shield", "bus", "home",
         "users", "book", "basket", "heart", "car", "doc", "family", "clock", "spark")
SEED_FILE = Path(__file__).resolve().parent / "data" / "knowledge_graph_seed.json"
KB_SNAPSHOT = Path(__file__).resolve().parent / "data" / "fair_kb"
MUNICIPALITY, GENERIC, CENTER = "nt", "src", "amigo"


def _l(he, en, fr, es, ru, am):
    return {"he": he, "en": en, "fr": fr, "es": es, "ru": ru, "am": am}


# organization id → (full name, short name, icon). Hebrew names are the knowledge base's own provider names.
DEPARTMENTS = {
    "01": (_l("משרד העלייה והקליטה", "Ministry of Aliyah and Integration", "Ministère de l’Alya et de l’Intégration", "Ministerio de Aliá e Integración", "Министерство алии и интеграции", "የአሊያና ውህደት ሚኒስቴር"),
           _l("משרד העלייה", "Aliyah Ministry", "Min. de l’Alya", "Min. de Aliá", "Минабсорбции", "የአሊያ ሚኒስቴር"), "plane"),
    "02": (_l("מינהלת הרופאים", "Physicians’ Administration", "Administration des médecins", "Administración de Médicos", "Управление по делам врачей", "የሐኪሞች አስተዳደር"),
           _l("מינהלת הרופאים", "Physicians", "Médecins", "Médicos", "Врачи", "ሐኪሞች"), "stethoscope"),
    "03": (_l("ביזנס IL", "Business IL", "Business IL", "Business IL", "Business IL", "ቢዝነስ IL"),
           _l("ביזנס IL", "Business IL", "Business IL", "Business IL", "Business IL", "ቢዝነስ IL"), "briefcase"),
    "04": (_l("מינהל הסטודנטים", "Student Authority", "Administration des étudiants", "Administración de Estudiantes", "Управление по делам студентов", "የተማሪዎች አስተዳደር"),
           _l("מינהל הסטודנטים", "Students", "Étudiants", "Estudiantes", "Студенты", "ተማሪዎች"), "graduation"),
    "05": (_l("אגף קליטה עירוני", "Municipal Absorption Department", "Service municipal d’intégration", "Departamento Municipal de Absorción", "Городской отдел абсорбции", "የከተማ የውህደት ክፍል"),
           _l("קליטה עירונית", "City absorption", "Intégration (ville)", "Absorción municipal", "Абсорбция (город)", "የከተማ ውህደት"), "building"),
    "06": (_l("מינהל רווחה עירוני", "Municipal Welfare Administration", "Services sociaux municipaux", "Bienestar Social Municipal", "Городской отдел соцобеспечения", "የከተማ ማኅበራዊ ደህንነት"),
           _l("רווחה עירונית", "City welfare", "Services sociaux", "Bienestar", "Соцслужба", "ማኅበራዊ ደህንነት"), "hands"),
    "07": (_l("רשות המסים", "Israel Tax Authority", "Autorité fiscale", "Autoridad Tributaria", "Налоговое управление", "የግብር ባለሥልጣን"),
           _l("רשות המסים", "Tax Authority", "Impôts", "Impuestos", "Налоги", "ግብር"), "coins"),
    "08": (_l("רשות האוכלוסין וההגירה", "Population and Immigration Authority", "Autorité de la population et de l’immigration", "Autoridad de Población e Inmigración", "Управление народонаселения и иммиграции", "የሕዝብና ኢሚግሬሽን ባለሥልጣን"),
           _l("רשות האוכלוסין", "Population Authority", "Population", "Población", "Управление населения", "ሕዝብና ኢሚግሬሽን"), "idcard"),
    "09": (_l("ביטוח לאומי", "National Insurance Institute", "Bituah Leumi (Sécurité sociale)", "Seguro Nacional", "Битуах Леуми", "ብሔራዊ ኢንሹራንስ"),
           _l("ביטוח לאומי", "National Insurance", "Bituah Leumi", "Seguro Nacional", "Битуах Леуми", "ብሔራዊ ኢንሹራንስ"), "shield"),
    "10": (_l("שירות התעסוקה", "Israeli Employment Service", "Service de l’emploi", "Servicio de Empleo", "Служба занятости", "የሥራ ስምሪት አገልግሎት"),
           _l("שירות התעסוקה", "Employment Service", "Emploi", "Empleo", "Служба занятости", "ሥራ ስምሪት"), "briefcase"),
    "11": (_l("משרד התחבורה והבטיחות בדרכים", "Ministry of Transport and Road Safety", "Ministère des Transports et de la Sécurité routière", "Ministerio de Transporte y Seguridad Vial", "Министерство транспорта и безопасности дорожного движения", "የትራንስፖርትና የመንገድ ደህንነት ሚኒስቴር"),
           _l("משרד התחבורה", "Transport", "Transports", "Transporte", "Минтранс", "ትራንስፖርት"), "bus"),
    "12": (_l("מעוף לדיור", "Maof Housing", "Maof Logement", "Maof Vivienda", "Маоф (жильё)", "ማኦፍ መኖሪያ ቤት"),
           _l("מעוף לדיור", "Maof Housing", "Maof", "Maof", "Маоф", "ማኦፍ"), "home"),
    "13": (_l("קליטה מיטיבה", "Klita Meitiva", "Klita Meitiva", "Klita Meitiva", "Клита Меитива", "ክሊታ መይቲቫ"),
           _l("קליטה מיטיבה", "Klita Meitiva", "Klita Meitiva", "Klita Meitiva", "Клита Меитива", "ክሊታ መይቲቫ"), "users"),
    MUNICIPALITY: (_l("עיריית נתניה", "Netanya Municipality", "Mairie de Netanya", "Municipio de Netanya", "Мэрия Нетании", "የናታንያ ማዘጋጃ ቤት"),
                   _l("עיריית נתניה", "Netanya City", "Mairie", "Municipio", "Мэрия", "ማዘጋጃ ቤት"), "building"),
    GENERIC: (_l("מקור רשמי", "Official source", "Source officielle", "Fuente oficial", "Официальный источник", "ይፋዊ ምንጭ"),
              _l("מקור רשמי", "Official source", "Source officielle", "Fuente oficial", "Источник", "ይፋዊ ምንጭ"), "doc"),
}
# knowledge base provider names without a fair organization id
PROVIDER_ALIASES = {"ביטוח לאומי": "09", "עיריית נתניה – רישוי עסקים": MUNICIPALITY}

CATEGORIES = {
    "aliyah": (_l("עלייה וזכאות", "Aliyah & eligibility", "Alya et droits", "Aliá y derechos", "Алия и права", "አሊያና መብቶች"), "plane"),
    "basket": (_l("סל קליטה", "Absorption basket", "Panier d’intégration", "Canasta de absorción", "Корзина абсорбции", "የውህደት ቅርጫት"), "basket"),
    "ulpan": (_l("אולפן", "Ulpan", "Oulpan", "Ulpán", "Ульпан", "ኡልፓን"), "book"),
    "welfare": (_l("רווחה", "Welfare", "Aide sociale", "Bienestar social", "Соцпомощь", "ማኅበራዊ ደህንነት"), "hands"),
    "medical": (_l("רישוי רפואי", "Medical licensing", "Licence médicale", "Licencia médica", "Медицинская лицензия", "የሕክምና ፈቃድ"), "stethoscope"),
    "business": (_l("עסקים", "Business", "Entreprises", "Negocios", "Бизнес", "ንግድ"), "briefcase"),
    "education": (_l("חינוך", "Education", "Éducation", "Educación", "Образование", "ትምህርት"), "graduation"),
    "arnona": (_l("ארנונה", "Arnona (property tax)", "Arnona (taxe locale)", "Arnona (impuesto municipal)", "Арнона", "አርኖና"), "building"),
    "tax": (_l("מיסוי", "Taxes", "Impôts", "Impuestos", "Налоги", "ግብር"), "coins"),
    "population": (_l("מרשם ותיעוד", "Population registry", "État civil", "Registro de población", "Регистрация населения", "የሕዝብ ምዝገባ"), "idcard"),
    "employment": (_l("תעסוקה", "Employment", "Emploi", "Empleo", "Трудоустройство", "ሥራ"), "briefcase"),
    "health": (_l("בריאות", "Health", "Santé", "Salud", "Здоровье", "ጤና"), "heart"),
    "transport": (_l("תחבורה ורישיונות", "Transport & licences", "Transports et permis", "Transporte y licencias", "Транспорт и права", "ትራንስፖርትና ፈቃዶች"), "bus"),
    "housing": (_l("דיור", "Housing", "Logement", "Vivienda", "Жильё", "መኖሪያ ቤት"), "home"),
    "family": (_l("משפחה", "Family", "Famille", "Familia", "Семья", "ቤተሰብ"), "family"),
    "students": (_l("סטודנטים", "Students", "Étudiants", "Estudiantes", "Студенты", "ተማሪዎች"), "graduation"),
    "elderly": (_l("אזרחים ותיקים", "Senior citizens", "Seniors", "Personas mayores", "Пожилые", "አረጋውያን"), "clock"),
    "community": (_l("קהילה", "Community", "Communauté", "Comunidad", "Община", "ማኅበረሰብ"), "users"),
    "maternity": (_l("לידה", "Maternity", "Maternité", "Maternidad", "Материнство", "ወሊድ"), "heart"),
    "national_insurance": (_l("קצבאות", "Benefits", "Prestations", "Prestaciones", "Пособия", "ጥቅማ ጥቅሞች"), "shield"),
    "disability": (_l("נכות", "Disability", "Handicap", "Discapacidad", "Инвалидность", "አካል ጉዳተኝነት"), "shield"),
    "parking": (_l("חניה", "Parking", "Stationnement", "Estacionamiento", "Парковка", "መኪና ማቆሚያ"), "car"),
    "unemployment": (_l("אבטלה", "Unemployment", "Chômage", "Desempleo", "Безработица", "ሥራ አጥነት"), "briefcase"),
    "driving": (_l("נהיגה", "Driving", "Conduite", "Conducción", "Вождение", "መንዳት"), "car"),
    "general": (_l("מידע כללי", "General information", "Informations générales", "Información general", "Общая информация", "አጠቃላይ መረጃ"), "doc"),
    "services": (_l("שירותים עירוניים", "City services", "Services municipaux", "Servicios municipales", "Городские услуги", "የከተማ አገልግሎቶች"), "building"),
}

# the Netanya municipal website: area by path (website sections registered as knowledge sources)
NETANYA_PATHS = [
    ("/residents/arnona", MUNICIPALITY, "arnona"),
    ("/residents/aliyahandintegration", "05", "aliyah"),
    ("/aliyahandintegration", "05", "aliyah"),
    ("/residents/welfare", "06", "welfare"),
    ("/residents/education", MUNICIPALITY, "education"),
    ("/city/parkingandtraffic", MUNICIPALITY, "parking"),
    ("/", MUNICIPALITY, "services"),
]
SHARED_HOSTS = {"www.gov.il", "gov.il"}   # many ministries: never mapped by host alone


def norm_url(url: str | None) -> str:
    if not url:
        return ""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    path = p.path.rstrip("/") or "/"
    return f"{(p.hostname or '').lower()}{path}{'?' + p.query if p.query else ''}"


def norm_title(t: str | None) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip()


def _dept_of(rec: dict) -> str | None:
    pid = rec.get("provider_id")
    if pid in DEPARTMENTS:
        return pid
    return PROVIDER_ALIASES.get(str(rec.get("provider") or "").strip())


def load_inputs(root: Path) -> tuple[list[dict], dict]:
    """(records, routing) from a repository checkout (or the packaged snapshot: records.jsonl + fair-routing.json)."""
    active = root / "knowledge/fair-2026"
    files = [active / f"amigo-{kind}.jsonl" for kind in ("municipal", "national")]
    if all(p.exists() for p in files) and (active / "fair-routing.json").exists():
        records = [json.loads(line) for p in files for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
        return records, json.loads((active / "fair-routing.json").read_text(encoding="utf-8"))
    cands = [(root / "knowledge/fair-2026-complete/out/all-records.jsonl", root / "knowledge/fair-2026/fair-routing.json"),
             (root / "all-records.jsonl", root / "fair-routing.json")]
    for rec_p, route_p in cands:
        if rec_p.exists() and route_p.exists():
            recs = [json.loads(x) for x in rec_p.read_text(encoding="utf-8").splitlines() if x.strip()]
            return recs, json.loads(route_p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"knowledge records not found under {root}")


def write_snapshot(records: list[dict], routing: dict, dest: Path = KB_SNAPSHOT) -> Path:
    """The packaged snapshot that `regenerate` reads: all-records.jsonl + fair-routing.json (git ignores it; it is
    written by deploy/tools/build_knowledge_graph.py and by deploy/pc/install_pc.sh into the installed app)."""
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "all-records.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    (dest / "fair-routing.json").write_text(json.dumps(routing, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return dest


def build(records: list[dict], routing: dict, sources: list[dict] | None = None) -> dict:
    """The graph config. `sources`: [{id, name, type, config}] from the database (optional)."""
    fair_ids = {p["id"] for p in routing.get("providers", [])}
    per_dept: dict[str, Counter] = defaultdict(Counter)
    by_title: dict[str, str] = {}
    by_url: dict[str, list[str]] = defaultdict(list)
    by_record: dict[str, str] = {}
    contacts: list[str] = []
    contact_ix: dict[str, int] = {}
    title_contact: dict[str, int] = {}
    unmapped = 0
    for r in records:
        d = _dept_of(r)
        cat = str(r.get("category") or "general").strip() or "general"
        if d is None:
            unmapped += 1
            continue
        per_dept[d][cat] += 1
        sid = f"{d}:{cat}"
        t = norm_title(r.get("title"))
        if t:
            by_title[t] = sid
        u = norm_url(r.get("url"))
        if u and sid not in by_url[u]:
            by_url[u].append(sid)
        if r.get("id"):
            by_record[str(r["id"])] = sid
        c = str(r.get("contact") or "").strip()
        if c and t:
            if c not in contact_ix:
                contact_ix[c] = len(contacts)
                contacts.append(c)
            title_contact[t] = contact_ix[c]

    # hosts whose records all (≥90 %) belong to one organization (not the shared gov.il portal)
    host_dept: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        d = _dept_of(r)
        h = (urlsplit(r.get("url") or "").hostname or "").lower()
        if d and h:
            host_dept[h][d] += 1
    hosts = []
    for h, cnt in sorted(host_dept.items()):
        d, n = cnt.most_common(1)[0]
        if h in SHARED_HOSTS or h.endswith("netanya.muni.il") or n / sum(cnt.values()) < 0.9:
            continue
        hosts.append({"host": h, "path": "/", "department": d, "service": None})
    for path, d, cat in NETANYA_PATHS:
        hosts.append({"host": "www.netanya.muni.il", "path": path, "department": d, "service": f"{d}:{cat}"})
        per_dept[d].setdefault(cat, 0)
    hosts.sort(key=lambda x: (x["host"], -len(x["path"])))

    # knowledge sources: the organization named in the source's name (e.g. "ביטוח לאומי – עולים חדשים")
    by_source: dict[str, str] = {}
    for s in sources or []:
        name = str(s.get("name") or "")
        for d, (full, short, _) in DEPARTMENTS.items():
            if d == GENERIC:
                continue
            if full["he"] in name or (d == "11" and "משרד התחבורה" in name) or (d == MUNICIPALITY and "עיריית נתניה" in name):
                by_source[str(s["id"])] = d
                break

    departments = []
    for d, (full, short, icon) in DEPARTMENTS.items():
        if d == GENERIC:
            departments.append({"id": d, "kind": "generic", "labels": full, "short": short, "icon": icon, "records": 0})
            continue
        if d not in fair_ids and d != MUNICIPALITY:
            continue
        departments.append({"id": d, "kind": "fair" if d in fair_ids else "municipality", "labels": full, "short": short,
                            "icon": icon, "records": sum(per_dept[d].values())})
    services = []
    for d in [x["id"] for x in departments]:
        for cat, n in sorted(per_dept[d].items(), key=lambda kv: (-kv[1], kv[0])):
            labels, icon = CATEGORIES.get(cat, (_l(cat, cat, cat, cat, cat, cat), "doc"))
            services.append({"id": f"{d}:{cat}", "department": d, "category": cat, "labels": labels, "icon": icon, "records": n})
    # cross-links: the same service covered by several organizations (a chain, to keep the drawing light)
    by_cat: dict[str, list[str]] = defaultdict(list)
    for s in services:
        by_cat[s["category"]].append(s["id"])
    links = []
    for cat, ids in sorted(by_cat.items()):
        for a, b in zip(ids, ids[1:]):
            links.append({"source": a, "target": b, "kind": "shared", "category": cat})

    total = len(records)
    url_ok = sum(1 for r in records if _dept_of(r) and len(by_url.get(norm_url(r.get("url")), [])) == 1)
    return {
        "version": 1,
        "center": {"id": CENTER, "labels": {k: "AMIGO" for k in LANGS}},
        "event": {k: routing.get(k) for k in ("event_date", "venue", "hours") if routing.get(k)},
        "departments": departments,
        "services": services,
        "links": links,
        "lookup": {"byTitle": by_title, "byUrl": dict(by_url), "byRecord": by_record, "hosts": hosts, "bySource": by_source,
                   "titleContact": title_contact, "contacts": contacts},
        "stats": {"records": total, "mapped_records": total - unmapped, "unmapped_records": unmapped,
                  "urls": len({norm_url(r.get('url')) for r in records if r.get('url')}),
                  "records_with_unique_url_mapping": url_ok, "services": len(services), "links": len(links)},
    }


def map_source(graph: dict, *, url: str | None = None, title: str | None = None, source_id: int | str | None = None,
               category: str | None = None) -> dict:
    """{department, service, via}: title → URL → host/path → source name → generic "official source"."""
    lk = graph.get("lookup") or {}
    svc_ids = {s["id"] for s in graph.get("services", [])}
    dept = lambda sid: sid.split(":", 1)[0]  # noqa: E731
    t = norm_title(title)
    if t and t in (lk.get("byTitle") or {}):
        s = lk["byTitle"][t]
        return {"department": dept(s), "service": s, "via": "title"}
    u = norm_url(url)
    if u and u in (lk.get("byUrl") or {}):
        cands = lk["byUrl"][u]
        s = next((c for c in cands if category and c.endswith(":" + category)), cands[0])
        return {"department": dept(s), "service": s, "via": "url"}
    if u:
        host, _, rest = u.partition("/")
        path = ("/" + rest).lower()
        for hr in lk.get("hosts") or []:
            if host == hr["host"] and path.startswith(hr["path"].lower()):
                s = hr.get("service")
                if not s and category and f"{hr['department']}:{category}" in svc_ids:
                    s = f"{hr['department']}:{category}"
                return {"department": hr["department"], "service": s, "via": "host"}
    if source_id is not None and str(source_id) in (lk.get("bySource") or {}):
        d = lk["bySource"][str(source_id)]
        s = f"{d}:{category}" if category and f"{d}:{category}" in svc_ids else None
        return {"department": d, "service": s, "via": "source"}
    return {"department": GENERIC, "service": None, "via": "generic"}


def validate(value: dict) -> dict:
    """Admin edits: structure, ids, icons and labels; the lookup is kept as given (regenerate rebuilds it)."""
    if not isinstance(value, dict):
        raise ValueError("the graph must be a JSON object")
    if len(json.dumps(value, ensure_ascii=False)) > 3_000_000:
        raise ValueError("graph too large")
    deps, seen = [], set()
    for d in value.get("departments") or []:
        did = str(d.get("id") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", did) or did in seen:
            raise ValueError(f"invalid or duplicate department id {did!r}")
        seen.add(did)
        labels = {k: str(v).strip()[:120] for k, v in (d.get("labels") or {}).items() if k in LANGS and str(v).strip()}
        short = {k: str(v).strip()[:40] for k, v in (d.get("short") or {}).items() if k in LANGS and str(v).strip()}
        if "he" not in labels:
            raise ValueError(f"{did}: a Hebrew label is required")
        icon = d.get("icon") or "building"
        if icon not in ICONS:
            raise ValueError(f"{did}: icon must be one of {', '.join(ICONS)}")
        deps.append({"id": did, "kind": str(d.get("kind") or "fair")[:20], "labels": labels, "short": short or labels,
                     "icon": icon, "records": int(d.get("records") or 0)})
    if not deps:
        raise ValueError("at least one department")
    svcs, sseen = [], set()
    for s in value.get("services") or []:
        sid = str(s.get("id") or "").strip()
        if not sid or sid in sseen or len(sid) > 60:
            raise ValueError(f"invalid or duplicate service id {sid!r}")
        if s.get("department") not in seen:
            raise ValueError(f"{sid}: unknown department {s.get('department')!r}")
        sseen.add(sid)
        labels = {k: str(v).strip()[:120] for k, v in (s.get("labels") or {}).items() if k in LANGS and str(v).strip()}
        if "he" not in labels:
            raise ValueError(f"{sid}: a Hebrew label is required")
        icon = s.get("icon") or "doc"
        if icon not in ICONS:
            raise ValueError(f"{sid}: icon must be one of {', '.join(ICONS)}")
        svcs.append({"id": sid, "department": s["department"], "category": str(s.get("category") or "")[:40], "labels": labels,
                     "icon": icon, "records": int(s.get("records") or 0)})
    links = []
    for ln in value.get("links") or []:
        if ln.get("source") in sseen and ln.get("target") in sseen and ln.get("source") != ln.get("target"):
            links.append({"source": ln["source"], "target": ln["target"], "kind": str(ln.get("kind") or "shared")[:20],
                          "category": str(ln.get("category") or "")[:40]})
    out = {**value, "departments": deps, "services": svcs, "links": links}
    out["lookup"] = value.get("lookup") if isinstance(value.get("lookup"), dict) else {}
    out.setdefault("version", 1)
    out.setdefault("center", {"id": CENTER, "labels": {k: "AMIGO" for k in LANGS}})
    return out


def seed() -> dict:
    """The generator's output shipped with the package (the setting's default)."""
    try:
        return json.loads(SEED_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "center": {"id": CENTER, "labels": {k: "AMIGO" for k in LANGS}}, "departments": [],
                "services": [], "links": [], "lookup": {}}


def regenerate(db) -> dict:
    """Rebuild from the knowledge base snapshot shipped with the package (or MKS_KNOWLEDGE_DIR) and the sources in the DB."""
    import os

    from sqlalchemy import select

    from .models import KnowledgeSource

    root = Path(os.environ.get("MKS_KNOWLEDGE_DIR") or KB_SNAPSHOT)
    repo = Path(__file__).resolve().parents[1]
    if not os.environ.get("MKS_KNOWLEDGE_DIR") and not (root / "all-records.jsonl").exists() \
            and (repo / "knowledge/fair-2026").exists():
        root = repo   # a repository checkout (development, tests): the snapshot is only written at install
    records, routing = load_inputs(root)
    sources = [{"id": s.id, "name": s.name, "type": getattr(s.type, "value", s.type), "config": s.config or {}}
               for s in db.scalars(select(KnowledgeSource).where(KnowledgeSource.removed_at.is_(None)))]
    return build(records, routing, sources)
