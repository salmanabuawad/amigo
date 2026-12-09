"""Voice: speech-to-text and text-to-speech for Hebrew, Amharic, English, French (and Spanish speech-to-text).

Vendored from MuniFlow (muniflow/speech); settings in mks/speech/settings.py (MKS_ prefix).

Resident audio -> STT -> the MuniFlow assistant (unchanged) -> TTS -> audio. Two independent provider interfaces
(stt.STTProvider, tts.TTSProvider):

  STT_PROVIDER    faster_whisper (default: local; Hebrew by ivrit.ai's Hebrew Whisper) | azure
  TTS_PROVIDER    azure (default) | local (Piper for English; French, Hebrew and Amharic only with the switch below)
  WHISPER_MODEL / WHISPER_DEVICE / WHISPER_COMPUTE_TYPE, AZURE_SPEECH_KEY / AZURE_SPEECH_REGION (config.py)

Policy: VOICE_LOCAL_ONLY=true refuses every cloud provider (never a fallback to the cloud);
VOICE_ALLOW_NONCOMMERCIAL=true is needed for models licensed for non-commercial use only (Meta MMS: Amharic speech
and voice; the Hebrew voice "shaul"; the French Piper voice "siwis"). The configured provider is tried first, then the other permitted ones; a
fallback is logged and shown at GET /api/voice/providers. No audio or transcript is logged.

The pilot runs no model: with MUNIFLOW_SPEECH_BASE_URL set (the LLM relay) every call runs on the GPU host
(relay_agent answers /speech/transcribe, /speech/synthesize and /speech/info itself).
"""
from __future__ import annotations

import base64
import logging
import re

from mks.speech.settings import get_settings
from mks.speech.audio import RATE, decode
from mks.speech.errors import SpeechError
from mks.speech.stt import LOCALES, AzureSTT, ElevenLabsSTT, FasterWhisperSTT, MMSAmharicSTT, detect_language
from mks.speech.text import speakable, voice_language
from mks.speech.tts import MMSTTS, AzureTTS, ElevenLabsTTS, HebrewTTS, PiperTTS, eleven_config, prepare

__all__ = ["LANGUAGES", "SUPPORTED_LANGUAGES", "SpeechError", "languages_info", "normalize_language",
           "providers_info", "speakable", "synthesize", "transcribe", "voice_language", "voices_info"]

log = logging.getLogger("mks.speech")

LANGUAGES = ("he", "en", "fr", "am", "es", "ru")
SUPPORTED_LANGUAGES = {"he-IL": "Hebrew", "am-ET": "Amharic", "en-US": "English", "fr-FR": "French", "es-ES": "Spanish",
                       "ru-RU": "Russian"}
_WHISPER = FasterWhisperSTT()
_ELEVEN_STT = ElevenLabsSTT()
STT = {"elevenlabs": _ELEVEN_STT, "faster_whisper": _WHISPER, "azure": AzureSTT(), "mms": MMSAmharicSTT()}
TTS = {"azure": AzureTTS(), "elevenlabs": ElevenLabsTTS(),
       "piper": PiperTTS("piper", {"en": "en/en_US/ljspeech/high/en_US-ljspeech-high"},
                         "piper-tts GPL-3.0; voice LJ Speech (public domain)"),
       "piper_fr": PiperTTS("piper_fr", {"fr": "fr/fr_FR/siwis/medium/fr_FR-siwis-medium"},
                            "piper-tts GPL-3.0; voice SIWIS CC-BY 4.0 fine-tuned from lessac (Blizzard licence)",
                            noncommercial=True),
       "piper_es": PiperTTS("piper_es", {"es": "es/es_ES/davefx/medium/es_ES-davefx-medium"},
                            "piper-tts GPL-3.0; voice davefx CC0 (dataset CC0, fine-tuned from rdh CC0)"),
       "piper_ru": PiperTTS("piper_ru", {"ru": "ru/ru_RU/irina/medium/ru_RU-irina-medium"},
                            "piper-tts GPL-3.0; voice irina: dataset RHVoice, licence unknown, fine-tuned from lessac "
                            "(Blizzard licence) - treated as non-commercial", noncommercial=True),
       "phonikud": HebrewTTS(), "mms": MMSTTS()}
