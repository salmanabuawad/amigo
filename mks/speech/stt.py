"""Speech-to-text providers. Each says which languages it hears, whether it sends audio to a cloud service and
whether its model is licensed for non-commercial use only; mks.speech picks one per voice note (from MuniFlow)."""
from __future__ import annotations

import logging
import shutil
import subprocess
import threading

from mks.speech.settings import get_settings
from mks.speech.audio import RATE, wav_bytes
from mks.speech.errors import SpeechError

log = logging.getLogger("mks.speech")

LOCALES = {"he": "he-IL", "am": "am-ET", "en": "en-US", "fr": "fr-FR", "es": "es-ES", "ru": "ru-RU"}
# when the configured Whisper cannot run here (memory, GPU), a smaller one is loaded instead
_SMALLER = ("large-v3-turbo", "medium", "small")


class STTProvider:
    name = ""
    cloud = False
    noncommercial = False
    license = ""
    languages: frozenset[str] = frozenset()

    def available(self) -> tuple[bool, str]:
        return True, ""

    def transcribe(self, audio, language: str) -> str:
        raise NotImplementedError

    def info(self) -> dict:
        ok, why = self.available()
        return {"name": self.name, "cloud": self.cloud, "noncommercial": self.noncommercial, "license": self.license,
                "languages": sorted(self.languages), "available": ok, "detail": why}


# ------------------------------------------------------------------ faster-whisper (local)
def _gpu_free_mb() -> int | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout
        return max(int(x) for x in out.split())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def whisper_device() -> tuple[str, str]:
    """(device, compute type) for WHISPER_DEVICE / WHISPER_COMPUTE_TYPE; "auto" takes the GPU only when it has room
    (on the lab PC the language model fills it), else the CPU."""
    s = get_settings()
    device = s.whisper_device
    if device == "auto":
        device = "cpu"
        try:
            import ctranslate2  # noqa: PLC0415

            if ctranslate2.get_cuda_device_count() > 0 and (_gpu_free_mb() or 0) >= 3000:
                device = "cuda"
        except Exception:  # noqa: BLE001  (no CUDA build or driver)
            pass
    compute = s.whisper_compute_type
    if compute == "auto":
        compute = "int8_float16" if device == "cuda" else "int8"
    return device, compute


class FasterWhisperSTT(STTProvider):
    name = "faster_whisper"
    license = "MIT (Whisper); Hebrew: ivrit-ai Apache-2.0"
    languages = frozenset({"he", "en", "fr", "es", "ru"})  # Whisper has no usable Amharic

    def __init__(self):
        self._models: dict[str, object] = {}
        self._loaded: dict[str, str] = {}  # requested name -> the model actually running
        self._lock = threading.RLock()

    def available(self) -> tuple[bool, str]:
        try:
            import faster_whisper  # noqa: F401,PLC0415
        except ImportError:
            return False, "faster-whisper is not installed"
        return True, ""

    def model_name(self, language: str | None) -> str:
        s = get_settings()
        return s.whisper_model_he if language == "he" and s.whisper_model_he else s.whisper_model

    def _model(self, name: str):
        with self._lock:
            if name in self._models:
                return self._models[name]
            from faster_whisper import WhisperModel  # noqa: PLC0415

            s = get_settings()
            device, compute = whisper_device()
            gpu_only = [m.strip() for m in s.whisper_gpu_models.split(",") if m.strip()]
            if device != "cpu" and gpu_only:
                allowed = {s.whisper_model_he if m == "he" else m for m in gpu_only}
                if name not in allowed:
                    device, compute = "cpu", "int8"
            tries = [(name, device, compute)] + ([(name, "cpu", "int8")] if device != "cpu" else [])
            tries += [(n, "cpu", "int8") for n in _SMALLER if n != name and not name.startswith("ivrit")]
            for n, d, c in tries:
                try:
                    model = WhisperModel(n, device=d, compute_type=c, cpu_threads=s.stt_threads)
                except Exception as e:  # noqa: BLE001  (out of memory, no CUDA libraries, ...)
                    log.warning("Whisper %s on %s/%s cannot run here: %s", n, d, c, e)
                    continue
                if n != name:
                    log.warning("Whisper %s could not be loaded; running %s instead", name, n)
                self._models[name], self._loaded[name] = model, f"{n} ({d}/{c})"
                return model
            raise SpeechError(f"no Whisper model can run here (tried {name} and smaller)")

    def detect(self, audio) -> tuple[str, float]:
        lang, prob, _ = self.detect_all(audio)
        return lang, prob

    def detect_all(self, audio) -> tuple[str, float, dict[str, float]]:
        s = get_settings()
        model = self._model(s.whisper_detect_model or s.whisper_model)
        with self._lock:
            lang, prob, probs = model.detect_language(audio)
        return lang, prob, dict(probs or [])

    def _run(self, model, audio, language: str) -> str:
        with self._lock:
            # greedy decoding without timestamps: short spoken questions, about twice as fast as the default beam of 5
            segments, _ = model.transcribe(audio, language=language, vad_filter=True, beam_size=1, best_of=1,
                                           without_timestamps=True, condition_on_previous_text=False)
            return " ".join(seg.text.strip() for seg in segments).strip()

    def _to_cpu(self, name: str):
        """Replace a GPU model that ran out of memory with the same model on the CPU (slower, but it answers)."""
        from faster_whisper import WhisperModel  # noqa: PLC0415
        with self._lock:
            model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=get_settings().stt_threads)
            self._models[name], self._loaded[name] = model, f"{name} (cpu/int8, after GPU out of memory)"
            return model

    def transcribe(self, audio, language: str) -> str:
        name = self.model_name(language)
        model = self._model(name)
        try:
            return self._run(model, audio, language)
        except RuntimeError as e:
            # the GPU filled up after the model loaded (another model, another process): fall back to the CPU rather
            # than failing every question
            if "CUDA" not in str(e) and "out of memory" not in str(e).lower():
                raise
            log.warning("Whisper %s ran out of GPU memory while transcribing; moving it to the CPU: %s", name, e)
            return self._run(self._to_cpu(name), audio, language)

    def info(self) -> dict:
        d, c = whisper_device()
        return {**super().info(), "device": d, "compute_type": c,
                "models": {"default": get_settings().whisper_model, "he": get_settings().whisper_model_he},
                "running": dict(self._loaded)}


