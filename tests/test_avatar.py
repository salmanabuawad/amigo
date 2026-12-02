"""Amigo's avatar clips: upload, validation, switching to video mode, public serving."""
import io

import numpy as np


def _mp4(seconds: float) -> bytes:
    import av
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp4") as out:
        s = out.add_stream("mpeg4", rate=10)
        s.width = s.height = 64
        s.pix_fmt = "yuv420p"
        for i in range(int(seconds * 10)):
            fr = av.VideoFrame.from_ndarray(np.full((64, 64, 3), i % 255, dtype=np.uint8), format="rgb24")
            for pkt in s.encode(fr):
                out.mux(pkt)
        for pkt in s.encode(None):
            out.mux(pkt)
    return buf.getvalue()


def test_video_mode_needs_idle_and_talking(client, admin):
    assert client.get("/api/public/avatar").json()["mode"] in ("orb", "illustrated")   # never video without clips
    assert client.put("/api/admin/avatar", headers=admin, json={"mode": "video"}).status_code == 409
    up = lambda state, data: client.post(f"/api/admin/avatar/{state}", headers=admin, data={"source": "ElevenCreative"},
                                         files={"file": (f"{state}.mp4", data, "video/mp4")})
    assert up("idle", _mp4(0.5)).status_code == 422                       # too short for a loop
    assert up("dance", _mp4(3)).status_code == 422                        # unknown state
    assert up("idle", b"not a video").status_code == 422
    assert up("idle", _mp4(3)).status_code == 200
    assert client.put("/api/admin/avatar", headers=admin, json={"mode": "video"}).status_code == 409
    assert up("talking", _mp4(4)).status_code == 200
    assert client.put("/api/admin/avatar", headers=admin, json={"mode": "video"}).status_code == 200
    pub = client.get("/api/public/avatar").json()
    assert pub["mode"] == "video" and set(pub["clips"]) == {"idle", "talking"}
    import av
    full = client.get(pub["clips"]["talking"]).content
    with av.open(io.BytesIO(full)) as c:          # converted from MPEG-4 Part 2 to H.264 (browsers cannot play it)
        assert c.streams.video[0].codec_context.name == "h264"
    r = client.get(pub["clips"]["talking"], headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and len(r.content) == 10
    # a required clip cannot be removed while in use
    assert client.delete("/api/admin/avatar/talking", headers=admin).status_code == 409
    client.put("/api/admin/avatar", headers=admin, json={"mode": "illustrated"})
    assert client.get("/api/public/avatar").json()["mode"] in ("orb", "illustrated")   # never video without clips
    assert client.delete("/api/admin/avatar/talking", headers=admin).status_code == 200


def test_loudness_track_follows_the_voice():
    from mks.api.routers.public import ENV_FPS, loudness_track
    from mks.speech.audio import ogg_opus
    rate = 24000
    t = np.arange(rate * 2) / rate
    voice = np.sin(2 * np.pi * 220 * t) * (0.5 * (np.sin(2 * np.pi * 3 * t) > 0))   # 3 "syllables" a second
    wave = np.concatenate([voice, np.zeros(rate // 2)]).astype("float32")           # then half a second of silence
    env = loudness_track(ogg_opus(wave, rate))
    assert abs(len(env) - 2.5 * ENV_FPS) <= 2
    assert set(env[-8:]) == {"0"}                                   # silence: mouth closed
    assert "f" in env and env.count("0") > 10                       # opens on syllables, closes between them


def test_visemes_sheet(client, admin):
    import io as _io
    import json
    from PIL import Image
    b = _io.BytesIO(); Image.new("RGB", (4 * 96, 2 * 144), (200, 180, 160)).save(b, "JPEG")
    up = lambda meta: client.post("/api/admin/avatar/visemes", headers=admin, data={"meta": json.dumps(meta)},
                                  files={"file": ("v.jpg", b.getvalue(), "image/jpeg")})
    assert up({"levels": 8, "cols": 3, "rows": 2}).status_code == 422          # 384 is not divisible by 3... 
    r = up({"levels": 8, "cols": 4, "rows": 2})
    assert r.status_code == 200 and r.json()["tile_w"] == 96 and r.json()["tile_h"] == 144
    for st in ("idle", "talking"):
        client.post(f"/api/admin/avatar/{st}", headers=admin, files={"file": (f"{st}.mp4", _mp4(3), "video/mp4")})
    client.put("/api/admin/avatar", headers=admin, json={"mode": "video"})
    pub = client.get("/api/public/avatar").json()
    assert pub["visemes"]["levels"] == 8 and pub["aspect"] == 1 and "visemes" not in pub["clips"]
    assert client.get(pub["visemes"]["url"]).headers["content-type"] == "image/jpeg"
    client.put("/api/admin/avatar", headers=admin, json={"mode": "illustrated"})
