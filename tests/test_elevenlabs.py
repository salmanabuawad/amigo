"""ElevenLabs voice provider: request shape, PCM -> OGG, fallback to the local voice."""
import httpx
import numpy as np

from mks import speech
from mks.speech.settings import get_settings
from mks.speech.tts import ElevenLabsTTS


def _env(monkeypatch, **kv):
    for k, v in kv.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


def test_unavailable_without_key(monkeypatch):
    _env(monkeypatch, MKS_ELEVENLABS_API_KEY="")
    assert ElevenLabsTTS().available()[0] is False
    get_settings.cache_clear()


def test_request_and_ogg(monkeypatch):
    _env(monkeypatch, MKS_ELEVENLABS_API_KEY="k", MKS_ELEVENLABS_VOICE_HE="heVoice")
    seen = {}
    pcm = (np.sin(np.linspace(0, 200, 24000)) * 8000).astype("<i2").tobytes()

    def fake_post(url, params, headers, json, timeout):
        seen.update(url=url, params=params, headers=headers, json=json)
        return httpx.Response(200, content=pcm)

    monkeypatch.setattr(httpx, "post", fake_post)
    out = ElevenLabsTTS().synthesize("שלום", "he")
    assert out[:4] == b"OggS"
    assert seen["url"].endswith("/text-to-speech/heVoice")
    assert seen["params"] == {"output_format": "pcm_24000"}
    assert seen["headers"]["xi-api-key"] == "k"
    assert seen["json"]["language_code"] == "he"
    get_settings.cache_clear()


def test_chain_prefers_elevenlabs_then_local(monkeypatch):
    _env(monkeypatch, MKS_ELEVENLABS_API_KEY="k", MKS_TTS_PROVIDER="elevenlabs", MKS_VOICE_LOCAL_ONLY="false",
         MKS_VOICE_ALLOW_NONCOMMERCIAL="true")
    names = [p.name for p in speech.tts_chain("he")]
    assert names[0] == "elevenlabs" and "phonikud" in names
    _env(monkeypatch, MKS_VOICE_LOCAL_ONLY="true")
    assert "elevenlabs" not in [p.name for p in speech.tts_chain("he")]
    get_settings.cache_clear()


def test_key_in_database_is_encrypted_and_hidden(client, admin, db):
    from mks import appsettings
    from mks.appsettings import AppSetting
    from mks.speech.tts import eleven_config

    key = "sk_" + "a1b2c3d4" * 6
    r = client.put("/api/admin/settings/voice.elevenlabs", headers=admin,
                   json={"enabled": True, "api_key": key, "languages": ["he", "en", "xx"], "voice_id": "abcDEF123456"})
    assert r.status_code == 200, r.text
    out = r.json()["value"]
    assert out["api_key_set"] is True and "api_key_enc" not in out and key not in r.text
    assert out["languages"] == ["he", "en"]
    stored = db.get(AppSetting, "voice.elevenlabs").value
    assert stored["api_key_enc"] and key not in str(stored)
    appsettings._cache.clear()
    assert eleven_config()["api_key"] == key and eleven_config()["enabled"] is True
    # saving without a key keeps it; the GET never returns it
    r = client.put("/api/admin/settings/voice.elevenlabs", headers=admin, json={"enabled": True, "model": "eleven_v3"})
    assert r.json()["value"]["api_key_set"] is True
    g = client.get("/api/admin/settings/voice.elevenlabs", headers=admin)
    assert key not in g.text and g.json()["value"]["api_key_set"] is True
    # audit log carries no key
    assert key not in client.get("/api/admin/audit?limit=20", headers=admin).text
    # bad key refused; clearing works
    assert client.put("/api/admin/settings/voice.elevenlabs", headers=admin, json={"api_key": "MKS_X=s"}).status_code == 422
    r = client.put("/api/admin/settings/voice.elevenlabs", headers=admin, json={"clear_api_key": True})
    assert r.json()["value"]["api_key_set"] is False
    appsettings._cache.clear()


def test_persona_proposal_by_local_ai(client, admin, llm, monkeypatch):
    import mks.speech.tts as tts
    from mks import appsettings
    voices = [{"voice_id": "warmFemale01", "name": "Lily", "category": "premade", "labels": {"gender": "female", "age": "young"}, "description": ""},
              {"voice_id": "deepMale0002", "name": "George", "category": "premade", "labels": {"gender": "male"}, "description": ""}]
    monkeypatch.setattr(tts, "eleven_voices", lambda: voices)
    llm.json_replies = [{"voice_id": "warmFemale01", "stability": 0.35, "similarity_boost": 0.8, "style": 0.9, "speed": 3,
                      "reason": "Young, warm female voice."}]
    r = client.post("/api/admin/voice/persona", headers=admin, json={"description": "A warm, cheerful young woman, patient"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["voice_id"] == "warmFemale01" and out["voice_settings"]["speed"] == 1.2 and out["voice_settings"]["style"] == 0.9
    # saving stores the persona and the settings; the key is untouched
    r = client.put("/api/admin/settings/voice.elevenlabs", headers=admin,
                   json={"voice_id": out["voice_id"], "voice_settings": out["voice_settings"], "persona": out["persona"]})
    assert r.json()["value"]["voice_settings"]["stability"] == 0.35 and r.json()["value"]["persona"].startswith("A warm")
    appsettings._cache.clear()


def test_persona_filters_gender_and_age():
    from mks.api.routers.ops import _filter_voices
    vs = [{"voice_id": "a", "labels": {"gender": "female", "age": "young"}},
          {"voice_id": "b", "labels": {"gender": "female", "age": "middle_aged"}},
          {"voice_id": "c", "labels": {"gender": "male", "age": "middle_aged"}}]
    assert [v["voice_id"] for v in _filter_voices(vs, "A warm middle-aged woman around 50")] == ["b"]
    assert [v["voice_id"] for v in _filter_voices(vs, "אישה חמה בגיל העמידה")] == ["b"]
    assert [v["voice_id"] for v in _filter_voices(vs, "friendly and clear")] == ["a", "b", "c"]


def test_model_per_language(monkeypatch):
    import httpx
    from mks.speech import tts
    monkeypatch.setattr(tts, "eleven_config", lambda: {"api_key": "k", "model": "eleven_v3", "voice_id": "v", "voices": {},
                                                       "languages": ["am", "he"], "enabled": True, "voice_settings": {},
                                                       "models": {"am": "eleven_v4_turbo"}})
    seen = []
    pcm = (np.sin(np.linspace(0, 50, 2400)) * 4000).astype("<i2").tobytes()
    monkeypatch.setattr(httpx, "post", lambda url, params, headers, json, timeout: seen.append(json["model_id"]) or httpx.Response(200, content=pcm))
    tts.ElevenLabsTTS().synthesize("ሰላም", "am")
    tts.ElevenLabsTTS().synthesize("שלום", "he")
    assert seen == ["eleven_v4_turbo", "eleven_v3"]
