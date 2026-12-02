"""Runtime settings that administrators change in the portal (no redeploy): the resident app's categories and their
translations, and the local AI model configuration. Stored as JSON rows (`app_settings`), validated here."""
from __future__ import annotations

import copy
import re
import time
from datetime import datetime, timezone

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, SessionLocal
from .knowledge_graph import seed as _graph_seed
from .models import LANGUAGES


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


ICONS = ("airplane", "idcard", "house", "graduation", "briefcase", "handshake", "health", "family", "bus", "shield",
         "document", "calendar", "coins", "building", "heart")
COLORS = ("blue", "green", "orange", "pink", "purple", "indigo", "turquoise", "yellow", "coral")


def _cat(cid, icon, color, labels, prompts):
    return {"id": cid, "icon": icon, "color": color, "enabled": True, "labels": labels, "prompts": prompts}


DEFAULT_CATEGORIES = [
    _cat('housing', 'house', 'turquoise',
         {"he": "דיור", "en": "Housing", "fr": "Logement", "es": "Vivienda", "am": "መኖሪያ ቤት", "ru": "Жильё"},
         {"he": "איזה סיוע בדיור ובשכר דירה מגיע לעולים חדשים, ואיך מבקשים אותו?", "en": "What housing and rent assistance can new immigrants get, and how do I apply?", "fr": "Quelle aide au logement et au loyer pour les nouveaux immigrants, et comment la demander ?", "es": "¿Qué ayuda de vivienda y alquiler reciben los nuevos inmigrantes y cómo la solicito?", "am": "አዲስ ስደተኞች ምን የመኖሪያ ቤትና የኪራይ እርዳታ ያገኛሉ፣ እንዴትስ አመለክታለሁ?", "ru": "Какую помощь с жильём и арендой получают новые репатрианты и как её оформить?"}),
    _cat('benefits', 'coins', 'green',
         {"he": "הטבות כספיות", "en": "Financial benefits", "fr": "Aides financières", "es": "Beneficios económicos", "am": "የገንዘብ ጥቅማጥቅሞች", "ru": "Денежные льготы"},
         {"he": "אילו הטבות כספיות מגיעות לעולה חדש (סל קליטה, מענקים, הנחות)? שאל אותי מה צריך כדי להתאים לי.", "en": "Which financial benefits does a new immigrant get (absorption basket, grants, discounts)? Ask me what you need to tailor it.", "fr": "Quelles aides financières pour un nouvel immigrant (panier d'intégration, subventions, réductions) ? Posez-moi les questions utiles.", "es": "¿Qué beneficios económicos tiene un nuevo inmigrante (canasta de absorción, subsidios, descuentos)? Pregúntame lo necesario.", "am": "አዲስ ስደተኛ ምን የገንዘብ ጥቅማጥቅሞች ያገኛል (ሳል ክሊታ፣ ድጎማዎች፣ ቅናሾች)? የሚያስፈልግዎትን ይጠይቁኝ።", "ru": "Какие денежные льготы положены новому репатрианту (корзина абсорбции, гранты, скидки)? Спросите, что нужно уточнить."}),
    _cat('health', 'health', 'coral',
         {"he": "בריאות", "en": "Healthcare", "fr": "Santé", "es": "Salud", "am": "ጤና", "ru": "Здоровье"},
         {"he": "איך נרשמים לקופת חולים כעולה חדש, ומה כלול בביטוח הבריאות?", "en": "How do I register with a health fund as a new immigrant, and what does health insurance include?", "fr": "Comment s'inscrire à une caisse maladie en tant que nouvel immigrant, et que couvre l'assurance santé ?", "es": "¿Cómo me inscribo en una caja de salud como nuevo inmigrante y qué incluye el seguro?", "am": "እንደ አዲስ ስደተኛ በጤና ፈንድ እንዴት እመዘገባለሁ፣ የጤና መድን ምን ያካትታል?", "ru": "Как новому репатрианту записаться в больничную кассу и что входит в медицинскую страховку?"}),
    _cat('education', 'graduation', 'purple',
         {"he": "חינוך", "en": "Education", "fr": "Éducation", "es": "Educación", "am": "ትምህርት", "ru": "Образование"},
         {"he": "איך רושמים ילדים של עולים חדשים לגן ולבית ספר בנתניה, ואיזה סיוע יש בלימודים?", "en": "How do I register my children for kindergarten and school in Netanya, and what study support is there?", "fr": "Comment inscrire mes enfants au jardin d'enfants et à l'école à Netanya, et quelle aide aux études existe ?", "es": "¿Cómo inscribo a mis hijos en el jardín y la escuela en Netanya y qué apoyo escolar hay?", "am": "በናታንያ ልጆቼን ለመዋዕለ ሕፃናትና ለትምህርት ቤት እንዴት አስመዘግባለሁ፣ ምን የትምህርት ድጋፍ አለ?", "ru": "Как записать детей репатриантов в детский сад и школу в Нетании и какая есть поддержка в учёбе?"}),
    _cat('employment', 'briefcase', 'orange',
         {"he": "תעסוקה", "en": "Employment", "fr": "Emploi", "es": "Empleo", "am": "ሥራ", "ru": "Работа"},
         {"he": "איזה סיוע יש לעולים חדשים בחיפוש עבודה ובהכשרה מקצועית?", "en": "What help do new immigrants get with finding a job and professional training?", "fr": "Quelle aide pour les nouveaux immigrants pour trouver un emploi et se former ?", "es": "¿Qué ayuda reciben los nuevos inmigrantes para encontrar empleo y formarse?", "am": "አዲስ ስደተኞች ሥራ ለማግኘትና ለሙያ ስልጠና ምን እርዳታ ያገኛሉ?", "ru": "Какую помощь получают новые репатрианты в поиске работы и профессиональном обучении?"}),
    _cat('absorption', 'airplane', 'blue',
         {"he": "עלייה וקליטה", "en": "Immigration & absorption", "fr": "Alya et intégration", "es": "Aliá e integración", "am": "ፍልሰትና መቀበያ", "ru": "Алия и абсорбция"},
         {"he": "עליתי עכשיו לישראל וגרים בנתניה. מה הצעדים הראשונים שעליי לעשות, לפי הסדר?", "en": "I just made Aliyah and live in Netanya. What are the first steps I should take, in order?", "fr": "Je viens de faire mon alya et j'habite à Netanya. Quelles sont les premières démarches, dans l'ordre ?", "es": "Acabo de hacer aliá y vivo en Netanya. ¿Cuáles son los primeros pasos, en orden?", "am": "አሁን ወደ እስራኤል መጥቼ በናታንያ እኖራለሁ። በቅደም ተከተል መውሰድ ያለብኝ የመጀመሪያ እርምጃዎች ምንድን ናቸው?", "ru": "Я только что совершил алию и живу в Нетании. Какие первые шаги нужно сделать, по порядку?"}),
    _cat('municipal', 'building', 'yellow',
         {"he": "שירותי העירייה", "en": "Municipal services", "fr": "Services municipaux", "es": "Servicios municipales", "am": "የማዘጋጃ ቤት አገልግሎቶች", "ru": "Городские услуги"},
         {"he": "אילו שירותים של עיריית נתניה חשובים לעולה חדש (ארנונה, חניה, אולפן, פינוי אשפה) ואיך פונים אליהם?", "en": "Which Netanya municipality services matter to a new immigrant (arnona, parking, ulpan, waste) and how do I reach them?", "fr": "Quels services de la mairie de Netanya comptent pour un nouvel immigrant (arnona, stationnement, oulpan, déchets) et comment les contacter ?", "es": "¿Qué servicios de la municipalidad de Netanya importan a un nuevo inmigrante (arnona, estacionamiento, ulpán, residuos) y cómo los contacto?", "am": "ለአዲስ ስደተኛ የሚጠቅሙ የናታንያ ማዘጋጃ ቤት አገልግሎቶች (አርኖና፣ ማቆሚያ፣ ኡልፓን፣ ቆሻሻ) የትኞቹ ናቸው፣ እንዴትስ አገኛቸዋለሁ?", "ru": "Какие услуги мэрии Нетании важны новому репатрианту (арнона, парковка, ульпан, вывоз мусора) и как к ним обратиться?"}),
    _cat('social', 'heart', 'pink',
         {"he": "שירותי רווחה", "en": "Social services", "fr": "Services sociaux", "es": "Servicios sociales", "am": "ማኅበራዊ አገልግሎቶች", "ru": "Социальные услуги"},
         {"he": "איזה סיוע ברווחה יש לעולים חדשים (קשישים, משפחות, הורים עצמאיים, מצבי משבר) ולמי פונים?", "en": "What social-welfare support is there for new immigrants (seniors, families, single parents, crisis situations) and whom do I contact?", "fr": "Quelle aide sociale pour les nouveaux immigrants (seniors, familles, parents isolés, situations de crise) et qui contacter ?", "es": "¿Qué apoyo social hay para nuevos inmigrantes (mayores, familias, padres solos, situaciones de crisis) y a quién acudo?", "am": "ለአዲስ ስደተኞች ምን የማኅበራዊ ድጋፍ አለ (አረጋውያን፣ ቤተሰቦች፣ ብቸኛ ወላጆች፣ የችግር ጊዜ) እና ማንን ላነጋግር?", "ru": "Какая социальная поддержка есть для новых репатриантов (пожилые, семьи, родители-одиночки, кризисные ситуации) и куда обращаться?"}),
]

