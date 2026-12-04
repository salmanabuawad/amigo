"""The mayor's multilingual welcome: scripts, recordings, voice consent, the mayor's photo, publication.

Governance (enforced here, not only in the portal):
  * a recording is published only after an administrator approves it, and only when the script it reads was approved
    by the mayor's office; the public API serves published recordings only, never arbitrary text;
  * the mayor's voice (an authorized recording, or a voice clone) needs an active, documented consent record;
    revoking consent unpublishes every recording made with a clone of his voice at once;
  * the clone engine is never exposed publicly: only these admin functions call it, and only with an approved script;
  * every recording says how it was made (synthetic voice / cloned voice / real recording, AI-translated text);
  * recordings, consent documents, voice samples and the photo are stored encrypted (Fernet) in the database.

Recordings are the mayor's own (uploaded by an administrator); videos are uploaded too. Nothing is generated here:
no synthetic or cloned voice and no animated photo (earlier versions had them; those recordings keep their labels).
"""
from __future__ import annotations

import enum
import hashlib
import io
import logging
import re
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, LargeBinary, String, Text, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base
from .models import LANGUAGES

log = logging.getLogger("mks.welcome")

WELCOME_LANGS = ("he", "en", "fr", "es", "ru", "am")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _enum(e, name):
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x], native_enum=False, length=40)


class ScriptStatus(str, enum.Enum):
    draft = "draft"
    approved = "approved"        # approved by the mayor's office for publication


class RecKind(str, enum.Enum):
    synthetic = "synthetic"              # a generic voice (not the mayor's)
    mayor_clone = "mayor_clone"          # the mayor's voice, cloned with his consent
    mayor_recording = "mayor_recording"  # the mayor himself, recorded


class RecStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    retired = "retired"


class WelcomeScript(Base):
    __tablename__ = "welcome_scripts"
    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(200), default="")
    origin: Mapped[str] = mapped_column(String(20), default="original")  # original | ai_translated | human_translated
    status: Mapped[ScriptStatus] = mapped_column(_enum(ScriptStatus, "welcome_script_status"), default=ScriptStatus.draft)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_note: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WelcomeRecording(Base):
    __tablename__ = "welcome_recordings"
    id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(String(8), index=True)
    kind: Mapped[RecKind] = mapped_column(_enum(RecKind, "welcome_rec_kind"))
    engine: Mapped[str] = mapped_column(String(60), default="")
    voice: Mapped[str] = mapped_column(String(120), default="")
    script_text: Mapped[str] = mapped_column(Text)
    script_hash: Mapped[str] = mapped_column(String(64))
    ai_translated: Mapped[bool] = mapped_column(Boolean, default=False)
    audio_enc: Mapped[bytes] = mapped_column(LargeBinary)          # OGG/Opus, encrypted
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    cues: Mapped[list] = mapped_column(JSONB, default=list)          # [{"start", "end", "text"}]
    pronunciation: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"cer", "heard", "engine"}
    status: Mapped[RecStatus] = mapped_column(_enum(RecStatus, "welcome_rec_status"), default=RecStatus.pending)
    published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    consent_id: Mapped[int | None] = mapped_column(ForeignKey("voice_consents.id"), nullable=True)
    # talking portrait: an AI-animated (lip-synced) video of the mayor's photo saying this recording; MP4, encrypted.
    # Needs a consent that allows an animated likeness; published together with the recording.
    video_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    video_engine: Mapped[str] = mapped_column(String(80), default="")
    likeness_consent_id: Mapped[int | None] = mapped_column(ForeignKey("voice_consents.id"), nullable=True)
    # a draft animated video made BEFORE consent, to show the mayor's office: watermarked "awaiting the mayor's
    # approval", encrypted, served to administrators only and never publishable (publishing uses video_enc only)
    preview_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="")


class VoiceConsent(Base):
    __tablename__ = "voice_consents"
    id: Mapped[int] = mapped_column(primary_key=True)
    person: Mapped[str] = mapped_column(String(200))
    scope: Mapped[str] = mapped_column(Text)
    allows_clone: Mapped[bool] = mapped_column(Boolean, default=False)
    allows_cloud: Mapped[bool] = mapped_column(Boolean, default=False)   # processing by ElevenLabs agreed
    allows_likeness: Mapped[bool] = mapped_column(Boolean, default=False)  # an AI-animated (lip-synced) photo
    languages: Mapped[list] = mapped_column(JSONB, default=list)
    granted_on: Mapped[date] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    document_enc: Mapped[bytes] = mapped_column(LargeBinary)
    document_name: Mapped[str] = mapped_column(String(300))
    document_mime: Mapped[str] = mapped_column(String(120))
    recorded_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    clone_voice_id: Mapped[str] = mapped_column(String(120), default="")   # ElevenLabs voice created under it

    def active(self, today: date | None = None) -> bool:
        today = today or date.today()
        return self.revoked_at is None and self.granted_on <= today and (self.expires_on is None or today <= self.expires_on)