_LOCAL_TTS = {"he": ("phonikud", "mms"), "en": ("piper", "mms"), "fr": ("piper_fr", "mms"), "am": ("mms",),
              "es": ("piper_es",), "ru": ("piper_ru",)}


def normalize_language(code: str | None) -> str | None:
    """"he-IL" / "he" -> "he"; None for anything else."""
    short = (code or "").split("-")[0].lower()
    return short if short in LANGUAGES else None


def _eleven_switch() -> bool | None:
    """The admin portal's ElevenLabs switch (None = follow the environment)."""
    return eleven_config()["enabled"] if "elevenlabs" in TTS else None


def _permitted(p) -> tuple[bool, str]:
    s = get_settings()
    if p.name == "elevenlabs" and _eleven_switch() is not None:   # TTS and STT: the key decides
        return (p.available() if _eleven_switch() else (False, "switched off in the admin portal"))
    if p.cloud and s.voice_local_only:
        return False, "local-only mode (VOICE_LOCAL_ONLY)"
    if p.noncommercial and not s.voice_allow_noncommercial:
        return False, f"non-commercial license: {p.license} (VOICE_ALLOW_NONCOMMERCIAL)"
    return p.available()


def stt_chain(language: str) -> list:
    names = (["elevenlabs"] if _eleven_switch() else []) + [get_settings().stt_provider, "faster_whisper", "mms", "azure"]
    chain = [STT[n] for n in dict.fromkeys(names) if n in STT]
    return [p for p in chain if language in p.languages and _permitted(p)[0]]


def tts_chain(language: str) -> list:
    configured = get_settings().tts_provider  # "local" = the local voices only
    if _eleven_switch():
        configured = "elevenlabs"
    names = ((configured,) if configured in TTS else ()) + _LOCAL_TTS.get(language, ())
    return [TTS[n] for n in dict.fromkeys(names) if language in TTS[n].languages and _permitted(TTS[n])[0]]


def _why_none(providers: dict, language: str) -> str:
    reasons = [f"{n}: {_permitted(p)[1] or 'unavailable'}" for n, p in providers.items() if language in p.languages]
    return "; ".join(reasons) or "no provider supports it"


# ------------------------------------------------------------------ public API (local or through the relay)
def transcribe(data: bytes, *, hint: str | None = None, language: str | None = None) -> dict:
    """{"text", "language", "engine", "seconds"} of a voice note. `language` (one the resident chose) is used as
    given; without it the language is detected. `hint` is the conversation's language so far."""
    if get_settings().speech_base_url:
        return _remote("speech/transcribe", {"audio_base64": base64.b64encode(data).decode(), "hint": hint,
                                             "language": language})
    return _transcribe_local(data, hint, normalize_language(language))


def synthesize(text: str, language: str) -> tuple[bytes, str]:
    """The reply as a voice note (OGG/Opus bytes, content type)."""
    _last_engine.name = None
    lang = normalize_language(language)
    if lang is None:
        raise SpeechError(f"no voice for language {language!r}")
    if get_settings().speech_base_url:
        out = _remote("speech/synthesize", {"text": text, "language": lang})
        return base64.b64decode(out["audio_base64"]), out.get("mime", "audio/ogg")
    return _synthesize_local(text, lang), "audio/ogg"