DEFAULT_AI = {"llm_model": None, "llm_model_by_language": {}, "llm_base_url": None, "answer_max_tokens": 450, "retrieval_k": 5,
              "voice_answers_default": True}

# ElevenLabs voice (cloud). enabled None = follow the environment (MKS_TTS_PROVIDER / MKS_VOICE_LOCAL_ONLY).
# The API key is stored Fernet-encrypted ("api_key_enc") and never returned: the portal only sees "api_key_set".
DEFAULT_ELEVEN = {"enabled": None, "model": "", "voice_id": "", "voices": {}, "languages": [], "api_key_enc": "",
                  # the avatar's character as the administrator describes it, and the voice settings the local AI
                  # derived from it (ElevenLabs voice_settings: stability, similarity_boost, style, speed)
                  "persona": "", "voice_settings": {}, "persona_reason": "",
                  # a model per language where the default model cannot speak it (eleven_v3 has no Amharic)
                  "models": {"am": "eleven_v4_turbo"}}

# The mayor's welcome: off until an administrator switches it on (and published recordings exist).
# spoken: "he" = the mayor speaks Hebrew and other languages get subtitles; "each" = a recording per language
DEFAULT_WELCOME = {"enabled": False, "show_photo": True, "engine": "local", "spoken": "he",
                   # the ElevenLabs voice for welcome recordings (a generic voice, never a clone of the mayor)
                   "voice_id": "", "voice_settings": {}}
