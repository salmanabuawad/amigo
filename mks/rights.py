"""The rights-providers registry: who provides which rights, and which providers a resident's question is about.

Source: AMIGO_RIGHTS_PROVIDERS.json (received 2026-12-03, status "proposed_unverified"), shipped verbatim as
mks/data/rights_providers.json, and mks/data/rights_domains.json: the 15 rights domains that group the services that
file lists. Nothing else feeds it — not the older knowledge base, not the web.

Governance (enforced here, not only in the portal):
  * every entitlement on a domain–provider link is an exact phrase of that provider's services_summary_he: nothing is
    invented, and an administrator's new link must quote the summary too;
  * a supporting organization (the file's secondary_entities_he) is never a granting provider: it can only "assist";
  * missing source and verification fields stay empty (null) — never filled in, never shown as verified;
  * a question is routed only when its words point to a domain; otherwise nothing is highlighted;
  * routing is not eligibility: the resident app always says so;
  * translations come from the local AI model only, are cached per Hebrew text, and an administrator approves them.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base

log = logging.getLogger("mks.rights")

LANGS = ("he", "en", "fr", "es", "ru", "am")
DATA = Path(__file__).resolve().parent / "data"
PROVIDERS_FILE = DATA / "rights_providers.json"
DOMAINS_FILE = DATA / "rights_domains.json"
ROLES = ("grants", "assists")
KINDS = ("provider", "supporting")
SUPPORTING_GROUP = "supporting"
CENTER = {"he": "אמיגו נתניה", "en": "AMIGO NETANYA"}
_J = JSONB().with_variant(JSON(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RightsGroup(Base):
    __tablename__ = "rights_groups"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_he: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)


class RightsProvider(Base):
    __tablename__ = "rights_providers"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_he: Mapped[str] = mapped_column(String(200))
    services_summary_he: Mapped[str] = mapped_column(Text, default="")
    group: Mapped[str] = mapped_column(String(40), index=True)
    parent_id: Mapped[str | None] = mapped_column(String(40), nullable=True)     # a provider id or a group id
    parent_name_he: Mapped[str | None] = mapped_column(String(200), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="provider")          # provider | supporting
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    verification_status: Mapped[str] = mapped_column(String(40), default="pending")
    official_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[str | None] = mapped_column(String(40), nullable=True)  # as given (a date), never invented
    position: Mapped[int] = mapped_column(Integer, default=0)
    origin: Mapped[str] = mapped_column(String(40), default="file")            # file | admin
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RightsDomain(Base):
    __tablename__ = "rights_domains"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_he: Mapped[str] = mapped_column(String(200))
    keywords: Mapped[dict] = mapped_column(_J, default=dict)                   # {lang: [words]} — routing only
    position: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RightsLink(Base):
    __tablename__ = "rights_links"
    __table_args__ = (UniqueConstraint("domain_id", "provider_id", name="uq_rights_link"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    domain_id: Mapped[str] = mapped_column(ForeignKey("rights_domains.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("rights_providers.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="grants")            # grants | assists
    entitlements_he: Mapped[list] = mapped_column(_J, default=list)            # phrases of the provider's summary
    position: Mapped[int] = mapped_column(Integer, default=0)
    origin: Mapped[str] = mapped_column(String(40), default="file")
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RightsTranslation(Base):
    """One Hebrew text in one language. Keyed by the Hebrew text itself, so an edited name is simply untranslated."""
    __tablename__ = "rights_translations"
    src_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    lang: Mapped[str] = mapped_column(String(8), primary_key=True)
    src_he: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="machine")         # machine | approved
    engine: Mapped[str] = mapped_column(String(120), default="")
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def src_hash(he: str) -> str:
    return hashlib.sha256(unicodedata.normalize("NFC", he.strip()).encode()).hexdigest()


# ------------------------------------------------------------------------------------------ the shipped files
def load_files() -> tuple[dict, dict]:
    return (json.loads(PROVIDERS_FILE.read_text(encoding="utf-8")), json.loads(DOMAINS_FILE.read_text(encoding="utf-8")))


def supporting_id(i: int) -> str:
    return f"support_{i + 1:02d}"


def check_files(providers: dict | None = None, domains: dict | None = None) -> list[str]:
    """Everything wrong with the two files, as sentences; empty when they are consistent."""
    if providers is None or domains is None:
        providers, domains = load_files()
    errors: list[str] = []
    ids = [p["id"] for p in providers["providers"]]
    if len(set(ids)) != len(ids):
        errors.append("providers: duplicate id")
    groups = {g["id"] for g in providers["groups"]}
    by_id = {p["id"]: p for p in providers["providers"]}
    for p in providers["providers"]:
        if p.get("group") not in groups:
            errors.append(f"provider {p['id']}: unknown group {p.get('group')!r}")
        par = p.get("parent_id")
        if par and par not in by_id and par not in groups:
            errors.append(f"provider {p['id']}: parent {par!r} is neither a provider nor a group")
    dids = [d["id"] for d in domains["domains"]]
    if len(set(dids)) != len(dids):
        errors.append("domains: duplicate id")
    linked = set()
    for d in domains["domains"]:
        for ln in d["links"]:
            p = by_id.get(ln["provider"])
            if p is None:
                errors.append(f"domain {d['id']}: unknown provider {ln['provider']!r}")
                continue
            linked.add(p["id"])
            if ln.get("role") not in ROLES:
                errors.append(f"domain {d['id']}/{p['id']}: role must be grants or assists")
            for e in ln.get("entitlements_he") or []:
                if e not in p.get("services_summary_he", ""):
                    errors.append(f"domain {d['id']}/{p['id']}: '{e}' is not in the provider's services summary")
        for lang in d.get("keywords", {}):
            if lang not in LANGS:
                errors.append(f"domain {d['id']}: keywords for unknown language {lang!r}")
    allowed = set(ids) | {supporting_id(i) for i in range(len(providers.get("secondary_entities_he") or []))} | \
        {"g:" + g for g in groups}
    for code, pid in (domains.get("organization_codes") or {}).items():
        if pid not in allowed:
            errors.append(f"organization code {code}: unknown provider {pid!r}")
    for o in domains.get("organization_overrides") or []:
        if o.get("provider") not in allowed:
            errors.append(f"organization override {o}: unknown provider")
    for pid in ids:
        if pid not in linked:
            errors.append(f"provider {pid} is in no rights domain")
    return errors


# ------------------------------------------------------------------------------------------ seeding
def seed(db: Session) -> dict:
    """Create what the files have and the database does not. Never changes or re-enables an existing row (the
    administrators' edits win); a link removed by an administrator stays removed only if its domain or provider is
    gone, so to hide a link set its provider or domain disabled."""
    providers, domains = load_files()
    errs = check_files(providers, domains)
    if errs:
        raise ValueError("rights files: " + "; ".join(errs))
    made = {"groups": 0, "providers": 0, "supporting": 0, "domains": 0, "links": 0}
    have_g = set(db.scalars(select(RightsGroup.id)))
    for i, g in enumerate(providers["groups"]):
        if g["id"] not in have_g:
            db.add(RightsGroup(id=g["id"], name_he=g["name_he"], position=i))
            made["groups"] += 1
    if SUPPORTING_GROUP not in have_g:
        db.add(RightsGroup(id=SUPPORTING_GROUP, name_he="גופים מסייעים", position=99))
        made["groups"] += 1
    db.flush()
    have_p = set(db.scalars(select(RightsProvider.id)))
    for i, p in enumerate(providers["providers"]):
        if p["id"] in have_p:
            continue
        db.add(RightsProvider(
            id=p["id"], name_he=p["name_he"], services_summary_he=p.get("services_summary_he") or "", group=p["group"],
            parent_id=p.get("parent_id"), parent_name_he=p.get("parent_name_he"), kind="provider",
            verification_status=p.get("verification_status") or "pending", official_source_url=p.get("official_source_url"),
            verified_at=p.get("verified_at"), position=i))
        made["providers"] += 1
    for i, name in enumerate(providers.get("secondary_entities_he") or []):
        sid = supporting_id(i)
        if sid in have_p:
            continue
        db.add(RightsProvider(id=sid, name_he=name, services_summary_he="", group=SUPPORTING_GROUP, kind="supporting",
                              verification_status="pending", position=100 + i))
        made["supporting"] += 1
    db.flush()
    # the domains are the knowledge base's navigation: one no longer in the file is removed (with its links)
    file_ids = {d["id"] for d in domains["domains"]}
    for old in db.scalars(select(RightsDomain).where(RightsDomain.id.not_in(file_ids))):
        for ln in db.scalars(select(RightsLink).where(RightsLink.domain_id == old.id)):
            db.delete(ln)
        db.delete(old)
        made["removed_domains"] = made.get("removed_domains", 0) + 1
    db.flush()
    have_d = set(db.scalars(select(RightsDomain.id)))
    have_l = {(a, b) for a, b in db.execute(select(RightsLink.domain_id, RightsLink.provider_id))}
    for i, d in enumerate(domains["domains"]):
        if d["id"] not in have_d:
            db.add(RightsDomain(id=d["id"], name_he=d["name_he"], keywords=d.get("keywords") or {}, position=i))
            made["domains"] += 1
            db.flush()
            for j, ln in enumerate(d["links"]):
                if (d["id"], ln["provider"]) in have_l:
                    continue
                db.add(RightsLink(domain_id=d["id"], provider_id=ln["provider"], role=ln["role"],
                                  entitlements_he=list(ln.get("entitlements_he") or []), position=j))
                made["links"] += 1
    db.flush()
    return made


# ------------------------------------------------------------------------------------------ routing
_HEB = "֐-׿"
_HEB_PREFIX = "[והבלמשכ]{0,2}"


def norm(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "").casefold()
    t = t.replace("’", "'").replace("״", '"').replace("׳", "'")
    t = re.sub(r"[֑-ׇ]", "", t)       # Hebrew vowel points
    return re.sub(r"\s+", " ", t).strip()


def _pattern(word: str) -> re.Pattern:
    w = norm(word)
    if re.match(f"[{_HEB}]", w):
        # Hebrew: a word may carry one or two prefix letters (ו, ה, ב, ל, מ, ש, כ)
        return re.compile(f"(?<![{_HEB}]){_HEB_PREFIX}{re.escape(w)}")
    if re.match(r"[\w]", w) and not re.match("[ሀ-፿]", w):
        return re.compile(rf"(?<!\w){re.escape(w)}")      # Latin / Cyrillic: from the start of a word (a stem)
    return re.compile(re.escape(w))                         # Amharic (Ge'ez): anywhere


class Router:
    """Question → rights domains, from the domains' keywords (any language: residents mix languages).
    Every domain with a matching word counts (strongest first, at most three), except one whose words all sit inside
    a longer phrase of another domain, so a specific phrase ("municipal tax") wins over a generic word in it ("tax")."""

    def __init__(self, domains: list[dict], general: dict[str, list[str]]):
        self.domains = [(d["id"], [(_pattern(w), len(norm(w))) for ws in (d.get("keywords") or {}).values() for w in ws if norm(w)])
                        for d in domains]
        self.general = [_pattern(w) for ws in general.values() for w in ws if norm(w)]

    def route(self, question: str, max_domains: int = 3) -> dict:
        q = norm(question)
        if not q:
            return {"kind": "none", "domains": []}
        found: list[tuple[str, list[tuple[int, int]]]] = []
        for did, pats in self.domains:
            spans: list[tuple[int, int]] = []
            for p, n in pats:
                for m in p.finditer(q):
                    s, e = m.end() - n, m.end()
                    if not any(a <= s and e <= b for a, b in spans):     # a word inside a longer match counts once
                        spans = [(a, b) for a, b in spans if not (s <= a and b <= e)] + [(s, e)]
            if spans:
                found.append((did, spans))
        # a domain whose every matched word lies inside another domain's longer match is not meant
        # ("налог" inside "муниципальный налог")
        keep = []
        for did, spans in found:
            others = [sp for d2, sps in found if d2 != did for sp in sps]
            if not all(any(a <= s and e <= b and (b - a) > (e - s) for a, b in others) for s, e in spans):
                keep.append((sum(e - s for s, e in spans), did))
        if keep:
            keep.sort(key=lambda x: -x[0])
            return {"kind": "domains", "domains": [d for _, d in keep][:max_domains]}
        if any(p.search(q) for p in self.general):
            return {"kind": "general", "domains": []}
        return {"kind": "none", "domains": []}


def router_for(db: Session) -> Router:
    _, files = load_files()
    doms = [{"id": d.id, "keywords": d.keywords or {}} for d in
            db.scalars(select(RightsDomain).where(RightsDomain.enabled.is_(True)).order_by(RightsDomain.position))]
    return Router(doms, files.get("general_patterns") or {})


# ------------------------------------------------------------------------------------------ the question bank
QUESTIONS_FILE = DATA / "rights_questions.json"
_TOKEN = re.compile(r"[\wሀ-፿]+", re.U)
_STOP = {"את", "של", "על", "עם", "אני", "יש", "לי", "מה", "איך", "האם", "זה", "אם", "או", "גם", "כל", "לא", "the", "a", "an", "of",
         "to", "in", "for", "and", "or", "is", "are", "do", "can", "i", "my", "me", "what", "how", "le", "la", "les", "de", "des",
         "du", "et", "un", "une", "je", "el", "los", "las", "y", "en", "mi", "que", "qué", "и", "в", "на", "я", "мне", "как", "что"}


def _tokens(text: str) -> list[str]:
    out = []
    for w in _TOKEN.findall(norm(text)):
        if w in _STOP or len(w) < 2:
            continue
        if re.match(f"[{_HEB}]", w):
            out.append(w)
            if len(w) > 3 and w[0] in "והבלמשכ":
                out.append(w[1:])              # the word without its prefix letter
        elif re.match("[ሀ-፿]", w):
            out.append(w[:4])
        else:
            out.append(w[:6])                  # a crude stem: start of the word (Latin, Cyrillic)
    return out


class QuestionBank:
    """Nearest questions of the corpus's question bank (TF-IDF cosine over its five languages and variations).
    A candidate generator only: the caller decides how sure it must be."""

    def __init__(self, data: dict):
        import math
        from collections import Counter, defaultdict

        self.questions = {q["id"]: q for q in data["questions"]}
        docs: list[tuple[str, Counter]] = []
        for q in data["questions"]:
            for texts in q["texts"].values():
                for t in texts:
                    c = Counter(_tokens(t))
                    if c:
                        docs.append((q["id"], c))
        df: Counter = Counter()
        for _, c in docs:
            df.update(c.keys())
        n = len(docs)
        self.idf = {t: math.log((n + 1) / (k + 0.5)) for t, k in df.items()}
        self.index: dict[str, list[tuple[int, float]]] = defaultdict(list)
        self.doc_q: list[str] = []
        for i, (qid, c) in enumerate(docs):
            vec = {t: (1 + math.log(k)) * self.idf[t] for t, k in c.items()}
            norm_ = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            for t, v in vec.items():
                self.index[t].append((i, v / norm_))
            self.doc_q.append(qid)

    def search(self, text: str, k: int = 5) -> list[tuple[str, float]]:
        import math
        from collections import Counter, defaultdict

        c = Counter(_tokens(text))
        vec = {t: (1 + math.log(n)) * self.idf[t] for t, n in c.items() if t in self.idf}
        if len({t.lstrip("והבלמשכ") for t in vec}) < 2:     # one known word is not enough to recognise a question
            return []
        nq = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        scores: dict[int, float] = defaultdict(float)
        for t, v in vec.items():
            for i, w in self.index[t]:
                scores[i] += v / nq * w
        best: dict[str, float] = {}
        for i, s in scores.items():
            q = self.doc_q[i]
            if s > best.get(q, 0):
                best[q] = s
        return sorted(best.items(), key=lambda x: -x[1])[:k]


_bank: QuestionBank | None = None


def bank() -> QuestionBank | None:
    global _bank
    if _bank is None and QUESTIONS_FILE.exists():
        _bank = QuestionBank(json.loads(QUESTIONS_FILE.read_text(encoding="utf-8")))
    return _bank


SURE, LIKELY = 0.55, 0.45     # bank similarity: the question itself / its domain (by the top matches' votes)


# ------------------------------------------------------------------------------------------ semantic matching (GPU)
SEM_SURE, SEM_DOMAIN, SEM_AGREE = 0.80, 0.72, 3   # bge-m3 cosine: the question itself / a domain most neighbours share


class SemanticBank:
    """The question bank matched by meaning: bge-m3 (the knowledge base's own embedding model) converted to CTranslate2
    and run on the PC's GPU (int8 weights, ~0.6 GB; CPU when the GPU has no room). Works across languages — also
    Russian, which the bank lacks. The bank's vectors are computed once (≈30 s on the GPU) and cached on disk."""

    def __init__(self, data: dict, model_dir: Path, device: str, cache_dir: Path):
        import numpy as np
        import ctranslate2
        from tokenizers import Tokenizer

        self.np, self.ct2 = np, ctranslate2
        self.tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tok.enable_truncation(128)
        try:
            self.enc = ctranslate2.Encoder(str(model_dir), device=device, compute_type="int8_float16" if device == "cuda" else "int8")
            self.device = device
        except RuntimeError as e:                      # no room on the GPU (or no GPU): the CPU, slower but the same model
            log.warning("rights encoder on %s failed (%s); using the CPU", device, e)
            self.enc = ctranslate2.Encoder(str(model_dir), device="cpu", compute_type="int8")
            self.device = "cpu"
        self.questions = {q["id"]: q for q in data["questions"]}
        texts, self.qids = [], []
        for q in data["questions"]:
            for ts in q["texts"].values():
                for t in ts:
                    texts.append(t)
                    self.qids.append(q["id"])
        key = hashlib.sha256(("\n".join(texts) + str(model_dir)).encode()).hexdigest()[:16]
        cache = cache_dir / f"rights_bank_{key}.npy"
        if cache.exists():
            self.vecs = np.load(cache)
        else:
            self.vecs = self.embed(texts)
            cache_dir.mkdir(parents=True, exist_ok=True)
            np.save(cache, self.vecs)
        self.vecs32 = self.vecs.astype(np.float32)

    def embed(self, texts: list[str], batch: int = 32):
        np, ct2 = self.np, self.ct2
        out = []
        for i in range(0, len(texts), batch):
            ids = [e.ids for e in self.tok.encode_batch(texts[i:i + batch])]
            h = np.array(self.enc.forward_batch(ids).last_hidden_state.to_device(ct2.Device.cpu)).astype(np.float32)[:, 0, :]
            out.append(h / np.linalg.norm(h, axis=1, keepdims=True))
        return np.vstack(out).astype(np.float16)

    def search(self, text: str, k: int = 5) -> list[tuple[str, float]]:
        if not text.strip():
            return []
        s = self.vecs32 @ self.embed([text])[0].astype(self.np.float32)
        best: dict[str, float] = {}
        for i in self.np.argsort(-s)[:12 * k]:
            q = self.qids[i]
            if q not in best:
                best[q] = float(s[i])
                if len(best) == k:
                    break
        return list(best.items())


_sem: SemanticBank | None = None
_sem_state = "not loaded"


def semantic_bank() -> SemanticBank | None:
    """The GPU matcher once it is ready (loaded in the background at start-up); None until then, in tests, or when
    the converted model is missing — the word-based bank is used meanwhile."""
    return _sem


def load_semantic(block: bool = True) -> str:
    global _sem, _sem_state
    import os

    from .config import get_settings

    s = get_settings()
    model_dir = Path(os.environ.get("MKS_RIGHTS_ENCODER_DIR") or Path.home() / ".local/share/amigo-kms/models/bge-m3-ct2")
    if s.is_test or os.environ.get("MKS_RIGHTS_SEMANTIC", "on") == "off":
        _sem_state = "off"
        return _sem_state
    if not (model_dir / "model.bin").exists():
        _sem_state = f"no model at {model_dir}"
        return _sem_state
    if _sem is not None or _sem_state == "loading":
        return _sem_state
    _sem_state = "loading"

    def go():
        global _sem, _sem_state
        try:
            data = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
            sb = SemanticBank(data, model_dir, os.environ.get("MKS_RIGHTS_DEVICE", "cuda"), Path(s.storage_dir) / "cache")
            _sem, _sem_state = sb, f"ready ({sb.device})"
        except Exception as e:  # noqa: BLE001 - the word-based bank keeps working
            log.exception("rights semantic matcher failed")
            _sem_state = f"failed: {e}"

    if block:
        go()
    else:
        import threading
        threading.Thread(target=go, daemon=True, name="rights-semantic").start()
    return _sem_state


def organization_provider(code: str | None, domain: str | None, category: str | None, files: dict) -> str | None:
    """The registry provider of a question-bank organization code, or None (not every organization is in the registry)."""
    if not code:
        return None
    for o in files.get("organization_overrides") or []:
        if o["code"] != code:
            continue
        if "domain" in o and o["domain"] != domain:
            continue
        cats = o.get("categories") or ([o["category"]] if "category" in o else None)
        if cats is not None and category not in cats:
            continue
        return o["provider"]
    return (files.get("organization_codes") or {}).get(code)


def route_question(db: Session, question: str, answer: str = "") -> dict:
    """Question → {kind, domains, providers: [{provider, role, entitlements_he}], match}. Providers come from the bank
    question the resident's words match (its responsible organization grants, the additional ones assist), or else
    from the domain's links. Nothing is returned without a match: no provider is forced."""
    _, files = load_files()
    live = {p.id: p for p in db.scalars(select(RightsProvider).where(RightsProvider.enabled.is_(True)))}
    doms = {d.id: d for d in db.scalars(select(RightsDomain).where(RightsDomain.enabled.is_(True)))}
    links = list(db.scalars(select(RightsLink)))
    groups = {g.id for g in db.scalars(select(RightsGroup))}

    def domain_providers(did: str) -> list[dict]:
        return [{"provider": ln.provider_id, "role": ln.role, "entitlements_he": list(ln.entitlements_he or [])}
                for ln in sorted(links, key=lambda x: x.position) if ln.domain_id == did and ln.provider_id in live
                and live[ln.provider_id].kind == "provider"]

    def ok_provider(pid: str | None) -> bool:
        return bool(pid) and (pid in live or (pid.startswith("g:") and pid[2:] in groups))

    def from_bank_question(q: dict) -> list[dict]:
        out: list[dict] = []
        did = q.get("domain")
        org = q.get("organization") or {}
        if org.get("status") != "unverified":
            pid = organization_provider(org.get("code"), did, q.get("category"), files)
            if ok_provider(pid):
                p = live.get(pid)
                supporting = p is not None and p.kind == "supporting"
                svc = q.get("service") or {}
                ents = [svc["he"]] if svc.get("he") and svc.get("verified_in_research") else \
                    next((x["entitlements_he"] for x in domain_providers(did or "") if x["provider"] == pid), [])
                out.append({"provider": pid, "role": "assists" if supporting else "grants", "entitlements_he": ents,
                            "service_en": svc.get("en") if svc.get("verified_in_research") else None})
        for code in q.get("additional") or []:
            pid = organization_provider(code, did, q.get("category"), files)
            if ok_provider(pid) and all(x["provider"] != pid for x in out):
                ents = next((x["entitlements_he"] for x in domain_providers(did or "") if x["provider"] == pid), [])
                out.append({"provider": pid, "role": "assists", "entitlements_he": ents})
        return out[:4]

    def semantic(text: str) -> tuple[dict | None, bool]:
        """(route, open_question): the GPU matcher's answer, and whether its best match is an open PRO question."""
        from collections import Counter

        sb = semantic_bank()
        hits = sb.search(text) if sb else []
        if not hits or hits[0][1] < SEM_DOMAIN:
            return None, False
        top_q, top_s = sb.questions[hits[0][0]], hits[0][1]
        near = [(sb.questions[qid], sc) for qid, sc in hits if sc >= SEM_DOMAIN - 0.02]
        votes = Counter(q.get("domain") for q, _ in near if q.get("domain"))
        did, n = votes.most_common(1)[0] if votes else (None, 0)
        if n < SEM_AGREE or did not in doms:
            return None, top_q.get("category") == "PRO"
        # one bank question only when it is clearly the one meant (a generic question sits near many specific ones)
        clear = len(hits) < 2 or top_s - hits[1][1] >= 0.06
        if top_s >= SEM_SURE and clear and top_q.get("domain") == did:
            provs = from_bank_question(top_q)
            if provs:
                return {"kind": "domains", "domains": [did], "providers": provs, "match": _match(top_q, top_s)}, False
        # the domain most neighbours share; its providers: those that several of them name (no single guess)
        count: Counter = Counter()
        first: dict[str, dict] = {}
        for q, _ in near:
            if q.get("domain") != did:
                continue
            for p in from_bank_question(q):
                count[p["provider"]] += 1
                first.setdefault(p["provider"], p)
        reg = {x["provider"]: x["entitlements_he"] for x in domain_providers(did)}
        provs = [{**first[pid], "entitlements_he": reg.get(pid, []), "service_en": None}
                 for pid, c in count.most_common() if c >= 2]     # the domain's own wording, not one question's
        best = next(q for q, _ in near if q.get("domain") == did)
        return {"kind": "domains", "domains": [did], "providers": provs, "match": _match(best, hits[0][1])}, False

    def attempt(text: str) -> dict | None:
        sem, open_q = semantic(text)
        if sem:
            return sem
        if semantic_bank() is not None:
            kw = router_for(db).route(text)
            if kw["kind"] == "domains":
                return {**kw, "providers": [p for d in kw["domains"] for p in domain_providers(d)], "match": None}
            if kw["kind"] == "general" or open_q:
                return {"kind": "general", "domains": [], "providers": [], "match": None}
            return None
        b = bank()
        hits = b.search(text) if b else []
        if hits and hits[0][1] >= SURE:
            q = b.questions[hits[0][0]]
            if q.get("category") == "PRO":                  # "what am I missing?": the open question → the domains
                return {"kind": "general", "domains": [], "providers": [], "match": _match(q, hits[0][1])}
            provs = from_bank_question(q)
            did = q.get("domain")
            if did and did not in doms:
                did = None
            if provs or did:
                return {"kind": "domains", "domains": [did] if did else [], "providers": provs or domain_providers(did),
                        "match": _match(q, hits[0][1])}
        kw = router_for(db).route(text)
        if kw["kind"] == "domains":
            provs = [p for d in kw["domains"] for p in domain_providers(d)]
            return {**kw, "providers": provs, "match": None}
        if hits and hits[0][1] >= LIKELY:
            from collections import Counter
            votes = Counter(b.questions[qid].get("domain") for qid, s in hits if s >= LIKELY * 0.9)
            did, n = votes.most_common(1)[0]
            if did in doms and n >= 3:                     # most of the nearest questions agree; otherwise nothing
                return {"kind": "domains", "domains": [did], "providers": domain_providers(did), "match": None}
        if kw["kind"] == "general":
            return {**kw, "providers": [], "match": None}
        return None

    out = attempt(question)
    via = "question"
    if out is None and answer:
        out = attempt(answer)
        via = "answer"
        if out and out["kind"] == "general":
            out = None
    if out is None:
        return {"kind": "none", "domains": [], "providers": [], "match": None, "via": None}
    seen, provs = set(), []
    for p in out["providers"]:
        if p["provider"] not in seen:
            seen.add(p["provider"])
            provs.append(p)
    return {**out, "providers": provs[:5], "via": via}


def localize_providers(db: Session, provs: list[dict], lang: str) -> list[dict]:
    """[{provider, role, entitlements}] in one language: the bank's English service name for English, cached local-AI
    translations otherwise (English, then Hebrew, when there is none)."""
    lang = lang if lang in LANGS else "he"
    tr = _tr_map(db, lang)
    tr_en = _tr_map(db, "en") if lang not in ("he", "en") else {}
    out = []
    for p in provs:
        ents = []
        for i, he in enumerate(p.get("entitlements_he") or []):
            if lang == "he":
                ents.append(he)
                continue
            if lang == "en" and i == 0 and p.get("service_en"):
                ents.append(p["service_en"])
                continue
            t = tr.get(src_hash(he)) or tr_en.get(src_hash(he))
            ents.append(t.text if t else (p.get("service_en") if i == 0 and p.get("service_en") else he))
        out.append({"provider": p["provider"], "role": p["role"], "entitlements": ents})
    return out


def bank_services() -> list[str]:
    """The bank's related-service names (only those its research verified) — shown under a provider, so translated."""
    b = bank()
    if not b:
        return []
    return sorted({q["service"]["he"] for q in b.questions.values()
                   if q.get("service") and q["service"].get("he") and q["service"].get("verified_in_research")})


def _match(q: dict, score: float) -> dict:
    return {"question_id": q["id"], "score": round(score, 3), "category": q.get("category"),
            "organization_status": (q.get("organization") or {}).get("status"),
            "references": q.get("references") or [], "reference_status": q.get("reference_status"),
            "independent_verification_date": q.get("independent_verification_date")}


# ------------------------------------------------------------------------------------------ views
def _tr_map(db: Session, lang: str) -> dict[str, RightsTranslation]:
    if lang == "he":
        return {}
    return {t.src_hash: t for t in db.scalars(select(RightsTranslation).where(RightsTranslation.lang == lang))}


def hebrew_texts(db: Session) -> list[str]:
    """Every Hebrew text the resident app shows (names, summaries, domain names, entitlements, group names)."""
    out: list[str] = [CENTER["he"]]
    out += [g.name_he for g in db.scalars(select(RightsGroup).order_by(RightsGroup.position))]
    for p in db.scalars(select(RightsProvider).order_by(RightsProvider.position)):
        out += [p.name_he, p.services_summary_he]
    out += [d.name_he for d in db.scalars(select(RightsDomain).order_by(RightsDomain.position))]
    for ln in db.scalars(select(RightsLink)):
        out += list(ln.entitlements_he or [])
    out += bank_services()
    seen, uniq = set(), []
    for t in out:
        t = (t or "").strip()
        if t and t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq


def public_view(db: Session, lang: str) -> dict:
    """What the resident app draws, in one language (approved or machine translation, else the Hebrew original)."""
    lang = lang if lang in LANGS else "he"
    tr = _tr_map(db, lang)
    tr_en = _tr_map(db, "en") if lang not in ("he", "en") else {}
    machine = 0

    def T(he: str | None) -> str:
        nonlocal machine
        if not he:
            return ""
        if lang == "he":
            return he
        h = src_hash(he)
        t = tr.get(h)
        if t is None or (t.status != "approved" and not script_ok(lang, he, t.text)):
            t = tr_en.get(h)          # not translated yet: English is more readable than Hebrew for most residents
        if t is None:
            return he
        if t.status != "approved":
            machine += 1
        return t.text

    groups = [{"id": g.id, "label": T(g.name_he)} for g in
              db.scalars(select(RightsGroup).where(RightsGroup.id != SUPPORTING_GROUP).order_by(RightsGroup.position))]
    provs = list(db.scalars(select(RightsProvider).where(RightsProvider.enabled.is_(True), RightsProvider.kind == "provider")
                            .order_by(RightsProvider.position)))
    live = {p.id for p in provs}
    providers = [{"id": p.id, "group": p.group, "parent_id": p.parent_id, "label": T(p.name_he), "summary": T(p.services_summary_he),
                  "verification_status": p.verification_status, "official_source_url": p.official_source_url,
                  "verified_at": p.verified_at} for p in provs]
    links = list(db.scalars(select(RightsLink).order_by(RightsLink.domain_id, RightsLink.position)))
    domains = []
    for d in db.scalars(select(RightsDomain).where(RightsDomain.enabled.is_(True)).order_by(RightsDomain.position)):
        dl = [{"provider": ln.provider_id, "role": ln.role, "entitlements": [T(e) for e in ln.entitlements_he or []]}
              for ln in links if ln.domain_id == d.id and ln.provider_id in live]
        if dl:
            domains.append({"id": d.id, "label": T(d.name_he), "links": dl})
    return {"version": 1, "language": lang, "center": {"label": CENTER["en"], "sub": T(CENTER["he"]) if lang != "en" else CENTER["en"]},
            "groups": groups, "providers": providers, "domains": domains, "machine_translated": machine,
            "status": "proposed_unverified"}


def admin_view(db: Session) -> dict:
    tr_all = list(db.scalars(select(RightsTranslation)))
    by_lang: dict[str, dict[str, int]] = {lng: {"machine": 0, "approved": 0} for lng in LANGS if lng != "he"}
    texts = set(src_hash(t) for t in hebrew_texts(db))
    for t in tr_all:
        if t.src_hash in texts and t.lang in by_lang:
            by_lang[t.lang][t.status if t.status in ("machine", "approved") else "machine"] += 1
    return {
        "groups": [{"id": g.id, "name_he": g.name_he} for g in db.scalars(select(RightsGroup).order_by(RightsGroup.position))],
        "providers": [provider_dict(p) for p in db.scalars(select(RightsProvider).order_by(RightsProvider.position))],
        "domains": [{"id": d.id, "name_he": d.name_he, "enabled": d.enabled, "keywords": d.keywords or {},
                     "links": [link_dict(ln) for ln in db.scalars(select(RightsLink).where(RightsLink.domain_id == d.id)
                                                                     .order_by(RightsLink.position))]}
                    for d in db.scalars(select(RightsDomain).order_by(RightsDomain.position))],
        "translations": {"texts": len(texts), "by_language": by_lang},
        "matcher": _sem_state,
    }


def provider_dict(p: RightsProvider) -> dict:
    return {k: getattr(p, k) for k in ("id", "name_he", "services_summary_he", "group", "parent_id", "parent_name_he", "kind",
                                       "enabled", "verification_status", "official_source_url", "verified_at", "origin",
                                       "updated_by")} | {"updated_at": p.updated_at.isoformat() if p.updated_at else None}


def link_dict(ln: RightsLink) -> dict:
    return {"id": ln.id, "domain_id": ln.domain_id, "provider_id": ln.provider_id, "role": ln.role,
            "entitlements_he": list(ln.entitlements_he or []), "origin": ln.origin}


def export_file(db: Session) -> dict:
    """The registry in the shape of the file it came from (for review outside the portal)."""
    provs = list(db.scalars(select(RightsProvider).order_by(RightsProvider.position)))
    return {
        "schema_version": "1.0", "project": "AMIGO Netanya", "status": "proposed_unverified",
        "languages": list(LANGS),
        "groups": [{"id": g.id, "name_he": g.name_he} for g in db.scalars(select(RightsGroup).order_by(RightsGroup.position))
                   if g.id != SUPPORTING_GROUP],
        "providers": [{k: v for k, v in {
            "id": p.id, "name_he": p.name_he, "services_summary_he": p.services_summary_he, "group": p.group,
            "parent_id": p.parent_id, "verification_status": p.verification_status, "official_source_url": p.official_source_url,
            "verified_at": p.verified_at, "parent_name_he": p.parent_name_he, "enabled": p.enabled}.items()
            if k != "parent_name_he" or v is not None} for p in provs if p.kind == "provider"],
        "secondary_entities_he": [p.name_he for p in provs if p.kind == "supporting"],
    }


# ------------------------------------------------------------------------------------------ administration
_ID = re.compile(r"[a-z][a-z0-9_]{1,39}")


def validate_link(db: Session, provider: RightsProvider, role: str, entitlements: list[str]) -> list[str]:
    if role not in ROLES:
        raise ValueError("role must be 'grants' or 'assists'")
    if provider.kind == "supporting" and role != "assists":
        raise ValueError("a supporting organization can only assist; it never grants a right")
    clean = [str(e).strip() for e in entitlements or [] if str(e).strip()]
    for e in clean:
        if e not in (provider.services_summary_he or ""):
            raise ValueError(f"'{e}' is not in the provider's services summary — an entitlement must quote it")
    if role == "grants" and not clean:
        raise ValueError("a granting link needs at least one entitlement from the provider's summary")
    return clean


def apply_provider(db: Session, p: RightsProvider, body: dict, actor: str) -> None:
    for k in ("name_he", "services_summary_he", "parent_name_he"):
        if k in body:
            v = str(body[k] or "").strip()
            if k == "name_he" and not v:
                raise ValueError("a Hebrew name is required")
            setattr(p, k, v or (None if k == "parent_name_he" else ""))
    if "group" in body:
        g = str(body["group"] or "")
        if not db.get(RightsGroup, g):
            raise ValueError(f"unknown group {g!r}")
        p.group = g
    if "parent_id" in body:
        par = body["parent_id"] or None
        if par and par != p.id and not db.get(RightsProvider, par) and not db.get(RightsGroup, par):
            raise ValueError(f"unknown parent {par!r}")
        if par == p.id:
            raise ValueError("a provider cannot be its own parent")
        p.parent_id = par
    if "kind" in body:
        if body["kind"] not in KINDS:
            raise ValueError("kind must be provider or supporting")
        if body["kind"] == "supporting":
            for ln in db.scalars(select(RightsLink).where(RightsLink.provider_id == p.id, RightsLink.role == "grants")):
                raise ValueError("this organization grants rights in a domain; change those links to 'assists' first")
        p.kind = body["kind"]
    if "enabled" in body:
        p.enabled = bool(body["enabled"])
    if "verification_status" in body:
        p.verification_status = str(body["verification_status"] or "pending")[:40]
    if "official_source_url" in body:
        u = str(body["official_source_url"] or "").strip() or None
        if u and not re.match(r"https://", u):
            raise ValueError("the official source must be an https:// address")
        p.official_source_url = u
    if "verified_at" in body:
        v = str(body["verified_at"] or "").strip() or None
        if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("verified_at must be a date (YYYY-MM-DD)")
        p.verified_at = v
    if p.verification_status == "verified" and not (p.official_source_url and p.verified_at):
        raise ValueError("'verified' needs an official source address and a verification date")
    # links must still quote the (possibly edited) summary
    for ln in db.scalars(select(RightsLink).where(RightsLink.provider_id == p.id)):
        for e in ln.entitlements_he or []:
            if e not in (p.services_summary_he or ""):
                raise ValueError(f"domain {ln.domain_id} quotes '{e}', which is no longer in the summary; edit that link first")
    p.updated_by, p.updated_at = actor, utcnow()


def new_provider(db: Session, body: dict, actor: str) -> RightsProvider:
    pid = str(body.get("id") or "").strip()
    if not _ID.fullmatch(pid):
        raise ValueError("id: lower-case letters, digits and _ (2–40), starting with a letter")
    if db.get(RightsProvider, pid):
        raise ValueError(f"provider {pid!r} already exists")
    pos = (db.scalar(select(RightsProvider.position).order_by(RightsProvider.position.desc()).limit(1)) or 0) + 1
    p = RightsProvider(id=pid, name_he="-", group=str(body.get("group") or "public"), kind="provider", origin="admin", position=pos)
    apply_provider(db, p, {"kind": "provider", **body}, actor)
    db.add(p)
    return p


# ------------------------------------------------------------------------------------------ translation (local AI only)
NAMES = {"en": "English", "fr": "French", "es": "Spanish", "ru": "Russian", "am": "Amharic"}
PROMPT = ("You translate short Hebrew labels for an Israeli municipal app for new immigrants (olim) in Netanya: names of "
          "government ministries, public bodies and municipal departments, and short names of rights and services. "
          "Translate each item into {lang}. Use the official {lang} name of a ministry or authority when you know it; keep "
          "Israeli terms recognisable (arnona, ulpan, sal klita, kupat holim) in {lang} script with a short explanation in "
          "brackets only if needed. Do not add information. Keep it as short as the original. "
          'Answer only JSON: {{"items": ["...", ...]}} with exactly {n} strings, in the same order.')


def translate_missing(db: Session, langs: list[str] | None = None, *, llm=None, actor: str = "system",
                      retranslate: bool = False, chunk: int = 20) -> dict:
    """Machine-translate (local model) every Hebrew text that has no translation yet; approved ones are never touched."""
    from .ai.local import get_llm

    llm = llm or get_llm()
    texts = hebrew_texts(db)
    done: dict[str, int] = {}
    for lang in langs or [x for x in LANGS if x != "he"]:
        if lang not in NAMES:
            continue
        have = {t.src_hash: t for t in db.scalars(select(RightsTranslation).where(RightsTranslation.lang == lang))}
        for h, row in list(have.items()):     # an earlier machine translation that fails today's check is dropped
            if row.status != "approved" and not script_ok(lang, row.src_he, row.text):
                db.delete(row)
                del have[h]
        db.flush()
        todo = [t for t in texts if src_hash(t) not in have or (retranslate and have[src_hash(t)].status != "approved")]
        n = 0
        # first in batches; what failed the script check is retried in small batches, then one by one
        for size in (chunk, 4, 1):
            failed: list[str] = []
            for i in range(0, len(todo), size):
                part = todo[i:i + size]
                msgs = [{"role": "system", "content": PROMPT.format(lang=NAMES[lang], n=len(part))},
                        {"role": "user", "content": json.dumps({"items": part}, ensure_ascii=False)}]
                try:
                    out = llm.chat_json(msgs, max_tokens=120 + 60 * len(part), temperature=0.0)
                except Exception as e:  # noqa: BLE001 - one bad batch must not lose the others
                    if size == chunk and i == 0:
                        raise            # the model is not reachable at all
                    log.warning("translation %s: %s", lang, e)
                    failed += part
                    continue
                items = out.get("items") if isinstance(out, dict) else out
                if not isinstance(items, list) or len(items) != len(part):
                    log.warning("translation %s: expected %d items, got %r", lang, len(part), type(items))
                    failed += part
                    continue
                for he, tx in zip(part, items):
                    tx = str(tx or "").strip()
                    if not script_ok(lang, he, tx):
                        failed.append(he)
                        continue
                    n += _store(db, have, lang, he, tx, llm, actor)
                db.flush()
            todo = failed
            if not todo:
                break
        if todo:
            log.warning("translation %s: %d texts left untranslated (shown in Hebrew)", lang, len(todo))
        done[lang] = n
    return done


_SCRIPT = {"am": "[ሀ-፿]", "ru": "[Ѐ-ӿ]", "en": "[A-Za-z]", "fr": "[A-Za-zÀ-ÿŒœ]", "es": "[A-Za-zÀ-ÿ]"}
_FOREIGN = re.compile("[֐-׿؀-ۿऀ-෿぀-ヿ㐀-鿿가-힯]")   # Hebrew, Arabic, Indic, CJK, Hangul


def script_ok(lang: str, he: str, tx: str) -> bool:
    """A machine translation is kept only in the right alphabet, without Hebrew (or other stray) letters, and short."""
    if not tx or len(tx) > 4 * len(he) + 80 or _FOREIGN.search(tx):
        return False
    letters = [c for c in tx if c.isalpha()]
    if not letters:
        return False
    want = re.compile(_SCRIPT[lang])
    if lang in ("am", "ru"):
        # the alphabet must dominate (a Latin "(Kupat Holim)" in brackets is fine)
        return sum(1 for c in letters if want.match(c)) >= 0.5 * len(letters)
    return all(want.match(c) for c in letters)   # Latin languages: Latin letters only


def _store(db: Session, have: dict, lang: str, he: str, tx: str, llm, actor: str) -> int:
    h = src_hash(he)
    row = have.get(h)
    engine = getattr(llm, "model", "local")
    if row is None:
        row = RightsTranslation(src_hash=h, lang=lang, src_he=he, text=tx, status="machine", engine=engine, updated_by=actor)
        db.add(row)
        have[h] = row
    elif row.status != "approved":
        row.text, row.engine, row.updated_by, row.updated_at = tx, engine, actor, utcnow()
    else:
        return 0
    return 1


def set_translation(db: Session, he: str, lang: str, text: str, approve: bool, actor: str) -> RightsTranslation:
    if lang not in NAMES:
        raise ValueError("unknown language")
    he, text = he.strip(), text.strip()
    if he not in hebrew_texts(db):
        raise ValueError("not a text of the registry")
    if not text:
        raise ValueError("empty translation")
    row = db.get(RightsTranslation, (src_hash(he), lang))
    if row is None:
        row = RightsTranslation(src_hash=src_hash(he), lang=lang, src_he=he, text=text, engine="manual")
        db.add(row)
    elif row.text != text:
        row.engine = "manual"
    row.text, row.status, row.updated_by, row.updated_at = text, ("approved" if approve else "machine"), actor, utcnow()
    db.flush()
    return row