def _transcribe_local(data: bytes, hint: str | None, language: str | None) -> dict:
    audio = decode(data)
    seconds = round(len(audio) / RATE, 1)
    if seconds < 0.3:
        return {"text": "", "language": language or hint, "engine": "none", "seconds": seconds}
    if language is None and _permitted(_ELEVEN_STT)[0]:
        text, detected = _ELEVEN_STT.transcribe_detect(audio)
        return {"text": text, "language": detected or hint or "he", "engine": "elevenlabs", "seconds": seconds,
                "quality": getattr(_ELEVEN_STT, "last_quality", None)}
    if language is None:
        language = detect_language(_WHISPER, audio, hint) if _permitted(_WHISPER)[0] else (hint or "he")
    chain = stt_chain(language)
    if not chain:
        raise SpeechError(f"no permitted speech-to-text for {LOCALES[language]}: {_why_none(STT, language)}")
    error: Exception | None = None
    for p in chain:
        try:
            text = p.transcribe(audio, language)
        except Exception as e:  # noqa: BLE001  (the next provider is tried)
            log.warning("speech-to-text %s failed for %s: %s", p.name, language, type(e).__name__)
            error = e
            continue
        if p.name != get_settings().stt_provider:
            log.info("speech-to-text for %s ran on %s (configured: %s)", language, p.name, get_settings().stt_provider)
        engine = f"{p.name}:{p.model_name(language)}" if p is _WHISPER else p.name
        return {"text": text, "language": language, "engine": engine, "seconds": seconds,
                "quality": getattr(p, "last_quality", None) if p is _ELEVEN_STT else None}
    raise error if isinstance(error, SpeechError) else SpeechError(f"speech-to-text failed: {type(error).__name__}")


# how readily a transcription counts as unclear: (language probability below, mean word log-probability below, share of
# uncertain words at least — only for 4+ words). Recalibrated 2026-12-06 on real speech (an iPhone, 2-word questions:
# mean -0.41..-0.44 with high language certainty were rejected): real voices are far less "certain" than the synthetic
# voices of the first calibration (-0.1). "low" (default) asks to repeat only for clearly garbled speech — the noisy
# test recordings were -1.1 and below; a short question's one uncertain word no longer counts.
NOISE_SENSITIVITY = {"low": (0.3, -0.8, 0.6), "medium": (0.4, -0.6, 0.5), "high": (0.5, -0.4, 0.4)}
MIN_WORDS_FOR_SHARE = 4


def unclear(quality: dict | None, sensitivity: str = "low") -> str | None:
    """Why a transcription is too uncertain to answer (noise, mumbling), or None."""
    if not quality:
        return None
    if not quality.get("words"):
        return "no words (noise only)"
    lp_min, mean_min, share_max = NOISE_SENSITIVITY.get(sensitivity, NOISE_SENSITIVITY["low"])
    lp = quality.get("language_probability")
    if lp is not None and lp < lp_min:
        return f"language uncertain ({lp:.2f})"
    if quality.get("mean_logprob") is not None and quality["mean_logprob"] < mean_min:
        return f"words uncertain (mean {quality['mean_logprob']})"
    if (quality.get("low_share") is not None and quality["words"] >= MIN_WORDS_FOR_SHARE
            and quality["low_share"] >= share_max):
        return f"words uncertain ({int(quality['low_share'] * 100)} % of them)"
    return None


# ------------------------------------------------------------------ not a question to AMIGO (owner 2026-12-09)
# Clear words can still be no question: people talking near a hands-free kiosk, or a sentence cut off mid-way. Those
# were answered ("final", 2026-12-09: a conversation answered in French, "discount for my payment for the"); now the
# resident is asked to repeat, like for noise. Text-only, no model call, no delay.
_BG_TAG = re.compile(r"\[[^\]]{0,40}(רקע|רעש|מוזיק|צחוק|דיבור|background|noise|music|laugh|voices|bruit|musique|voix|ruido|m[úu]sica|voces|"
                     r"шум|музык|смех|голос|фонов|ድምፅ|ሙዚቃ)[^\]]{0,40}\]", re.I)
_ANY_TAG = re.compile(r"\[[^\]]{1,60}\]|\([^)]{0,40}(רקע|background|noise|bruit|ruido|шум)[^)]{0,40}\)", re.I)
_DANGLING = re.compile(r"(?:^|\s)(the|a|an|for|of|to|my|your|and|or|with|in|on|at|about|"
                       r"של|את|עם|על|אל|או|אה|אמ|אממ|ש|ל|ב|מ|ו|"
                       r"le|la|les|de|du|des|pour|mon|ma|mes|et|un|une|"
                       r"el|los|las|para|mi|mis|y|en|con|"
                       r"на|в|во|для|и|мой|моя|с|о|об|по|к|это)\s*$", re.I)
