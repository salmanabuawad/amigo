"""Download every model the AI PC uses (run once on a new PC, with internet; afterwards everything runs offline).

    ~/.local/share/amigo-kms/venv/bin/python deploy/pc/fetch_models.py [--skip-llm]

* Hugging Face models go to the standard cache (~/.cache/huggingface), where the services find them offline.
* The language model (GGUF) goes to ~/.local/share/amigo-kms/models/, used by amigo-kms-llm.service.
Licences: Gemma 4 (Apache-2.0), Whisper (MIT), ivrit-ai (Apache-2.0), bge-m3 (MIT); the Hebrew "shaul" voice, the
French SIWIS voice and Meta MMS (Amharic) are non-commercial - see mks/speech/tts.py.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

LLM = ("google/gemma-4-E4B-it-qat-q4_0-gguf", "gemma-4-E4B_q4_0-it.gguf")   # served as "gemma-4-e4b"
SNAPSHOTS = [
    "BAAI/bge-m3",                                   # embeddings (1024-d)
    "mobiuslabsgmbh/faster-whisper-large-v3-turbo",  # speech-to-text: en/fr/es/ru + language detection
    "ivrit-ai/whisper-large-v3-turbo-ct2",           # speech-to-text: Hebrew
    "facebook/mms-tts-amh",                          # Amharic voice
    "facebook/mms-tts-heb", "facebook/mms-tts-eng", "facebook/mms-tts-fra",   # fallbacks
    "thewh1teagle/phonikud-tts-checkpoints",         # Hebrew voice "shaul"
]
FILES = [
    ("thewh1teagle/phonikud-onnx", "phonikud-1.0.int8.onnx"),   # Hebrew diacritics
    ("dicta-il/dictabert-large-char-menaked", "tokenizer.json"),  # its tokenizer (without it Hebrew falls back to MMS)
]
PIPER = ["en/en_US/ljspeech/high/en_US-ljspeech-high", "fr/fr_FR/siwis/medium/fr_FR-siwis-medium",
         "es/es_ES/davefx/medium/es_ES-davefx-medium", "ru/ru_RU/irina/medium/ru_RU-irina-medium"]
OPTIONAL = ["facebook/mms-1b-all"]                  # Amharic speech-to-text (3.7 GB; --with-amharic-stt)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-llm", action="store_true")
    ap.add_argument("--with-amharic-stt", action="store_true")
    a = ap.parse_args()
    for repo in SNAPSHOTS + (OPTIONAL if a.with_amharic_stt else []):
        print("·", repo, flush=True)
        snapshot_download(repo)
    for repo, name in FILES:
        print("·", repo, name, flush=True)
        hf_hub_download(repo, name)
    for p in PIPER:
        print("· piper", p.rsplit("/", 1)[1], flush=True)
        hf_hub_download("rhasspy/piper-voices", p + ".onnx")
        hf_hub_download("rhasspy/piper-voices", p + ".onnx.json")
    if not a.skip_llm:
        dest = Path.home() / ".local/share/amigo-kms/models"
        dest.mkdir(parents=True, exist_ok=True)
        print("·", LLM[0], "->", dest, flush=True)
        hf_hub_download(LLM[0], LLM[1], local_dir=dest)
    print("all models are in place")


if __name__ == "__main__":
    main()