WELCOME_ENGINES = ("local", "elevenlabs", "elevenlabs_clone")

DEFAULTS = {"assistant.categories": {"categories": DEFAULT_CATEGORIES}, "ai.models": DEFAULT_AI,
            "voice.elevenlabs": DEFAULT_ELEVEN, "welcome": DEFAULT_WELCOME,
            # Amigo's look: the animated orb (ElevenLabs UI style), the illustrated character, or the realistic avatar video clips (see mks/avatar.py)
            "avatar": {"mode": "orb"},
            # the resident app's municipal knowledge graph (mks/knowledge_graph.py; generator deploy/tools/build_knowledge_graph.py)
            "knowledge_graph": _graph_seed()}
SECRET_FIELDS = {"voice.elevenlabs": ("api_key_enc",)}


def clean_voice_settings(vs: dict) -> dict:
    """ElevenLabs voice_settings within their documented ranges."""
    out = {}
    for k, lo, hi in (("stability", 0, 1), ("similarity_boost", 0, 1), ("style", 0, 1), ("speed", 0.7, 1.2)):
        if isinstance(vs, dict) and vs.get(k) is not None:
            try:
                out[k] = round(min(hi, max(lo, float(vs[k]))), 2)
            except (TypeError, ValueError):
                pass
    if isinstance(vs, dict) and "use_speaker_boost" in vs:
        out["use_speaker_boost"] = bool(vs["use_speaker_boost"])
    return out


