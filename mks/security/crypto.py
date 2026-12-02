"""Encryption at rest for confidential documents and source secrets (Fernet / AES-128-CBC + HMAC)."""
from __future__ import annotations

import json
from functools import lru_cache

from cryptography.fernet import Fernet

from ..config import get_settings


class EncryptionUnavailable(RuntimeError):
    pass


@lru_cache
def _fernet() -> Fernet:
    key = get_settings().encryption_key
    if not key:
        raise EncryptionUnavailable("MKS_ENCRYPTION_KEY is not set; confidential content cannot be stored")
    return Fernet(key.encode())


def encryption_available() -> bool:
    try:
        _fernet()
        return True
    except Exception:
        return False


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return _fernet().decrypt(token)


def encrypt_text(text: str) -> bytes:
    return encrypt_bytes(text.encode("utf-8"))


def decrypt_text(token: bytes | None) -> str:
    return decrypt_bytes(token).decode("utf-8") if token else ""


def encrypt_json(obj: dict) -> bytes:
    return encrypt_text(json.dumps(obj))


def decrypt_json(token: bytes | None) -> dict:
    return json.loads(decrypt_text(token)) if token else {}