_TALK = re.compile(r"הבנת|בוא\b|בואי|כנס|תכנס|מה קורה|מה אתה|מה את\b|מה זה|תגיד|תגידי|שמע\b|שמעי|יאללה|רגע\b|"
                   r"you know|come on|what are you doing|listen\b|hold on|wait\b|"
                   r"tu sais|viens|attends|[ée]coute|sabes|ven\b|espera|oye|"
                   r"слушай|подожди|иди сюда|понимаешь|знаешь", re.I)
_QWORD = re.compile(r"\?|^(how|what|when|where|who|which|can|do|does|is|am|are|i want|i need|איך|מה|מתי|איפה|למי|האם|"
                    r"כמה|אפשר|אני רוצה|אני צריך|מבקש|comment|quand|o[uù]|combien|est-ce|c[óo]mo|cu[áa]ndo|d[óo]nde|"
                    r"cu[áa]nto|как|когда|где|сколько|можно)", re.I)


# a loudspeaker announcement in the building, heard by the kiosk ("Все заинтересованные, пройдите в кабинет номер девять")
_ANNOUNCE = re.compile(r"כל המעוניינים|מתבקשים לגשת|מתבקש(ת)? לגשת|תשומת לבכם|בחדר מספר|לחדר מספר|הרצאה בנושא|"
                       r"all (those )?interested|please proceed to|attention,? please|ladies and gentlemen|in room (number )?\w+|"
                       r"toutes les personnes int[ée]ress[ée]es|veuillez vous rendre|salle num[ée]ro|"
                       r"todos los interesados|por favor,? pasen|sala n[úu]mero|"
                       r"все желающие|все заинтересованные|пройдите в|кабинет(е)? номер|состоится лекция|уважаемые посетители", re.I)


def not_a_question(text: str) -> str | None:
    """Why clearly heard words are not a question to AMIGO (background conversation, cut off), or None."""
    t = (text or "").strip()
    if not t:
        return None
    tagged = bool(_BG_TAG.search(t))
    rest = " ".join(_ANY_TAG.sub(" ", t).split())
    words = len(rest.split())
    if tagged and not (rest.count("?") and words >= 3):
        return "background speech"
    # cut off at the end, unless a whole question was already said before it ("…скидку на арнону? Как я могу полу-")
    if (re.search(r"(\.\.\.|…|--|—|-)\s*$", rest) or _DANGLING.search(rest)) and "?" not in rest:
        return "cut off"
    if len(_ANNOUNCE.findall(rest)) >= 1 and "?" not in rest and len(rest.split()) >= 8:
        return "announcement"
    segments = [x for x in re.split(r"[.?!…]+|\s--\s|--", rest) if x.strip()]
    talk = len(_TALK.findall(rest)) + rest.count("...") + rest.count("…")
    if len(segments) >= 3 and talk >= 2:
        return "conversation, not a question"
    if tagged and not _QWORD.search(rest):
        return "background speech"
    return None


import threading as _threading

_last_engine = _threading.local()   # the provider that produced this thread's last synthesis


# raised whenever what the voice is given changes (mks/speech/text.py): audio kept on disk for the old text is not reused
SPEECH_TEXT_VERSION = 2


def voice_signature(language: str) -> str:
    """What makes a sentence's audio: the first permitted voice for the language and, for ElevenLabs, its voice, model
    and settings. Cached audio is stored under it, so a change of voice never replays the old one."""
    import json as _json

    lang = normalize_language(language) or language
    chain = tts_chain(lang)
    if not chain:
        return "none"
    p = chain[0]
    if p.name == "elevenlabs":
        from .tts import eleven_config
        c = eleven_config()
        return "elevenlabs|" + _json.dumps({"voice": p.voice(lang), "model": c["models"].get(lang) or c["model"],
                                             "text_prep": SPEECH_TEXT_VERSION,
                                             "settings": c.get("voice_settings") or {},
                                             "language_code": get_settings().elevenlabs_send_language}, sort_keys=True)
    return p.name


