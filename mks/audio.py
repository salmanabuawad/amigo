"""Audio for the mayor's welcome recordings: decoding (PyAV / FFmpeg), OGG/Opus and MP3 encoding, and the loudness
track the resident app uses to animate the portrait while a recording plays. No AI."""
from __future__ import annotations

import io

RATE = 16000
ENV_FPS = 25


def decode(data: bytes, rate: int = RATE):
    """Mono float32 samples at `rate`. PyAV (FFmpeg's libraries) decodes; anything it cannot read raises."""
    import av  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    out = []
    with av.open(io.BytesIO(data)) as c:
        rs = av.AudioResampler(format="flt", layout="mono", rate=rate)
        for frame in c.decode(audio=0):
            for f in rs.resample(frame):
                out.append(f.to_ndarray().reshape(-1))
        for f in rs.resample(None):
            out.append(f.to_ndarray().reshape(-1))
    return np.concatenate(out).astype("float32") if out else np.zeros(0, dtype="float32")


def loudness_track(audio: bytes) -> str:
    """The recording's loudness, ENV_FPS values per second, each a hex digit 0-f (0 = silent, f = loudest)."""
    import numpy as np  # noqa: PLC0415

    try:
        x = decode(audio)
    except Exception:  # noqa: BLE001 - no animation is better than no recording
        return ""
    hop = RATE // ENV_FPS
    n = len(x) // hop
    if n == 0:
        return ""
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    ref = float(np.percentile(rms, 95)) or 1.0
    lv = np.clip(rms / ref, 0, 1) ** 0.7
    lv[rms < ref * 0.08] = 0
    return "".join("0123456789abcdef"[int(round(v * 15))] for v in lv)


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
