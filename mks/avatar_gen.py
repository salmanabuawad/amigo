"""Amigo's realistic avatar, generated through ElevenLabs with the local AI writing the instructions.

  1. faces  — the local AI turns the administrator's description of Amigo into an image prompt for an invented person;
              ElevenLabs (POST /v1/flows/image) draws candidate portraits; the administrator chooses one.
  2. clips  — ElevenLabs Creatify Aurora 2 (POST /v1/flows/video) lip-syncs the chosen portrait:
              talking   to a short warm sentence in Amigo's ElevenLabs voice,
              idle / listening  to near-silence (natural movement, mouth closed).
              The clips are stored as Amigo's avatar clips (mks.avatar) after conversion when needed.

Runs in the background worker (each generation takes from seconds to a few minutes). ElevenLabs' image and video
generation endpoints need a Pro plan or above: a 402 is reported to the administrator as such.
Nothing about residents is sent: only the description-derived prompt, the portrait and Amigo's own sample sentence."""
from __future__ import annotations

import base64
import io
import time
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, LargeBinary, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base

API = "https://api.elevenlabs.io"
IMAGE_MODELS = ("gemini-2.5-flash-image", "gpt-image-1.5", "gpt-image-1", "gemini-3-pro-image")
VIDEO_MODEL = "creatify-aurora-2"


class AvatarFace(Base):
    __tablename__ = "avatar_faces"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    prompt: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(60))
    generation_id: Mapped[str] = mapped_column(String(120), default="")
    data: Mapped[bytes] = mapped_column(LargeBinary)
    mime: Mapped[str] = mapped_column(String(40), default="image/png")
    chosen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class GenError(Exception):
    pass


FACE_RULES = ("Photorealistic head-and-shoulders portrait photograph of an invented person (not any real or famous "
              "individual). Looking straight at the camera, face centered and fully visible, relaxed natural expression "
              "with lips closed, soft even studio light, plain soft light-blue background, square 1:1, no text, no logo.")

PROMPT_SYSTEM = """You write image-generation prompts. The administrator of AMIGO — the friendly voice assistant of
Netanya municipality for new immigrants — describes how Amigo should look. Write ONE English prompt (at most 70 words)
describing that person's appearance: apparent age, hair, face, clothing, warmth of expression. It must describe an
invented person, never a real or famous one, and never mention any real name. Answer with JSON only:
{"prompt": "..."}"""


def _key() -> str:
    from .speech.tts import eleven_config
    key = eleven_config()["api_key"]
    if not key:
        raise GenError("no ElevenLabs API key (Assistant → AI models → Voice)")
    return key


def _check(r) -> dict:
    if r.status_code == 402:
        raise GenError("ElevenLabs refused: image and video generation need an ElevenLabs Pro plan or above "
                       "(this account's plan does not include it)")
    if r.status_code >= 400:
        raise GenError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    return r.json()


def _generate(kind: str, body: dict, timeout_s: int = 900) -> tuple[bytes, str, str]:
    """Start a flows generation, wait for it, download the output: (bytes, mime, generation id)."""
    import httpx

    key = _key()
    gid = _check(httpx.post(f"{API}/v1/flows/{kind}", headers={"xi-api-key": key}, json=body, timeout=120))["id"]
    deadline = time.monotonic() + timeout_s
    while True:
        g = _check(httpx.get(f"{API}/v1/flows/{kind}/{gid}", headers={"xi-api-key": key}, timeout=60))
        if g.get("status") == "completed":
            break
        if g.get("status") == "failed":
            raise GenError(f"ElevenLabs could not generate the {kind}: {str(g.get('error') or g)[:300]}")
        if time.monotonic() > deadline:
            raise GenError(f"the {kind} generation did not finish in {timeout_s // 60} minutes (id {gid})")
        time.sleep(4)
    data = httpx.get(g["content_url"], timeout=300).content
    return data, g.get("content_mime_type") or "", gid


def image_prompt(description: str) -> str:
    """The local AI writes the appearance; the fixed rules keep it an invented, centered, lip-sync-ready portrait."""
    from .ai.local import LLMUnavailable, get_llm
    try:
        out = get_llm().chat_json([{"role": "system", "content": PROMPT_SYSTEM},
                                   {"role": "user", "content": description}],
                                  max_tokens=220, temperature=0.4, interactive=True)
        look = str(out.get("prompt") or "").strip() if isinstance(out, dict) else ""
    except LLMUnavailable:
        look = ""
    return f"{look or description} {FACE_RULES}".strip()[:1800]


def generate_faces(db: Session, description: str, model: str, count: int, actor: str) -> list[int]:
    if model not in IMAGE_MODELS:
        raise GenError(f"image model must be one of {', '.join(IMAGE_MODELS)}")
    prompt = image_prompt(description)
    ids = []
    for _ in range(max(1, min(count, 4))):
        body = {"model_id": model, "prompt": prompt, "aspect_ratio": "1:1"}
        data, mime, gid = _generate("image", body, timeout_s=300)
        f = AvatarFace(description=description[:2000], prompt=prompt, model=model, generation_id=gid, data=data,
                       mime=mime or "image/png", created_by=actor)
        db.add(f)
        db.flush()
        ids.append(f.id)
        db.commit()
    return ids


def _wav(samples, rate: int) -> bytes:
    import soundfile as sf
    b = io.BytesIO()
    sf.write(b, samples, rate, format="WAV", subtype="PCM_16")
    return b.getvalue()


def _speech_wav(text: str, lang: str) -> bytes:
    """Amigo's own voice (ElevenLabs) saying the sample sentence, as WAV."""
    from .speech.audio import decode
    from .speech.tts import ElevenLabsTTS
    t = ElevenLabsTTS()
    ok, why = t.available()
    if not ok:
        raise GenError(why)
    return _wav(decode(t.synthesize(text, lang)), 16000)


def _quiet_wav(seconds: float) -> bytes:
    import numpy as np
    rng = np.random.default_rng(7)
    return _wav((rng.standard_normal(int(16000 * seconds)) * 0.0008).astype("float32"), 16000)


TALK_LINE = {"he": "שלום! אני אמיגו נתניה, ואני כאן כדי לעזור לכם להכיר את הזכויות שלכם ולהרגיש בבית בנתניה.",
             "en": "Hello! I'm Amigo Netanya, and I'm here to help you learn your rights and feel at home in Netanya."}


def generate_clips(db: Session, face_id: int, states: list[str], actor: str, lang: str = "he") -> dict:
    from .avatar import save_clip

    face = db.get(AvatarFace, face_id)
    if face is None:
        raise GenError("portrait not found")
    image = {"type": "inline_base64", "content_base64": base64.b64encode(face.data).decode(),
             "mime_type": face.mime if face.mime in ("image/jpeg", "image/png", "image/webp") else "image/png"}
    made = {}
    for state in states:
        audio = _speech_wav(TALK_LINE.get(lang, TALK_LINE["en"]), lang) if state == "talking" else \
            _quiet_wav(7.0 if state == "idle" else 6.0)
        body = {"model_id": VIDEO_MODEL, "resolution": "720p", "image": image,
                "audio": {"type": "inline_base64", "content_base64": base64.b64encode(audio).decode(),
                          "mime_type": "audio/wav"}}
        data, mime, gid = _generate("video", body)
        clip = save_clip(db, state, data, f"{state}.mp4", actor, source=f"ElevenLabs {VIDEO_MODEL} · portrait #{face.id} · {gid}")
        made[state] = clip.duration_s
        db.commit()
    for f in db.scalars(select(AvatarFace)):
        f.chosen = f.id == face.id
    db.commit()
    return made