class VoiceSample(Base):
    __tablename__ = "voice_samples"
    id: Mapped[int] = mapped_column(primary_key=True)
    consent_id: Mapped[int] = mapped_column(ForeignKey("voice_consents.id"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    audio_enc: Mapped[bytes] = mapped_column(LargeBinary)   # OGG/Opus, encrypted
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    uploaded_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WelcomePhoto(Base):
    __tablename__ = "welcome_photo"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # always 1
    image_enc: Mapped[bytes] = mapped_column(LargeBinary)
    mime: Mapped[str] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(Text, default="")
    credit: Mapped[str] = mapped_column(String(200), default="")
    authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    authorization_note: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ------------------------------------------------------------------------------------------ proposed scripts
# The English text is the proposed script; the others are AI translations. All need the mayor's office approval
# (and a native speaker's check, especially Amharic) before publication.
TITLE = {"he": "ברכת ראש העיר אבי סלמה", "en": "A welcome from Mayor Avi Salama",
         "fr": "Le mot de bienvenue du maire Avi Salama", "es": "La bienvenida del alcalde Avi Salama",
         "ru": "Приветствие мэра Ави Саламы", "am": "የከንቲባ አቪ ሳላማ የእንኳን ደህና መጣችሁ መልእክት"}
PROPOSED = {
    "he": ("ברוכים הבאים לנתניה! אנחנו שמחים שבחרתם בעיר שלנו כבית החדש שלכם.\n\n"
           "אנחנו יודעים שהתחלת חיים חדשים בארץ חדשה יכולה להיות מאתגרת. אמיגו נתניה, עוזר הבינה המלאכותית שלנו, ישמח "
           "לעזור לכם להכיר את הזכויות שלכם, להגיע לשירותי העירייה ולהרגיש בבית.\n\nנתניה מקבלת אתכם בברכה."),
    "en": ("Welcome to Netanya! We are happy that you have chosen our city as your new home.\n\n"
           "We know that starting a new life in a new country can be challenging. Amigo Netanya, our AI assistant, will be "
           "happy to help you understand your rights, access municipal services and feel at home.\n\n"
           "Netanya welcomes you."),
    "fr": ("Bienvenue à Netanya ! Nous sommes heureux que vous ayez choisi notre ville comme nouveau foyer.\n\n"
           "Nous savons que commencer une nouvelle vie dans un nouveau pays peut être difficile. Amigo Netanya, notre "
           "assistant d'intelligence artificielle, sera heureux de vous aider à comprendre vos droits, accéder aux "
           "services municipaux et vous sentir chez vous.\n\nNetanya vous souhaite la bienvenue."),
    "es": ("¡Bienvenidos a Netanya! Nos alegra que hayan elegido nuestra ciudad como su nuevo hogar.\n\n"
           "Sabemos que empezar una nueva vida en un nuevo país puede ser un desafío. Amigo Netanya, nuestro asistente de "
           "inteligencia artificial, estará encantado de ayudarles a conocer sus derechos, acceder a los servicios "
           "municipales y sentirse como en casa.\n\nNetanya les da la bienvenida."),
    "ru": ("Добро пожаловать в Нетанию! Мы рады, что вы выбрали наш город своим новым домом.\n\n"
           "Мы знаем, что начинать новую жизнь в новой стране бывает непросто. Амиго Нетания, наш помощник на основе "
           "искусственного интеллекта, с радостью поможет вам узнать свои права, получить доступ к городским услугам "
           "и почувствовать себя как дома.\n\nНетания рада вам."),
    "am": ("እንኳን ወደ ናታንያ በደህና መጡ! ከተማችንን አዲሱ ቤታችሁ አድርጋችሁ ስለመረጣችሁ ደስተኞች ነን።\n\n"
           "በአዲስ አገር አዲስ ሕይወት መጀመር ፈታኝ ሊሆን እንደሚችል እናውቃለን። የሰው ሰራሽ አስተውሎት ረዳታችን አሚጎ ናታንያ "
           "መብቶቻችሁን እንድትረዱ፣ የማዘጋጃ ቤት አገልግሎቶችን እንድታገኙ እና እቤታችሁ እንዳላችሁ እንዲሰማችሁ በደስታ "
           "ይረዳችኋል።\n\nናታንያ እንኳን ደህና መጣችሁ ትላለች።"),
}
# The mayor speaks Hebrew (the original); the other languages are AI-translated subtitles.
ORIGINAL_LANG = "he"
# earlier proposed texts: a still-unapproved script equal to one of these is upgraded to the current proposal
_OLD_PROPOSED_MARKERS = ("Amigo Netanya was created", "אמיגו נתניה נוצר", "Amigo Netanya a été", "Amigo Netanya fue",
                         "Амиго Нетания создан", "አሚጎ ናታንያ የተፈጠረው", "Amigo, our AI", "אמיגו, עוזר",
                         "Amigo, notre", "Amigo, nuestro", "Амиго, наш", "ረዳታችን አሚጎ መብቶቻችሁን")


def seed_scripts(db: Session) -> int:
    """Create the proposed scripts as drafts. Never overwrites an edited or approved script; an untouched draft of an
    earlier proposal is updated to the current one (and its stale recordings retired)."""
    n = 0
    for lang, text in PROPOSED.items():
        origin = "original" if lang == ORIGINAL_LANG else "ai_translated"
        s = db.get(WelcomeScript, lang)
        if s is None:
            db.add(WelcomeScript(language=lang, text=text, title=TITLE[lang], origin=origin, updated_by="system"))
            n += 1
        elif (s.status == ScriptStatus.draft and s.updated_by == "system" and s.text != text
              and any(m in s.text for m in _OLD_PROPOSED_MARKERS)):
            s.text, s.origin, s.updated_at = text, origin, utcnow()
            retire_stale(db, lang, text)
            n += 1
    return n


def retire_stale(db: Session, lang: str, text: str) -> int:
    """Pending recordings of a text that changed can never be approved: retire them."""
    n = 0
    for r in db.scalars(select(WelcomeRecording).where(WelcomeRecording.language == lang,
                                                       WelcomeRecording.status == RecStatus.pending)):
        if r.script_hash != text_hash(text):
            r.status = RecStatus.retired
            n += 1
    return n


# ------------------------------------------------------------------------------------------ helpers
def _enc(data: bytes) -> bytes:
    from .security.crypto import encrypt_bytes
    return encrypt_bytes(data)


def _dec(token: bytes) -> bytes:
    from .security.crypto import decrypt_bytes
    return decrypt_bytes(token)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()


_SENT = re.compile(r"(?<=[.!?።！？])\s+|\n+")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text or "") if s and s.strip()]