def public_view(key: str, value: dict) -> dict:
    """The setting without its secrets (for the API and the audit log)."""
    out = dict(value)
    for f in SECRET_FIELDS.get(key, ()):
        out[f.removesuffix("_enc") + "_set"] = bool(out.pop(f, ""))
    return out


def secret(key: str, field: str) -> str:
    """A decrypted secret of a setting ("" when unset or undecryptable)."""
    from .security.crypto import decrypt_text

    token = get(key).get(field + "_enc") or ""
    if not token:
        return ""
    try:
        return decrypt_text(token.encode())
    except Exception:  # noqa: BLE001 - wrong/rotated MKS_ENCRYPTION_KEY
        return ""

_cache: dict[str, tuple[float, dict]] = {}


def get(key: str, db: Session | None = None) -> dict:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < 30:
        return copy.deepcopy(hit[1])
    own = db is None
    db = db or SessionLocal()
    try:
        row = db.get(AppSetting, key)
        value = row.value if row else copy.deepcopy(DEFAULTS[key])
    except Exception:  # noqa: BLE001 - table missing before migrate: defaults
        value = copy.deepcopy(DEFAULTS[key])
    finally:
        if own:
            db.close()
    _cache[key] = (time.monotonic(), value)
    return copy.deepcopy(value)


