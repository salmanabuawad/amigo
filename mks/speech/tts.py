"""Text-to-speech providers. Each says which languages it speaks, whether the text goes to a cloud service and
whether its voice is licensed for non-commercial use only; mks.speech picks one per reply (from MuniFlow)."""
from __future__ import annotations

import logging
import threading
import time
from xml.sax.saxutils import escape

from mks.speech.settings import get_settings
from mks.speech.audio import ogg_opus
from mks.speech.errors import SpeechError
from mks.speech.stt import LOCALES, azure_available, azure_config
from mks.speech.text import sentences, speakable

log = logging.getLogger("mks.speech")


class TTSProvider:
    name = ""
    cloud = False
    noncommercial = False
    license = ""
    languages: frozenset[str] = frozenset()

    def available(self) -> tuple[bool, str]:
        return True, ""

    def voice(self, language: str) -> str:
        return ""

    def synthesize(self, text: str, language: str) -> bytes:
        """OGG/Opus of the already speakable text."""
        raise NotImplementedError

    def info(self) -> dict:
        ok, why = self.available()
        return {"name": self.name, "cloud": self.cloud, "noncommercial": self.noncommercial, "license": self.license,
                "languages": sorted(self.languages), "available": ok, "detail": why}


# ------------------------------------------------------------------ Azure Speech (cloud)
# preferred voices, used only when the region's catalog has them (else the locale's first neural voice)
_AZURE_PREFERRED = {"he": ("he-IL-HilaNeural", "he-IL-AvriNeural"), "am": ("am-ET-MekdesNeural", "am-ET-AmehaNeural"),
                    "en": ("en-US-JennyNeural", "en-US-AriaNeural", "en-US-GuyNeural"),
                    "fr": ("fr-FR-DeniseNeural", "fr-FR-HenriNeural")}


class AzureTTS(TTSProvider):
    name = "azure"
    cloud = True
    license = "Microsoft Azure Speech (paid service)"
    languages = frozenset(LOCALES)

    def __init__(self):
        self._catalog: dict[str, list[str]] | None = None
        self._catalog_at = 0.0
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        return azure_available()

    def catalog(self) -> dict[str, list[str]]:
        """The region's voices per language (refreshed daily)."""
        with self._lock:
            if self._catalog is None or time.monotonic() - self._catalog_at > 86400:
                sdk, config = azure_config()
                result = sdk.SpeechSynthesizer(speech_config=config, audio_config=None).get_voices_async().get()
                if result.reason != sdk.ResultReason.VoicesListRetrieved:
                    raise SpeechError(f"Azure voice catalog unavailable: {result.error_details}"[:200])
                cat: dict[str, list[str]] = {}
                for v in result.voices:
                    for code, locale in LOCALES.items():
                        if v.locale == locale:
                            cat.setdefault(code, []).append(v.short_name)
                self._catalog, self._catalog_at = cat, time.monotonic()
            return self._catalog

    def voice(self, language: str) -> str:
        names = self.catalog().get(language, [])
        wanted = getattr(get_settings(), f"azure_voice_{language}", "")
        for v in ((wanted,) if wanted else ()) + _AZURE_PREFERRED.get(language, ()):
            if v in names:
                return v
        if wanted:
            log.warning("Azure voice %s is not in the catalog of this region", wanted)
        neural = [n for n in names if n.endswith("Neural")]
        if not (neural or names):
            raise SpeechError(f"Azure has no voice for {LOCALES[language]} in this region")
        return (neural or names)[0]

    def synthesize(self, text: str, language: str) -> bytes:
        sdk, config = azure_config()
        config.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Ogg48Khz16BitMonoOpus)
        voice = self.voice(language)
        ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{LOCALES[language]}">'
                f'<voice name="{voice}">{escape(text)}</voice></speak>')
        result = sdk.SpeechSynthesizer(speech_config=config, audio_config=None).speak_ssml_async(ssml).get()
        if result.reason != sdk.ResultReason.SynthesizingAudioCompleted:
            details = getattr(result, "cancellation_details", None)
            raise SpeechError(f"Azure synthesis failed: {getattr(details, 'error_details', result.reason)}"[:200])
        return bytes(result.audio_data)


# ------------------------------------------------------------------ ElevenLabs (cloud)
def eleven_voices() -> list[dict]:
    """The voices this ElevenLabs account can use (its own and the premade ones), with their labels."""
    import httpx  # noqa: PLC0415

    key = eleven_config()["api_key"]
    if not key:
        raise SpeechError("no ElevenLabs API key")
    try:
        r = httpx.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key}, timeout=20)
    except httpx.HTTPError as e:
        raise SpeechError(f"ElevenLabs unreachable: {type(e).__name__}") from e
    if r.status_code != 200:
        raise SpeechError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
    out = []
    for v in r.json().get("voices", []):
        labels = v.get("labels") or {}
        if "Amigo Netanya -" in (v.get("name") or ""):   # never offer the mayor's consented clone as the avatar
            continue
        out.append({"voice_id": v.get("voice_id"), "name": v.get("name"), "category": v.get("category"),
                    "labels": {k: labels[k] for k in ("gender", "age", "accent", "description", "use_case",
                                                       "descriptive", "language") if labels.get(k)},
                    "description": (v.get("description") or "")[:160]})
    return out