def last_engine() -> str | None:
    return getattr(_last_engine, "name", None)


def _synthesize_local(text: str, language: str) -> bytes:
    said = prepare(text, language)
    chain = tts_chain(language)
    if not chain:
        raise SpeechError(f"no permitted voice for {LOCALES[language]}: {_why_none(TTS, language)}")
    error: Exception | None = None
    for p in chain:
        try:
            audio = p.synthesize(said, language)
        except Exception as e:  # noqa: BLE001
            log.warning("text-to-speech %s failed for %s: %s", p.name, language, str(e)[:160] if isinstance(e, SpeechError) else type(e).__name__)
            error = e
            continue
        if p.name != get_settings().tts_provider:
            log.info("voice for %s by %s (configured: %s)", language, p.name, get_settings().tts_provider)
        _last_engine.name = p.name
        return audio
    raise error if isinstance(error, SpeechError) else SpeechError(f"text-to-speech failed: {type(error).__name__}")


# ------------------------------------------------------------------ catalog (GET /api/voice/*)
def _active(chain: list) -> str | None:
    return chain[0].name if chain else None


def providers_info() -> dict:
    s = get_settings()
    if s.speech_base_url:
        return _remote("speech/info", {})["providers"]

    def listing(providers: dict) -> list[dict]:
        out = []
        for p in providers.values():
            ok, why = _permitted(p)
            out.append({**p.info(), "permitted": ok, "detail": why})
        return out

    return {"stt": {"configured": s.stt_provider, "providers": listing(STT),
                    "active": {lang: _active(stt_chain(lang)) for lang in LANGUAGES}},
            "tts": {"configured": s.tts_provider, "providers": listing(TTS),
                    "active": {lang: _active(tts_chain(lang)) for lang in LANGUAGES}},
            "local_only": s.voice_local_only, "allow_noncommercial": s.voice_allow_noncommercial,
            "limits": {"max_seconds": s.voice_max_seconds, "max_mb": s.voice_max_mb}}


def voices_info() -> dict:
    if get_settings().speech_base_url:
        return _remote("speech/info", {})["voices"]
    out = {}
    for lang in LANGUAGES:
        chain = tts_chain(lang)
        entry = {"locale": LOCALES[lang], "provider": _active(chain), "voice": None}
        if chain:
            try:
                entry["voice"] = chain[0].voice(lang)
            except SpeechError as e:
                entry["detail"] = str(e)
            entry["cloud"], entry["license"] = chain[0].cloud, chain[0].license
        else:
            entry["detail"] = _why_none(TTS, lang)
        out[LOCALES[lang]] = entry
    return out


def languages_info() -> list[dict]:
    p = providers_info()
    return [{"code": locale, "language": short, "name": SUPPORTED_LANGUAGES[locale], "whisper": short,
             "dir": "rtl" if short == "he" else "ltr", "stt": p["stt"]["active"].get(short),
             "tts": p["tts"]["active"].get(short)} for short, locale in LOCALES.items()]


# ------------------------------------------------------------------ relay (this host answers the pilot)
def transcribe_for_relay(body: dict) -> dict:
    return _transcribe_local(base64.b64decode(body["audio_base64"]), body.get("hint"),
                             normalize_language(body.get("language")))


def synthesize_for_relay(body: dict) -> dict:
    data = _synthesize_local(str(body["text"]), str(body["language"]))
    return {"audio_base64": base64.b64encode(data).decode(), "mime": "audio/ogg"}


def info_for_relay(body: dict) -> dict:
    return {"providers": providers_info(), "voices": voices_info()}


def _remote(path: str, body: dict) -> dict:
    import httpx  # noqa: PLC0415

    s = get_settings()
    try:
        r = httpx.post(f"{s.speech_base_url.rstrip('/')}/{path}", json=body, timeout=s.speech_timeout_s)
    except httpx.HTTPError as e:
        raise SpeechError(f"speech service unreachable: {e}") from e
    if r.status_code >= 400:
        raise SpeechError(f"speech service: HTTP {r.status_code} {r.text[:200]}")
    return r.json()
