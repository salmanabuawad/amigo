"""Voice settings (environment variables with the MKS_ prefix). Local engines only by default."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class SpeechSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MKS_", env_file=".env", extra="ignore")

    speech_base_url: str = ""            # remote speech node (not used: the AI PC runs the engines itself)
    speech_timeout_s: float = 90.0
    stt_provider: str = "faster_whisper"
    tts_provider: str = "local"          # local voices only (Piper, phonikud, MMS)
    whisper_model: str = "large-v3-turbo"
    # language detection only: the small multilingual model is ~5x faster on the CPU and, on the six Amigo languages,
    # as accurate (it also recognises Amharic, which large-v3-turbo mistook for Albanian)
    whisper_detect_model: str = "small"
    # Hebrew: the general Whisper wrote Hebrew speech as Latin-script gibberish even when told the language
    whisper_model_he: str = "ivrit-ai/whisper-large-v3-turbo-ct2"
    whisper_device: str = "auto"         # GPU only when it has room (the language model fills it), else CPU
    whisper_compute_type: str = "auto"
    # which Whisper models may use the GPU ("" = all; "he" = only the Hebrew model). On a 6 GB card next to the
    # language model only one fits; the others run on the CPU.
    whisper_gpu_models: str = ""
    stt_threads: int = 8
    voice_local_only: bool = True        # never a cloud engine (spec: no external AI processing)
    # Hebrew (phonikud "shaul"), Amharic (Meta MMS) and French (SIWIS) voices are licensed for non-commercial use only
    voice_allow_noncommercial: bool = False
    voice_max_seconds: int = 60
    voice_max_mb: float = 3.0
    # ElevenLabs (cloud voice; used only with TTS_PROVIDER=elevenlabs and VOICE_LOCAL_ONLY=false)
    elevenlabs_api_key: str = ""
    elevenlabs_model: str = "eleven_v3"
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_voice_he: str = ""
    elevenlabs_voice_en: str = ""
    elevenlabs_voice_fr: str = ""
    elevenlabs_voice_es: str = ""
    elevenlabs_voice_ru: str = ""
    elevenlabs_voice_am: str = ""
    elevenlabs_languages: str = "he,en,fr,es,ru,am"
    elevenlabs_send_language: bool = True
    elevenlabs_timeout_s: float = 20.0
    azure_speech_key: str = ""
    azure_speech_region: str = ""
    azure_voice_he: str = ""
    azure_voice_en: str = ""
    azure_voice_fr: str = ""
    azure_voice_am: str = ""


@lru_cache
def get_settings() -> SpeechSettings:
    return SpeechSettings()
