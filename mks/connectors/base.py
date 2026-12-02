"""Connector contract: a connector turns one configured source into a stream of items.

Connectors never write to the database. The pipeline owns versioning, approval, indexing and audit. Adding a source
type = one connector module + one entry in `registry.CONNECTORS`.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from ..extract import Extracted


@dataclass
class Item:
    external_id: str
    extracted: Extracted
    url: str | None = None
    effective_date: date | None = None
    language_hint: str | None = None
    meta: dict = field(default_factory=dict)
    category: str | None = None


@dataclass
class ItemError:
    target: str
    stage: str  # crawl | extract | security
    message: str


class Connector(Protocol):
    def validate_config(self, config: dict) -> dict: ...

    def items(self, ctx: "SyncContext") -> Iterator[Item | ItemError]: ...


@dataclass
class SyncContext:
    source_id: int
    config: dict
    secrets: dict
    files: list = field(default_factory=list)  # StoredFile rows (files / internal documents)
    read_file: object = None                   # callable(StoredFile) -> bytes


class ConfigError(ValueError):
    pass


def require(config: dict, key: str, kind: type | tuple = str):
    v = config.get(key)
    if v in (None, "", []):
        raise ConfigError(f"'{key}' is required")
    if not isinstance(v, kind):
        raise ConfigError(f"'{key}' has the wrong type")
    return v