def _pcm48(ogg: bytes):
    """Decode audio (any container PyAV reads) to 48 kHz mono float32."""
    import av
    import numpy as np

    out = []
    with av.open(io.BytesIO(ogg)) as c:
        rs = av.AudioResampler(format="flt", layout="mono", rate=48000)
        for frame in c.decode(audio=0):
            for f in rs.resample(frame):
                out.append(f.to_ndarray().reshape(-1))
        for f in rs.resample(None):
            out.append(f.to_ndarray().reshape(-1))
    return np.concatenate(out).astype("float32") if out else np.zeros(0, dtype="float32")


def proportional_cues(text: str, duration: float) -> list[dict]:
    """Subtitle cues for a recording without per-sentence timing: sentence length shares the duration."""
    parts = sentences(text)
    total = sum(len(p) for p in parts) or 1
    t, out = 0.0, []
    for p in parts:
        d = duration * len(p) / total
        out.append({"start": round(t, 2), "end": round(t + d, 2), "text": p})
        t += d
    return out


# ------------------------------------------------------------------------------------------ recordings
class WelcomeError(Exception):
    pass


def active_consent(db: Session, *, clone: bool = False, cloud: bool = False) -> VoiceConsent | None:
    for c in db.scalars(select(VoiceConsent).order_by(VoiceConsent.id.desc())):
        if c.active() and (not clone or c.allows_clone) and (not cloud or c.allows_cloud):
            return c
    return None


