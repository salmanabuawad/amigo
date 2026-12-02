"""Amigo's realistic avatar: short video clips made in ElevenLabs (ElevenCreative → Avatars) and uploaded by an
administrator. The resident app plays the clip of Amigo's current state, muted, while the voice comes from the
text-to-speech as before: talking while she speaks, listening while the microphone is open, idle otherwise.
ElevenLabs avatars are pre-rendered videos (no live lip-sync of each answer), so a talking loop is used."""
from __future__ import annotations

import io
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base

STATES = ("idle", "listening", "thinking", "talking")
REQUIRED = ("idle", "talking")


class AvatarClip(Base):
    __tablename__ = "avatar_clips"
    state: Mapped[str] = mapped_column(String(20), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)          # public content: stored as is
    mime: Mapped[str] = mapped_column(String(40))
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(300), default="")
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)   # mouth-shape sheet: levels, cols, rows, tile size
    updated_by: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc))


class AvatarError(Exception):
    pass


PLAYABLE = {"h264", "vp8", "vp9", "av1"}   # what every browser plays (HEVC and MPEG-4 Part 2 are not)


def to_h264(data: bytes, max_side: int = 720) -> tuple[bytes, int, int]:
    """Re-encode a clip as H.264 MP4 (no sound, fast start), at most max_side pixels on the long side."""
    import os
    import tempfile

    import av

    src = av.open(io.BytesIO(data))
    vin = src.streams.video[0]
    w, h = vin.codec_context.width, vin.codec_context.height
    scale = min(1.0, max_side / max(w, h))
    ow, oh = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
    rate = vin.average_rate or 25
    fd, path = tempfile.mkstemp(suffix=".mp4")   # fast start rewrites the file: needs a real file
    os.close(fd)
    try:
        _encode(src, path, rate, ow, oh)
        with open(path, "rb") as f:
            return f.read(), ow, oh
    finally:
        src.close()
        os.unlink(path)


def _encode(src, path: str, rate, ow: int, oh: int) -> None:
    import av

    with av.open(path, "w", format="mp4", options={"movflags": "+faststart"}) as out:
        st = out.add_stream("libx264", rate=rate)
        st.width, st.height, st.pix_fmt = ow, oh, "yuv420p"
        st.options = {"crf": "23", "preset": "veryfast"}
        for frame in src.decode(video=0):
            frame = frame.reformat(width=ow, height=oh, format="yuv420p")
            frame.pts = None
            for pkt in st.encode(frame):
                out.mux(pkt)
        for pkt in st.encode(None):
            out.mux(pkt)


def save_clip(db: Session, state: str, data: bytes, filename: str, actor: str, source: str = "") -> AvatarClip:
    import av

    from .security.malware import scan

    if state not in STATES:
        raise AvatarError(f"state must be one of {', '.join(STATES)}")
    if not data or len(data) > 40 * 1024 * 1024:
        raise AvatarError("the clip must be 40 MB at most")
    res = scan(filename, data, media=True)
    if not res.accepted:
        raise AvatarError(f"file refused: {res.detail}")
    try:
        with av.open(io.BytesIO(data)) as c:
            if not c.streams.video:
                raise AvatarError("the file has no video")
            vs = c.streams.video[0]
            dur = float(c.duration or 0) / 1_000_000
            w, h = vs.codec_context.width, vs.codec_context.height
            fmt = c.format.name
            codec = vs.codec_context.name
    except AvatarError:
        raise
    except Exception as e:  # noqa: BLE001
        raise AvatarError(f"not a readable video: {type(e).__name__}") from e
    if not 1.5 <= dur <= 60:
        raise AvatarError(f"the clip lasts {dur:.1f} s; use 2–60 seconds (a short loop)")
    mime = "video/webm" if "webm" in fmt else "video/mp4"
    if codec not in PLAYABLE or max(w, h) > 1280 or ("mp4" not in fmt and "webm" not in fmt):
        try:
            data, w, h = to_h264(data)
        except Exception as e:  # noqa: BLE001
            raise AvatarError(f"could not convert the video ({codec}): {type(e).__name__}") from e
        mime = "video/mp4"
    clip = db.get(AvatarClip, state) or AvatarClip(state=state, data=b"", mime=mime, updated_by=actor)
    clip.data, clip.mime, clip.duration_s, clip.width, clip.height = data, mime, round(dur, 2), w, h
    clip.source, clip.updated_by, clip.updated_at = source[:300], actor, datetime.now(timezone.utc)
    db.merge(clip)
    return clip


def save_visemes(db: Session, data: bytes, meta: dict, actor: str, source: str = "") -> AvatarClip:
    """The mouth-shape sheet (tiles from closed to open, cut from the talking clip): lips that follow each answer."""
    from PIL import Image

    if not data or len(data) > 8 * 1024 * 1024:
        raise AvatarError("the sheet must be 8 MB at most")
    try:
        im = Image.open(io.BytesIO(data))
        w, h = im.size
        im.verify()
    except Exception as e:  # noqa: BLE001
        raise AvatarError("not a readable image") from e
    try:
        levels, cols, rows = int(meta["levels"]), int(meta["cols"]), int(meta["rows"])
    except (KeyError, TypeError, ValueError) as e:
        raise AvatarError("meta needs levels, cols and rows") from e
    if not (2 <= levels <= cols * rows <= 64) or w % cols or h % rows:
        raise AvatarError("the sheet does not match its levels / cols / rows")
    clip = db.get(AvatarClip, "visemes") or AvatarClip(state="visemes", data=b"", mime="image/jpeg", updated_by=actor)
    clip.data, clip.mime, clip.width, clip.height, clip.duration_s = data, "image/jpeg", w, h, 0.0
    box = meta.get("box") or [0, 0, 1, 1]            # where the tiles sit in the clip (fractions: x, y, w, h)
    try:
        box = [float(v) for v in box][:4]
    except (TypeError, ValueError) as e:
        raise AvatarError("box must be four numbers") from e
    if len(box) != 4 or not all(0 <= v <= 1 for v in box) or box[0] + box[2] > 1.001 or box[1] + box[3] > 1.001:
        raise AvatarError("box must lie inside the clip")
    clip.meta = {"levels": levels, "cols": cols, "rows": rows, "tile_w": w // cols, "tile_h": h // rows, "box": box}
    clip.source, clip.updated_by, clip.updated_at = source[:300], actor, datetime.now(timezone.utc)
    db.merge(clip)
    return clip


def public_state(db: Session, setting: dict) -> dict:
    from sqlalchemy import select

    clips = {c.state: c for c in db.scalars(select(AvatarClip))}
    sheet = clips.pop("visemes", None)
    ready = all(s in clips for s in REQUIRED)
    if setting.get("mode") != "video" or not ready:
        return {"mode": "illustrated" if setting.get("mode") == "illustrated" else "orb"}
    idle = clips["idle"]
    out = {"mode": "video", "aspect": round(idle.width / idle.height, 4) if idle.height else 1,
           "clips": {s: f"/api/public/avatar/{s}.{'webm' if c.mime == 'video/webm' else 'mp4'}"
                        f"?v={int(c.updated_at.timestamp())}" for s, c in clips.items()}}
    if sheet is not None:
        out["visemes"] = {"url": f"/api/public/avatar/visemes.jpg?v={int(sheet.updated_at.timestamp())}", **sheet.meta}
    return out