def validate(key: str, value: dict, previous: dict | None = None) -> dict:
    if key == "assistant.categories":
        cats = value.get("categories")
        if not isinstance(cats, list) or not 1 <= len(cats) <= 12:
            raise ValueError("between 1 and 12 categories")
        out, seen = [], set()
        for c in cats:
            cid = str(c.get("id") or "").strip()
            if not cid or not cid.replace("-", "").replace("_", "").isalnum() or cid in seen:
                raise ValueError(f"invalid or duplicate category id {cid!r}")
            seen.add(cid)
            if c.get("icon") not in ICONS:
                raise ValueError(f"{cid}: icon must be one of {', '.join(ICONS)}")
            if c.get("color") not in COLORS:
                raise ValueError(f"{cid}: color must be one of {', '.join(COLORS)}")
            labels = {k: str(v).strip()[:120] for k, v in (c.get("labels") or {}).items() if k in LANGUAGES and str(v).strip()}
            prompts = {k: str(v).strip()[:600] for k, v in (c.get("prompts") or {}).items() if k in LANGUAGES and str(v).strip()}
            if "he" not in labels or "he" not in prompts:
                raise ValueError(f"{cid}: a Hebrew label and question are required")
            out.append({"id": cid, "icon": c["icon"], "color": c["color"], "enabled": bool(c.get("enabled", True)),
                        "labels": labels, "prompts": prompts})
        return {"categories": out}
    if key == "ai.models":
        from .ai.local import ensure_local

        v = {**DEFAULT_AI, **{k: value.get(k) for k in DEFAULT_AI if k in value}}
        if v["llm_base_url"]:
            ensure_local(str(v["llm_base_url"]))  # raises for any non-local endpoint
        if v["llm_model"] is not None and not str(v["llm_model"]).strip():
            v["llm_model"] = None
        v["answer_max_tokens"] = max(150, min(int(v["answer_max_tokens"] or 450), 1500))
        v["retrieval_k"] = max(2, min(int(v["retrieval_k"] or 5), 10))
        v["voice_answers_default"] = bool(v["voice_answers_default"])
        by = v.get("llm_model_by_language") or {}
        if not isinstance(by, dict):
            raise ValueError("llm_model_by_language must map a language code to a model name")
        v["llm_model_by_language"] = {k: str(m).strip() for k, m in by.items() if k in LANGUAGES and str(m or "").strip()}
        return v
    if key == "knowledge_graph":
        from .knowledge_graph import validate as validate_graph
        return validate_graph(value)
    if key == "avatar":
        mode = value.get("mode", "orb")
        if mode not in ("orb", "illustrated", "video"):
            raise ValueError("mode must be 'orb', 'illustrated' or 'video'")
        return {"mode": mode}
    if key == "welcome":
        v = {**DEFAULT_WELCOME, **(previous or {}), **{k: value[k] for k in DEFAULT_WELCOME if k in value}}
        if v["engine"] not in WELCOME_ENGINES:
            raise ValueError(f"engine must be one of {', '.join(WELCOME_ENGINES)}")
        v["enabled"], v["show_photo"] = bool(v["enabled"]), bool(v["show_photo"])
        if v["spoken"] not in ("he", "each"):
            raise ValueError("spoken must be 'he' or 'each'")
        v["voice_id"] = str(v.get("voice_id") or "").strip()
        if v["voice_id"] and not re.fullmatch(r"[A-Za-z0-9]{8,64}", v["voice_id"]):
            raise ValueError("voice_id must be an ElevenLabs voice ID")
        v["voice_settings"] = clean_voice_settings(v.get("voice_settings") or {})
        return v
    if key == "voice.elevenlabs":

        from .security.crypto import encrypt_text

        prev = previous or {}
        en = value.get("enabled", prev.get("enabled"))
        v = {"enabled": None if en is None else bool(en)}
        v["model"] = str(value.get("model") or "").strip()[:80]
        ids = re.compile(r"^[A-Za-z0-9]{8,64}$")
        vid = str(value.get("voice_id") or "").strip()
        if vid and not ids.match(vid):
            raise ValueError("voice_id must be an ElevenLabs voice ID (letters and digits)")
        v["voice_id"] = vid
        voices = value.get("voices") or {}
        if not isinstance(voices, dict):
            raise ValueError("voices must map a language code to a voice ID")
        v["voices"] = {}
        for k, x in voices.items():
            x = str(x or "").strip()
            if k in LANGUAGES and x:
                if not ids.match(x):
                    raise ValueError(f"voice for {k} must be an ElevenLabs voice ID")
                v["voices"][k] = x
        langs = value.get("languages") or []
        v["languages"] = [c for c in LANGUAGES if c in set(langs)] if isinstance(langs, list) else []
        models = value.get("models", prev.get("models", DEFAULT_ELEVEN["models"])) or {}
        if not isinstance(models, dict):
            raise ValueError("models must map a language code to an ElevenLabs model id")
        v["models"] = {k: str(m).strip()[:80] for k, m in models.items()
                       if k in LANGUAGES and re.fullmatch(r"[a-z0-9_]{3,80}", str(m or "").strip())}
        v["persona"] = str(value.get("persona", prev.get("persona", "")) or "").strip()[:1500]
        v["persona_reason"] = str(value.get("persona_reason", prev.get("persona_reason", "")) or "").strip()[:600]
        v["voice_settings"] = clean_voice_settings(value.get("voice_settings", prev.get("voice_settings")) or {})
        new_key = str(value.get("api_key") or "").strip()
        if value.get("clear_api_key"):
            v["api_key_enc"] = ""
        elif new_key:
            if len(new_key) < 20 or not re.fullmatch(r"[A-Za-z0-9_\-]+", new_key):
                raise ValueError("that does not look like an ElevenLabs API key (it usually starts with sk_)")
            v["api_key_enc"] = encrypt_text(new_key).decode()
        else:
            v["api_key_enc"] = prev.get("api_key_enc", "")
        return v
    raise KeyError(key)


def put(db: Session, key: str, value: dict, actor: str) -> dict:
    row = db.get(AppSetting, key)
    clean = validate(key, value, row.value if row else None)
    if row is None:
        db.add(AppSetting(key=key, value=clean, updated_by=actor))
    else:
        row.value, row.updated_by, row.updated_at = clean, actor, datetime.now(timezone.utc)
    _cache.pop(key, None)
    return clean


def reset(db: Session, key: str) -> dict:
    row = db.get(AppSetting, key)
    if row is not None:
        db.delete(row)
    _cache.pop(key, None)
    return copy.deepcopy(DEFAULTS[key])