def upload_recording(db: Session, lang: str, data: bytes, filename: str, actor: str) -> WelcomeRecording:
    """The mayor's own reading of the script (a real recording)."""
    from .security.malware import scan
    from .audio import ogg_opus

    if lang not in WELCOME_LANGS:
        raise WelcomeError("unsupported language")
    if len(data) > 25 * 1024 * 1024:
        raise WelcomeError("recording too large (25 MB at most)")
    res = scan(filename, data, media=True)
    if not res.accepted:
        raise WelcomeError(f"file refused: {res.detail}")
    consent = active_consent(db)
    if consent is None:
        raise WelcomeError("a recording of the mayor needs an active consent record")
    seed_scripts(db)
    db.flush()
    script = db.get(WelcomeScript, lang)
    if script is None:
        raise WelcomeError("this language has no welcome script")
    try:
        w = _pcm48(data)
    except Exception as e:  # noqa: BLE001
        raise WelcomeError(f"not a readable audio file: {type(e).__name__}") from e
    dur = len(w) / 48000
    if not 3 <= dur <= 300:
        raise WelcomeError("the recording must be between 3 seconds and 5 minutes")
    rec = WelcomeRecording(language=lang, kind=RecKind.mayor_recording, engine="recording", voice=filename[:120],
                           script_text=script.text, script_hash=text_hash(script.text),
                           ai_translated=script.origin == "ai_translated", audio_enc=_enc(ogg_opus(w, 48000)),
                           duration_s=round(dur, 2), cues=proportional_cues(script.text, dur), consent_id=consent.id,
                           created_by=actor)
    db.add(rec)
    db.flush()
    return rec


def decide(db: Session, rec: WelcomeRecording, approve: bool, actor: str, note: str = "") -> None:
    if rec.status not in (RecStatus.pending, RecStatus.approved, RecStatus.retired) and approve:
        raise WelcomeError("a rejected recording cannot be approved; generate a new one")
    if approve:
        script = db.get(WelcomeScript, rec.language)
        if script is None or script.status != ScriptStatus.approved:
            raise WelcomeError("the mayor's office must approve this language's script first")
        if text_hash(script.text) != rec.script_hash:
            raise WelcomeError("the script changed after this recording was made; generate it again")
        if rec.kind != RecKind.synthetic:
            c = db.get(VoiceConsent, rec.consent_id) if rec.consent_id else None
            if c is None or not c.active():
                raise WelcomeError("the consent for the mayor's voice is not active")
        if rec.video_enc:
            c = db.get(VoiceConsent, rec.likeness_consent_id) if rec.likeness_consent_id else None
            if c is None or not c.active() or not c.allows_likeness:
                raise WelcomeError("the consent for the animated photo is not active")
        for other in db.scalars(select(WelcomeRecording).where(WelcomeRecording.language == rec.language,
                                                               WelcomeRecording.published)):
            other.published = False
            other.status = RecStatus.retired
        rec.status, rec.published = RecStatus.approved, True
    else:
        rec.status, rec.published = RecStatus.rejected, False
    rec.decided_by, rec.decided_at, rec.decision_note = actor, utcnow(), note[:1000]


def attach_video(db: Session, rec: WelcomeRecording, data: bytes, filename: str, engine: str, actor: str) -> None:
    """Attach a talking-portrait video (lip-synced to this recording) — only with consent for an animated likeness."""
    import av

    from .security.malware import scan

    if rec.status != RecStatus.pending:
        raise WelcomeError("add the video to a recording that is still waiting for approval")
    consent = likeness_consent(db, rec.language)
    if consent is None:
        raise WelcomeError("an animated photo of the mayor needs an active consent that allows it for this language")
    if len(data) > 60 * 1024 * 1024:
        raise WelcomeError("video too large (60 MB at most)")
    res = scan(filename, data, media=True)
    if not res.accepted:
        raise WelcomeError(f"file refused: {res.detail}")
    try:
        with av.open(io.BytesIO(data)) as c:
            if not c.streams.video:
                raise WelcomeError("the file has no video")
            dur = float(c.duration or 0) / 1_000_000
    except WelcomeError:
        raise
    except Exception as e:  # noqa: BLE001
        raise WelcomeError(f"not a readable video: {type(e).__name__}") from e
    if abs(dur - rec.duration_s) > 2.0:
        raise WelcomeError(f"the video lasts {dur:.1f} s but the recording {rec.duration_s:.1f} s: lip-sync it to this recording")
    rec.video_enc, rec.video_engine, rec.likeness_consent_id = _enc(data), engine[:80] or "uploaded", consent.id




