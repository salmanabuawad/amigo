"""Audio in and out: decoding a voice note safely (size and duration limits) and encoding a voice as OGG/Opus."""
from __future__ import annotations

import io

from mks.speech.settings import get_settings
from mks.speech.errors import SpeechError

RATE = 16000  # what the recognizers take


def decode(data: bytes):
    """16 kHz mono float32 samples. PyAV (FFmpeg's libraries) decodes; anything it cannot read is refused."""
    s = get_settings()
    if len(data) > s.voice_max_mb * 1024 * 1024:
        raise SpeechError("voice note too large")
    try:
        from faster_whisper.audio import decode_audio  # noqa: PLC0415
    except ImportError as e:
        raise SpeechError("speech-to-text (faster-whisper) is not installed") from e
    try:
        audio = decode_audio(io.BytesIO(data), sampling_rate=RATE)
    except Exception as e:  # noqa: BLE001  (not audio, or a codec PyAV cannot read)
        raise SpeechError(f"unreadable audio: {type(e).__name__}") from e
    if len(audio) / RATE > s.voice_max_seconds:
        raise SpeechError(f"voice note too long ({len(audio) / RATE:.0f} s)")
    return audio


def wav_bytes(audio) -> bytes:
    """16 kHz 16-bit mono WAV (for providers that take a file, e.g. Azure)."""
    import numpy as np  # noqa: PLC0415
    import soundfile as sf  # noqa: PLC0415

    buf = io.BytesIO()
    sf.write(buf, np.asarray(audio, dtype=np.float32), RATE, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def ogg_opus(wave, rate: int) -> bytes:
    """OGG/Opus mono: the format of a WhatsApp voice note (WAV is not accepted by WhatsApp)."""
    import av  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    pcm = (np.clip(np.asarray(wave, dtype=np.float32), -1, 1) * 32767).astype(np.int16)[None, :]
    frame = av.AudioFrame.from_ndarray(pcm, format="s16", layout="mono")
    frame.sample_rate = rate
    buf = io.BytesIO()
    with av.open(buf, "w", format="ogg") as out:
        stream = out.add_stream("libopus", rate=48000)
        stream.layout = "mono"
        resampler = av.AudioResampler(format="s16", layout="mono", rate=48000)
        for f in resampler.resample(frame) + resampler.resample(None):
            for packet in stream.encode(f):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def ogg_from_wav(data: bytes) -> bytes:
    import soundfile as sf  # noqa: PLC0415

    wave, rate = sf.read(io.BytesIO(data), dtype="float32")
    if getattr(wave, "ndim", 1) > 1:
        wave = wave.mean(axis=1)
    return ogg_opus(wave, rate)


def m4a_from_ogg(data: bytes) -> bytes:
    """AAC in MP4 for Apple browsers (iPhone Safari / Chrome). The index (moov) is moved to the front ("faststart",
    which needs a real file for its second pass) so playback starts at once; 48 kbit/s mono is plenty for speech."""
    import os  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    import av  # noqa: PLC0415

    src = av.open(io.BytesIO(data))
    fd, path = tempfile.mkstemp(suffix=".m4a")
    os.close(fd)
    try:
        with av.open(path, "w", format="mp4", options={"movflags": "+faststart"}) as out:
            stream = out.add_stream("aac", rate=48000)
            stream.bit_rate = 48000
            stream.layout = "mono"
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=48000)
            for frame in src.decode(audio=0):
                for f in resampler.resample(frame):
                    for packet in stream.encode(f):
                        out.mux(packet)
            for f in resampler.resample(None):
                for packet in stream.encode(f):
                    out.mux(packet)
            for packet in stream.encode(None):
                out.mux(packet)
        with open(path, "rb") as f:
            return f.read()
    finally:
        src.close()
        os.unlink(path)


def mp3_from_ogg(data: bytes) -> bytes:
    """MP3 (LAME, 24 kHz mono, 48 kbit/s): the format every iPhone browser plays."""
    import av  # noqa: PLC0415

    src = av.open(io.BytesIO(data))
    out_buf = io.BytesIO()
    try:
        with av.open(out_buf, "w", format="mp3") as out:
            stream = out.add_stream("libmp3lame", rate=24000)
            stream.bit_rate = 48000
            stream.layout = "mono"
            resampler = av.AudioResampler(format="s16p", layout="mono", rate=24000)
            for frame in src.decode(audio=0):
                for f in resampler.resample(frame):
                    for packet in stream.encode(f):
                        out.mux(packet)
            for f in resampler.resample(None):
                for packet in stream.encode(f):
                    out.mux(packet)
            for packet in stream.encode(None):
                out.mux(packet)
        return out_buf.getvalue()
    finally:
        src.close()