# ------------------------------------------------------------------ Meta MMS (local, Amharic; non-commercial)
class MMSAmharicSTT(STTProvider):
    name = "mms"
    noncommercial = True
    license = "CC-BY-NC 4.0 (facebook/mms-1b-all)"
    languages = frozenset({"am"})

    def __init__(self):
        self._model = None
        self._lock = threading.Lock()

    def available(self) -> tuple[bool, str]:
        try:
            import torch  # noqa: F401,PLC0415
            import transformers  # noqa: F401,PLC0415
        except ImportError:
            return False, "torch + transformers are not installed"
        return True, ""

    def transcribe(self, audio, language: str) -> str:
        import torch  # noqa: PLC0415
        from transformers import AutoProcessor, Wav2Vec2ForCTC  # noqa: PLC0415

        with self._lock:
            if self._model is None:
                proc = AutoProcessor.from_pretrained("facebook/mms-1b-all", target_lang="amh")
                model = Wav2Vec2ForCTC.from_pretrained("facebook/mms-1b-all", target_lang="amh",
                                                       ignore_mismatched_sizes=True).eval()
                self._model = (proc, model)
            proc, model = self._model
            inputs = proc(audio, sampling_rate=RATE, return_tensors="pt")
            with torch.no_grad():
                ids = torch.argmax(model(**inputs).logits, dim=-1)[0]
            return proc.decode(ids).strip()


# ------------------------------------------------------------------ Azure Speech (cloud)
def azure_config():
    """An Azure SpeechConfig, or SpeechError when the key / region / SDK are missing."""
    s = get_settings()
    if not (s.azure_speech_key and s.azure_speech_region):
        raise SpeechError("Azure Speech is not configured (AZURE_SPEECH_KEY, AZURE_SPEECH_REGION)")
    try:
        import azure.cognitiveservices.speech as sdk  # noqa: PLC0415
    except ImportError as e:
        raise SpeechError("azure-cognitiveservices-speech is not installed") from e
    return sdk, sdk.SpeechConfig(subscription=s.azure_speech_key, region=s.azure_speech_region)


def azure_available() -> tuple[bool, str]:
    try:
        azure_config()
    except SpeechError as e:
        return False, str(e)
    return True, ""


class AzureSTT(STTProvider):
    name = "azure"
    cloud = True
    license = "Microsoft Azure Speech (paid service)"
    languages = frozenset(LOCALES)

    def available(self) -> tuple[bool, str]:
        return azure_available()

    def transcribe(self, audio, language: str) -> str:
        sdk, config = azure_config()
        config.speech_recognition_language = LOCALES[language]
        fmt = sdk.audio.AudioStreamFormat(samples_per_second=RATE, bits_per_sample=16, channels=1)
        stream = sdk.audio.PushAudioInputStream(stream_format=fmt)
        stream.write(wav_bytes(audio)[44:])  # PCM after the WAV header
        stream.close()
        recognizer = sdk.SpeechRecognizer(speech_config=config, audio_config=sdk.audio.AudioConfig(stream=stream))
        parts: list[str] = []
        failed: list[str] = []
        done = threading.Event()

        def recognized(e):
            if e.result.reason == sdk.ResultReason.RecognizedSpeech and e.result.text:
                parts.append(e.result.text)

        def canceled(e):
            if e.cancellation_details.reason == sdk.CancellationReason.Error:
                failed.append(str(e.cancellation_details.error_details)[:200])
            done.set()

        recognizer.recognized.connect(recognized)
        recognizer.canceled.connect(canceled)
        recognizer.session_stopped.connect(lambda _e: done.set())
        recognizer.start_continuous_recognition()
        done.wait(timeout=max(30.0, len(audio) / RATE * 2 + 15))
        recognizer.stop_continuous_recognition()
        if failed and not parts:
            raise SpeechError(f"Azure Speech failed: {failed[0]}")
        return " ".join(parts).strip()


