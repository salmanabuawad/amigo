"""Local embeddings (BAAI/bge-m3 by default: 1024 dims, multilingual incl. Hebrew and Amharic)."""
from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol

import httpx

import numpy as np

from ..config import get_settings
from .local import ensure_local


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...       # documents / passages

    def embed_query(self, text: str) -> list[float]: ...               # search queries


class _SymmetricQuery:
    """Models without separate query encoding embed queries like passages."""

    def embed_query(self, text: str) -> list[float]:
        return self.embed([text])[0]


class HashEmbedder(_SymmetricQuery):
    """Deterministic bag-of-character-n-grams embedder. Tests and development only (no model download)."""

    name = "hash"

    def __init__(self, dim: int):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = np.zeros(self.dim, dtype=np.float32)
            words = re.findall(r"\w+", t.lower())
            feats = words + [w[i:i + 3] for w in words for i in range(max(1, len(w) - 2))]
            for f in feats:
                h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
                v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            n = float(np.linalg.norm(v))
            out.append((v / n).tolist() if n else v.tolist())
        return out


class SentenceTransformerEmbedder(_SymmetricQuery):
    def __init__(self, model: str, dim: int, device: str | None):
        from sentence_transformers import SentenceTransformer  # optional dependency

        self.name = model
        self.dim = dim
        self._m = SentenceTransformer("BAAI/bge-m3" if model == "bge-m3" else model, device=device)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vecs = self._m.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vecs]


class RemoteLocalEmbedder(_SymmetricQuery):
    """OpenAI-compatible /v1/embeddings on a local model server (llama.cpp --embedding, vLLM, MuniFlow relay)."""

    def __init__(self, base_url: str, model: str, dim: int):
        self.base_url = ensure_local(base_url)
        self.name = f"remote:{model}"
        self.model = model
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 16):
            batch = texts[i:i + 16]
            r = httpx.post(f"{self.base_url}/embeddings", json={"model": self.model, "input": batch},
                           timeout=get_settings().llm_timeout_s)
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d["index"])
            for d in data:
                v = d["embedding"]
                if len(v) != self.dim:
                    raise ValueError(f"embedding dimension {len(v)} != configured {self.dim}")
                n = math.sqrt(sum(x * x for x in v)) or 1.0
                out.append([x / n for x in v])
        return out


class E5OnnxEmbedder:
    """intfloat/multilingual-e5-small as ONNX on the server CPU (the Permit360 setup): 384 dims, mean pooling,
    "query: " / "passage: " prefixes. Files are verified against PROVENANCE.json before loading."""

    def __init__(self, model_dir: str, threads: int, dim: int):
        import hashlib
        import json
        from pathlib import Path

        import onnxruntime as ort
        from tokenizers import Tokenizer

        d = Path(model_dir)
        prov = json.loads((d / "PROVENANCE.json").read_text()) if (d / "PROVENANCE.json").exists() else {}
        for fname, expected in (prov.get("files") or {}).items():
            if expected.startswith("sha256:"):
                h = hashlib.sha256()
                with open(d / fname, "rb") as f:
                    for block in iter(lambda: f.read(1 << 20), b""):
                        h.update(block)
                if h.hexdigest() != expected[7:]:
                    raise RuntimeError(f"embedding model file {fname} does not match its recorded hash")
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads
        self._s = ort.InferenceSession(str(d / "model.onnx"), o, providers=["CPUExecutionProvider"])
        self._t = Tokenizer.from_file(str(d / "tokenizer.json"))
        self._t.enable_truncation(512)
        self._t.enable_padding()
        self._inputs = {i.name for i in self._s.get_inputs()}
        self.name = f"{prov.get('repository', 'e5')}@{str(prov.get('revision', ''))[:7]}"
        self.dim = dim

    def _run(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 16):
            enc = self._t.encode_batch(texts[i:i + 16])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self._inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self._s.run(None, feed)[0]
            v = (h * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            v = v / np.linalg.norm(v, axis=1, keepdims=True)
            out.extend(v.astype("float32").tolist())
        if out and len(out[0]) != self.dim:
            raise ValueError(f"embedding dimension {len(out[0])} != configured {self.dim}")
        return out

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._run(["passage: " + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._run(["query: " + text])[0]


_embedder: Embedder | None = None


class CT2Embedder(_SymmetricQuery):
    """bge-m3 on the GPU (mks/ai/ct2_encoder.py): MKS_EMBEDDING_BACKEND=ct2 with MKS_EMBEDDING_MODEL=bge-m3."""

    def __init__(self, dim: int):
        from .ct2_encoder import get_encoder

        self.dim = dim
        self._e = get_encoder()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._e.embed(texts).tolist()


def internal_key() -> str:
    """The key the worker uses for the API's internal embedding endpoint (derived from the service's JWT secret)."""
    import hashlib
    import hmac

    return hmac.new(get_settings().jwt_secret.encode(), b"internal-embeddings", hashlib.sha256).hexdigest()


class ViaApiEmbedder(_SymmetricQuery):
    """The worker's documents embedded by the API's bge-m3 on the GPU (POST {base}/internal/embeddings): one copy of
    the model on the 6 GB card serves both. Falls back to the local encoder if the API cannot be reached."""

    def __init__(self, base: str, dim: int):
        self.base, self.dim, self._local = base.rstrip("/"), dim, None

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            r = httpx.post(f"{self.base}/internal/embeddings", json={"texts": texts}, timeout=120,
                           headers={"X-Internal-Key": internal_key()})
            r.raise_for_status()
            return r.json()["vectors"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            if self._local is None:
                import logging
                logging.getLogger("mks.embeddings").warning("API embedding unavailable (%s); embedding locally", e)
                self._local = CT2Embedder(self.dim)
            return self._local.embed(texts)


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        s = get_settings()
        if s.embedding_model == "hash":
            _embedder = HashEmbedder(s.embedding_dim)
        elif s.embedding_model == "e5-onnx":
            _embedder = E5OnnxEmbedder(s.embedding_model_dir, s.embedding_threads, s.embedding_dim)
        elif s.embedding_model == "remote":
            _embedder = RemoteLocalEmbedder(s.embedding_base_url, s.embedding_remote_model, s.embedding_dim)
        elif s.embedding_model == "bge-m3" and os.environ.get("MKS_EMBEDDING_BACKEND") == "ct2" and os.environ.get("MKS_EMBED_VIA_API"):
            _embedder = ViaApiEmbedder(os.environ["MKS_EMBED_VIA_API"], s.embedding_dim)
        elif s.embedding_model == "bge-m3" and os.environ.get("MKS_EMBEDDING_BACKEND") == "ct2" and _ct2_ok():
            _embedder = CT2Embedder(s.embedding_dim)
        else:
            _embedder = SentenceTransformerEmbedder(s.embedding_model, s.embedding_dim, s.embedding_device)
    return _embedder


def _ct2_ok() -> bool:
    from .ct2_encoder import available
    return available()


def cosine(a: list[float], b: list[float]) -> float:
    va, vb = np.asarray(a), np.asarray(b)
    d = float(np.linalg.norm(va) * np.linalg.norm(vb))
    return float(va @ vb / d) if d else 0.0
