"""bge-m3 on the PC's GPU through CTranslate2 (the model converted offline by deploy/pc/install_pc.sh).

One encoder per process, shared by the knowledge base's embedder and the rights map's question matcher. Int8 weights
(~0.6 GB of GPU memory); on the CPU when the GPU has no room. Dense vector = the [CLS] state, L2-normalized — the same
as sentence-transformers' bge-m3 (cosine ≥ 0.99 between the two, measured).
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger("mks.ct2")
DEFAULT_DIR = Path.home() / ".local/share/amigo-kms/models/bge-m3-ct2"
_lock = threading.Lock()
_enc: "Encoder | None" = None


def model_dir() -> Path:
    return Path(os.environ.get("MKS_RIGHTS_ENCODER_DIR") or DEFAULT_DIR)


def available() -> bool:
    return (model_dir() / "model.bin").exists()


class Encoder:
    def __init__(self, path: Path, device: str):
        import ctranslate2
        from tokenizers import Tokenizer

        self.ct2 = ctranslate2
        self._path = path
        self.tok = Tokenizer.from_file(str(path / "tokenizer.json"))
        try:
            self.enc = ctranslate2.Encoder(str(path), device=device, compute_type="int8_float16" if device == "cuda" else "int8")
            self.device = device
        except RuntimeError as e:
            log.warning("bge-m3 on %s failed (%s); using the CPU", device, e)
            threads = int(os.environ.get("MKS_CT2_CPU_THREADS") or max(4, (os.cpu_count() or 8) - 4))
            self.enc = ctranslate2.Encoder(str(path), device="cpu", compute_type="int8", intra_threads=threads)
            self.device = "cpu"
        self._run = threading.Lock()

    def embed(self, texts: list[str], *, max_tokens: int = 1024, batch: int = 16) -> np.ndarray:
        out = []
        for i in range(0, len(texts), batch):
            ids = [e.ids[:max_tokens - 1] + ([e.ids[-1]] if len(e.ids) > max_tokens else [])
                   for e in self.tok.encode_batch([t or " " for t in texts[i:i + batch]])]
            h = self._forward(ids)
            out.append(h / np.maximum(np.linalg.norm(h, axis=1, keepdims=True), 1e-12))
        return np.vstack(out) if out else np.zeros((0, 1024), np.float32)


    def _forward(self, ids: list[list[int]]) -> np.ndarray:
        """[CLS] states of a batch; on GPU out-of-memory (long passages, a busy card) the batch is split in halves and,
        for a single passage, run on a CPU copy of the model."""
        try:
            with self._run:
                h = self.enc.forward_batch(ids).last_hidden_state
                return np.array(h.to_device(self.ct2.Device.cpu)).astype(np.float32)[:, 0, :]
        except RuntimeError as e:
            if "out of memory" not in str(e) or self.device != "cuda":
                raise
            if len(ids) > 1:
                m = len(ids) // 2
                return np.vstack([self._forward(ids[:m]), self._forward(ids[m:])])
            if getattr(self, "_cpu", None) is None:
                threads = int(os.environ.get("MKS_CT2_CPU_THREADS") or 4)
                self._cpu = self.ct2.Encoder(str(self._path), device="cpu", compute_type="int8", intra_threads=threads)
            h = self._cpu.forward_batch(ids).last_hidden_state
            return np.array(h).astype(np.float32)[:, 0, :]


def get_encoder() -> Encoder:
    global _enc
    with _lock:
        if _enc is None:
            _enc = Encoder(model_dir(), os.environ.get("MKS_RIGHTS_DEVICE", "cuda"))
        return _enc