def eleven_config() -> dict:
    """ElevenLabs settings: the key from the database (mks.cli set-elevenlabs-key, encrypted), the rest from the
    environment (MKS_ELEVENLABS_*)."""
    s = get_settings()
    db: dict = {}
    key = ""
    try:
        from mks import appsettings  # noqa: PLC0415

        key = appsettings.secret("elevenlabs", "api_key")
        db = appsettings.get("elevenlabs")
    except Exception:  # noqa: BLE001 - no database (tests, tools): environment only
        pass
    env_langs = [c.strip() for c in s.elevenlabs_languages.split(",") if c.strip()]
    return {"enabled": True if (key or s.elevenlabs_api_key) else None,
            "api_key": key or s.elevenlabs_api_key,
            "model": db.get("model") or s.elevenlabs_model,
            "voice_id": db.get("voice_id") or s.elevenlabs_voice_id,
            "voices": {**{c: getattr(s, f"elevenlabs_voice_{c}", "") for c in LOCALES}, **(db.get("voices") or {})},
            "languages": db.get("languages") or env_langs,
            "voice_settings": db.get("voice_settings") or {},
            "models": db.get("models", {"am": "eleven_v4_turbo"}) or {}}


class ElevenLabsTTS(TTSProvider):
    """ElevenLabs text-to-speech (https://api.elevenlabs.io). The reply text is sent to ElevenLabs; the resident's
    voice and question are not. Raw 24 kHz PCM is requested and encoded as OGG/Opus like the local voices.
    Configured in the admin portal (Voice → ElevenLabs; key stored encrypted) or by MKS_ELEVENLABS_* variables.
    Any failure falls back to the local voice of the language."""
    name = "elevenlabs"
    cloud = True
    license = "ElevenLabs (paid service; commercial use per plan)"
    RATE = 24000

    @property
    def languages(self) -> frozenset[str]:  # type: ignore[override]
        return frozenset(set(eleven_config()["languages"]) & set(LOCALES))

    def available(self) -> tuple[bool, str]:
        if not eleven_config()["api_key"]:
            return False, "no ElevenLabs API key (admin portal or ELEVENLABS_API_KEY)"
        return True, ""

    def voice(self, language: str) -> str:
        c = eleven_config()
        return c["voices"].get(language) or c["voice_id"]

    def synthesize(self, text: str, language: str) -> bytes:
        return self.synthesize_with(text, language, self.voice(language))

    def synthesize_with(self, text: str, language: str, voice_id: str, voice_settings: dict | None = None) -> bytes:
        import httpx  # noqa: PLC0415
        import numpy as np  # noqa: PLC0415

        s = get_settings()
        c = eleven_config()
        body = {"text": text, "model_id": c["models"].get(language) or c["model"]}
        vs = voice_settings if voice_settings is not None else c.get("voice_settings")
        if vs:
            body["voice_settings"] = vs
        if s.elevenlabs_send_language:
            body["language_code"] = language
        try:
            r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                           params={"output_format": f"pcm_{self.RATE}"},
                           headers={"xi-api-key": c["api_key"], "Accept": "audio/pcm"},
                           json=body, timeout=s.elevenlabs_timeout_s)
        except httpx.HTTPError as e:
            raise SpeechError(f"ElevenLabs unreachable: {type(e).__name__}") from e
        if r.status_code != 200:
            raise SpeechError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
        pcm = np.frombuffer(r.content[: len(r.content) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
        if not len(pcm):
            raise SpeechError("ElevenLabs returned no audio")
        return ogg_opus(pcm, self.RATE)


# ------------------------------------------------------------------ Piper (local): English, French
# Checked on each voice's MODEL_CARD and by python -m muniflow.speech.bench (2026-11-02):
#   en_US-ljspeech-high  LJ Speech, public domain, trained from scratch; heard back exactly        -> permitted
#   fr_FR-siwis-medium   SIWIS CC-BY 4.0 but fine-tuned from "lessac" (Blizzard 2013 licence, not
#                        cleared for commercial use); CER 1.6%                                     -> non-commercial
#   fr_FR-mls-medium     CC-BY 4.0 from scratch, but garbled (CER 25-39%): not used
class PiperTTS(TTSProvider):
    def __init__(self, name: str, voices: dict[str, str], license: str, noncommercial: bool = False):
        self.name, self._paths, self.license, self.noncommercial = name, voices, license, noncommercial
        self.languages = frozenset(voices)
        self._voices: dict[str, object] = {}
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        try:
            import piper  # noqa: F401,PLC0415
        except ImportError:
            return False, "piper-tts is not installed"
        return True, ""

    def voice(self, language: str) -> str:
        return self._paths[language].rsplit("/", 1)[1]

    def synthesize(self, text: str, language: str) -> bytes:
        import numpy as np  # noqa: PLC0415
        from huggingface_hub import hf_hub_download  # noqa: PLC0415
        from piper import PiperVoice  # noqa: PLC0415

        with self._lock:
            if language not in self._voices:
                path = self._paths[language]
                self._voices[language] = PiperVoice.load(
                    hf_hub_download("rhasspy/piper-voices", path + ".onnx"),
                    config_path=hf_hub_download("rhasspy/piper-voices", path + ".onnx.json"))
            chunks = list(self._voices[language].synthesize(text))
        if not chunks:
            raise SpeechError("nothing to say")
        return ogg_opus(np.concatenate([c.audio_float_array for c in chunks]), chunks[0].sample_rate)


# ------------------------------------------------------------------ Hebrew: Phonikud + "shaul" (local; non-commercial)
class HebrewTTS(TTSProvider):
    name = "phonikud"
    noncommercial = True
    license = "Phonikud MIT; voice \"shaul\" non-commercial (thewh1teagle/phonikud-tts-checkpoints)"
    languages = frozenset({"he"})

    def __init__(self):
        self._engine = None
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        try:
            import phonikud  # noqa: F401,PLC0415
            import phonikud_onnx  # noqa: F401,PLC0415
            import piper_onnx  # noqa: F401,PLC0415
        except ImportError:
            return False, "phonikud, phonikud-onnx and piper-onnx are not installed"
        return True, ""

    def voice(self, language: str) -> str:
        return "shaul"

    def synthesize(self, text: str, language: str) -> bytes:
        import numpy as np  # noqa: PLC0415

        with self._lock:
            if self._engine is None:
                from huggingface_hub import hf_hub_download  # noqa: PLC0415
                from phonikud import phonemize  # noqa: PLC0415
                from phonikud_onnx import Phonikud  # noqa: PLC0415
                from piper_onnx import Piper  # noqa: PLC0415

                self._engine = (Phonikud(hf_hub_download("thewh1teagle/phonikud-onnx", "phonikud-1.0.int8.onnx")),
                                phonemize,
                                Piper(hf_hub_download("thewh1teagle/phonikud-tts-checkpoints", "shaul.onnx"),
                                      hf_hub_download("thewh1teagle/phonikud-tts-checkpoints", "model.config.json")))
            nikud, phonemize, piper = self._engine
            samples, rate = piper.create(phonemize(nikud.add_diacritics(text)), is_phonemes=True)
        return ogg_opus(np.asarray(samples, dtype=np.float32), rate)


# ------------------------------------------------------------------ Meta MMS-TTS (local; non-commercial)
_MMS = {"he": "facebook/mms-tts-heb", "en": "facebook/mms-tts-eng", "fr": "facebook/mms-tts-fra",
        "am": "facebook/mms-tts-amh"}


class MMSTTS(TTSProvider):
    name = "mms"
    noncommercial = True
    license = "CC-BY-NC 4.0 (facebook/mms-tts-*)"
    languages = frozenset(_MMS)

    def __init__(self):
        self._models: dict[str, tuple] = {}
        self._uroman = None
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        try:
            import torch  # noqa: F401,PLC0415
            import transformers  # noqa: F401,PLC0415
        except ImportError:
            return False, "torch + transformers are not installed"
        return True, ""

    def voice(self, language: str) -> str:
        return _MMS[language].rsplit("/", 1)[1]

    def synthesize(self, text: str, language: str) -> bytes:
        import numpy as np  # noqa: PLC0415
        import torch  # noqa: PLC0415
        from transformers import AutoTokenizer, VitsModel  # noqa: PLC0415

        with self._lock:
            if language not in self._models:
                self._models[language] = (AutoTokenizer.from_pretrained(_MMS[language]),
                                          VitsModel.from_pretrained(_MMS[language]).eval())
            tok, model = self._models[language]
            rate = model.config.sampling_rate
            pause = np.zeros(int(rate * 0.25), dtype=np.float32)
            pieces = []
            for sentence in sentences(text):
                if getattr(tok, "is_uroman", False):  # Amharic: trained on romanized text
                    if self._uroman is None:
                        import uroman  # noqa: PLC0415

                        self._uroman = uroman.Uroman()
                    sentence = self._uroman.romanize_string(sentence)
                inputs = tok(sentence, return_tensors="pt")
                if inputs["input_ids"].shape[-1] < 2:
                    continue  # nothing the voice can say (punctuation only)
                with torch.no_grad():
                    pieces += [model(**inputs).waveform[0].numpy(), pause]
        if not pieces:
            raise SpeechError("nothing to say")
        return ogg_opus(np.concatenate(pieces), rate)


def prepare(text: str, language: str) -> str:
    said = speakable(text, language)
    if not said:
        raise SpeechError("nothing to say")
    return said