def likeness_consent(db: Session, lang: str) -> VoiceConsent | None:
    return next((c for c in db.scalars(select(VoiceConsent).order_by(VoiceConsent.id.desc()))
                 if c.active() and c.allows_likeness and lang in (c.languages or [])), None)


def revoke_consent(db: Session, consent: VoiceConsent, actor: str) -> int:
    """Revocation unpublishes everything made with the mayor's voice under this consent."""
    consent.revoked_at, consent.revoked_by = utcnow(), actor
    n = 0
    from sqlalchemy import or_
    for r in db.scalars(select(WelcomeRecording).where(or_(WelcomeRecording.consent_id == consent.id,
                                                           WelcomeRecording.likeness_consent_id == consent.id),
                                                       WelcomeRecording.published)):
        r.published, r.status = False, RecStatus.retired
        n += 1
    return n


def set_photo(db: Session, data: bytes, mime: str, actor: str, *, source: str = "", credit: str = "",
              authorized: bool = False, note: str = "") -> WelcomePhoto:
    from PIL import Image

    if len(data) > 8 * 1024 * 1024:
        raise WelcomeError("photo too large (8 MB at most)")
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        im = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        raise WelcomeError("not a readable image") from e
    im.thumbnail((640, 640))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86)  # re-encoded: strips metadata and anything hidden in the file
    p = db.get(WelcomePhoto, 1) or WelcomePhoto(id=1, image_enc=b"", mime="image/jpeg", updated_by=actor)
    p.image_enc, p.mime, p.source, p.credit = _enc(buf.getvalue()), "image/jpeg", source[:1000], credit[:200]
    p.authorized, p.authorization_note, p.updated_by, p.updated_at = authorized, note[:2000], actor, utcnow()
    db.merge(p)
    return p


# ------------------------------------------------------------------------------------------ public view
def subtitle_languages(db: Session) -> list[str]:
    """With the mayor speaking Hebrew: the languages whose approved text matches the Hebrew recording sentence by
    sentence (so each subtitle shows while he says that sentence)."""
    rec = published(db, ORIGINAL_LANG)
    own = {r.language for r in db.scalars(select(WelcomeRecording).where(WelcomeRecording.published))}
    out = set(own)
    if rec is not None:
        for s in db.scalars(select(WelcomeScript).where(WelcomeScript.status == ScriptStatus.approved)):
            if s.language != ORIGINAL_LANG and len(sentences(s.text)) == len(rec.cues or []):
                out.add(s.language)
    return sorted(out, key=WELCOME_LANGS.index)


def message_for(db: Session, lang: str, setting: dict) -> tuple[WelcomeRecording, list[dict], bool] | None:
    """(recording, cues, subtitles_translated) for a resident's language, or None."""
    if setting.get("spoken", "he") == "he":
        if lang not in subtitle_languages(db):
            return None
        own = published(db, lang)       # a language with its own published recording is spoken in that language
        if own is not None:
            return own, own.cues, own.ai_translated
        rec = published(db, ORIGINAL_LANG)
        if lang == ORIGINAL_LANG:
            return rec, rec.cues, False
        script = db.get(WelcomeScript, lang)
        cues = [{**c, "text": t} for c, t in zip(rec.cues, sentences(script.text))]
        return rec, cues, script.origin == "ai_translated"
    rec = published(db, lang)
    return (rec, rec.cues, rec.ai_translated) if rec else None


def public_state(db: Session, setting: dict) -> dict:
    if not setting.get("enabled"):
        return {"enabled": False}
    if setting.get("spoken", "he") == "he":
        langs = subtitle_languages(db)
    else:
        langs = sorted({r.language for r in db.scalars(select(WelcomeRecording).where(WelcomeRecording.published))},
                       key=WELCOME_LANGS.index)
    photo = db.get(WelcomePhoto, 1)
    show_photo = bool(photo and photo.authorized and setting.get("show_photo", True))
    return {"enabled": bool(langs), "languages": langs, "titles": {k: TITLE[k] for k in langs},
            "photo": f"/api/public/welcome/photo?v={int(photo.updated_at.timestamp())}" if show_photo else None,
            "photo_credit": photo.credit if show_photo else None}


def published(db: Session, lang: str) -> WelcomeRecording | None:
    return db.scalar(select(WelcomeRecording).where(WelcomeRecording.language == lang, WelcomeRecording.published))


def audio_bytes(rec: WelcomeRecording) -> bytes:
    return _dec(rec.audio_enc)