_AMHARIC_LIKE = ("am", "ar", "ti", "so", "om")  # Whisper has no usable Amharic: these guesses mean Amharic speech


def detect_language(whisper: FasterWhisperSTT, audio, hint: str | None) -> str:
    """One of he / en / fr / es / ru / am, from the speech itself (Whisper's language probabilities).

    The conversation's current language (hint) is kept unless another language is clearly more likely: at least 75%
    and at least three times as likely as the hint, with 2 s of speech or more (short replies never switch it)."""
    top, top_p, probs = whisper.detect_all(audio)
    p = lambda code: probs.get(code, 0.0)  # noqa: E731
    am = sum(p(c) for c in _AMHARIC_LIKE)
    scores = {c: p(c) for c in ("he", "en", "fr", "es", "ru")}
    scores["am"] = am
    best = max(scores, key=scores.get)
    seconds = len(audio) / RATE
    log.info("speech language: top %s %.2f · best %s %.2f · hint %s %.2f · %.1fs", top, top_p, best, scores[best],
             hint, scores.get(hint or "", 0.0), seconds)
    if hint in scores and best != hint:
        # switching away from the conversation's language needs strong evidence: phone audio, accents and short
        # phrases make the language guess unreliable, and a wrong switch also means a wrong transcription
        if seconds < 2.0:          # short replies ("ok", "כן", a name) are too short to judge: keep the language
            return hint
        if scores[best] < 0.75 or scores[best] < 3.0 * scores[hint]:
            return hint
    return best


# ------------------------------------------------------------------ ElevenLabs Scribe (cloud)
_EL_LANG = {"heb": "he", "eng": "en", "fra": "fr", "spa": "es", "rus": "ru", "amh": "am"}


class ElevenLabsSTT(STTProvider):
    """ElevenLabs speech-to-text (Scribe). The resident's voice note is sent to ElevenLabs; it returns the text and the
    spoken language. Uses the ElevenLabs key stored in the database."""
    name = "elevenlabs"
    cloud = True
    license = "ElevenLabs (paid service; commercial use per plan)"
    languages = frozenset({"he", "en", "fr", "es", "ru", "am"})

    def available(self) -> tuple[bool, str]:
        from .tts import eleven_config  # noqa: PLC0415
        return (True, "") if eleven_config()["api_key"] else (False, "no ElevenLabs API key (mks.cli set-elevenlabs-key)")

    def transcribe_detect(self, audio, language: str | None = None) -> tuple[str, str | None]:
        import httpx  # noqa: PLC0415

        from .audio import wav_bytes  # noqa: PLC0415
        from .tts import eleven_config  # noqa: PLC0415
        data = {"model_id": "scribe_v1"}
        if language:
            data["language_code"] = language
        try:
            r = httpx.post("https://api.elevenlabs.io/v1/speech-to-text", headers={"xi-api-key": eleven_config()["api_key"]},
                           data=data, files={"file": ("voice.wav", wav_bytes(audio), "audio/wav")},
                           timeout=get_settings().elevenlabs_timeout_s * 2)
        except httpx.HTTPError as e:
            raise SpeechError(f"ElevenLabs unreachable: {type(e).__name__}") from e
        if r.status_code != 200:
            raise SpeechError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
        j = r.json()
        code = str(j.get("language_code") or "").lower()
        # how sure ElevenLabs is of what it heard: per word (log-probabilities) and of the language; noise comes back as
        # an audio event ("[static noise]") with no words
        words = [w for w in j.get("words") or [] if w.get("type") == "word"]
        lps = [float(w.get("logprob") or 0) for w in words]
        self.last_quality = {"words": len(words), "events": sum(1 for w in j.get("words") or [] if w.get("type") == "audio_event"),
                             "mean_logprob": round(sum(lps) / len(lps), 3) if lps else None,
                             "low_share": round(sum(1 for v in lps if v < -0.3) / len(lps), 2) if lps else None,
                             "language_probability": j.get("language_probability")}
        return str(j.get("text") or "").strip(), _EL_LANG.get(code, code if code in self.languages else None)

    def transcribe(self, audio, language: str) -> str:
        return self.transcribe_detect(audio, language)[0]
