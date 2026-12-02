"""Avatar generation through ElevenLabs (simulated): prompts, faces, lip-synced clips, plan errors."""
import io

import httpx
import numpy as np
import pytest

from mks import avatar_gen as G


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


def test_plan_error_is_explained(monkeypatch):
    monkeypatch.setattr(G, "_key", lambda: "k")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(402, json={"detail": {"code": "paid_plan_required"}}))
    with pytest.raises(G.GenError, match="Pro plan"):
        G._generate("image", {"model_id": "gpt-image-1", "prompt": "x"})


def test_prompt_always_asks_for_an_invented_person(llm):
    llm.json_replies = [{"prompt": "A warm woman around 50 with short grey-brown hair and glasses."}]
    p = G.image_prompt("middle-aged woman")
    assert p.startswith("A warm woman around 50") and "invented person" in p and "lips closed" in p


def test_faces_then_clips(client, admin, db, llm, monkeypatch):
    from mks import avatar as A
    llm.json_replies = [{"prompt": "A friendly woman in her fifties."}]
    calls = []

    def fake_generate(kind, body, timeout_s=900):
        calls.append((kind, body["model_id"]))
        if kind == "image":
            from PIL import Image
            b = io.BytesIO(); Image.new("RGB", (64, 64), (200, 180, 160)).save(b, "PNG")
            return b.getvalue(), "image/png", f"img{len(calls)}"
        assert body["image"]["type"] == "inline_base64" and body["audio"]["mime_type"] == "audio/wav"
        return _mp4(4), "video/mp4", f"vid{len(calls)}"

    monkeypatch.setattr(G, "_generate", fake_generate)
    monkeypatch.setattr(G, "_speech_wav", lambda text, lang: G._quiet_wav(3))
    ids = G.generate_faces(db, "A warm middle-aged woman", "gemini-2.5-flash-image", 2, "test")
    assert len(ids) == 2 and calls == [("image", "gemini-2.5-flash-image")] * 2
    made = G.generate_clips(db, ids[1], ["idle", "talking"], "test")
    assert set(made) == {"idle", "talking"} and calls[-1] == ("video", "creatify-aurora-2")
    assert db.get(A.AvatarClip, "talking").source.startswith("ElevenLabs creatify-aurora-2")
    st = client.get("/api/admin/avatar", headers=admin).json()
    assert [f["chosen"] for f in st["faces"]] == [True, False]       # newest first; the used one is marked
    r = client.post("/api/admin/avatar/generate/faces", headers=admin, json={"description": "A warm woman, 50", "count": 2})
    assert r.status_code == 200 and r.json()["job_id"]
    assert client.post("/api/admin/avatar/generate/clips", headers=admin, json={"face_id": ids[0]}).status_code == 409


def test_plan_error_is_not_retried(db, monkeypatch):
    from mks import worker
    from mks.lifecycle import enqueue
    from mks.models import Job
    monkeypatch.setattr(G, "generate_faces", lambda *a, **k: (_ for _ in ()).throw(G.GenError("needs an ElevenLabs Pro plan or above")))
    job = enqueue(db, "avatar_generate", {"step": "faces", "description": "x" * 20, "model": "gpt-image-1"}, requested_by="t")
    db.commit()
    assert worker.process_one() is True
    db.expire_all()
    j = db.get(Job, job.id)
    assert j.status.value == "failed" and "Pro plan" in j.error and "PermanentJobError" in j.error
