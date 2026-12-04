"""Service configuration (environment variables prefixed MKS_, or a .env file).

Nothing about *which* knowledge sources exist lives here: sources are rows in the database, managed through the
admin portal / REST API. This file only holds infrastructure settings.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MKS_", env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://mks:mks@127.0.0.1:5432/mks"
    storage_dir: Path = Path("storage")

    # --- auth -------------------------------------------------------------------------------------------------
    jwt_secret: str = "change-me-change-me-change-me-change-me"
    jwt_ttl_minutes: int = 480

    # --- encryption of confidential documents (Fernet key, urlsafe base64, 32 bytes) -----------------------------
    encryption_key: str | None = None

    # --- local AI ---------------------------------------------------------------------------------------------
    # OpenAI-compatible endpoint of a *local* model server (llama.cpp / vLLM). Hosts that are not loopback / private
    # are refused: no external AI processing.
    llm_base_url: str = "http://127.0.0.1:8080/v1"
    llm_model: str = "local"
    llm_timeout_s: float = 120.0
    # Ollama's OpenAI-compatible API ignores llama.cpp's enable_thinking switch: a thinking model (Gemma 4) then spends
    # max_tokens on hidden reasoning and returns an EMPTY answer. "none" turns it off; unset for llama.cpp.
    llm_reasoning_effort: str | None = None
    llm_enabled: bool = True
    # optional health endpoint of the model server / relay; {"ok": false} or an error = skip LLM work for a while
    llm_health_url: str | None = None
    llm_retry_after_s: float = 300.0
    # "e5-onnx" (multilingual-e5-small, ONNX on the CPU: the Permit360 setup), "bge-m3" (sentence-transformers
    # in-process), "remote" (OpenAI-compatible /v1/embeddings on a *local*
    # model server, e.g. llama.cpp --embedding or the MuniFlow LLM relay) or "hash" (deterministic, tests/dev only)
    embedding_model: str = "hash"
    embedding_base_url: str = "http://127.0.0.1:8080/v1"
    embedding_remote_model: str = "bge-m3"
    embedding_dim: int = 1024
    # e5-onnx: directory with model.onnx, tokenizer.json and PROVENANCE.json (hashes checked at load)
    embedding_model_dir: str = "models/multilingual-e5-small"
    embedding_threads: int = 2
    embedding_device: str | None = None

    # --- crawling / SSRF --------------------------------------------------------------------------------------
    # Hosts on private networks are refused unless listed here (e.g. the municipal document server).
    internal_hosts_allowlist: list[str] = []
    allowed_ports: list[int] = [80, 443, 8080, 8443]
    fetch_timeout_s: float = 30.0
    max_download_bytes: int = 50 * 1024 * 1024
    crawl_max_pages: int = 500
    crawl_delay_s: float = 0.5
    user_agent: str = "MunicipalKnowledgeService/0.1 (+knowledge crawler)"

    # --- uploads / malware ------------------------------------------------------------------------------------
    max_upload_bytes: int = 50 * 1024 * 1024
    clamd_socket: str | None = None  # e.g. /var/run/clamav/clamd.ctl (preferred)
    clamd_host: str | None = None  # e.g. 127.0.0.1
    clamd_port: int = 3310
    require_antivirus: bool = False  # True in production: refuse uploads when clamd is unreachable

    # --- pipeline ---------------------------------------------------------------------------------------------
    chunk_chars: int = 1200
    chunk_overlap: int = 150
    # a change touching more than this share of a document's text is "significant" and needs approval
    significant_change_ratio: float = 0.15
    duplicate_similarity: float = 0.97
    conflict_similarity: float = 0.80
    # confirm conflict candidates with the local LLM (off by default: ingestion must not queue ahead of residents)
    conflict_llm_confirm: bool = False
    rule_support_similarity: float = 0.80  # another source supports a rule whose source went offline
    retrieval_min_score: float = 0.25
    answer_cache: bool = True   # replay verified first answers while the knowledge base is unchanged
    local_jurisdiction: str = "municipal:netanya"   # the city Amigo serves: its own sources are preferred
    local_jurisdiction_boost: float = 1.18
    # the national olim rights guide (web chapters and the ALIYA-TOVA PDFs): the preferred national reference
    preferred_reference_urls: list[str] = ["new-olim-rights-guide", "ALIYA-TOVA-"]
    preferred_reference_boost: float = 1.08
    olim_page_boost: float = 1.12   # pages written for new immigrants (title or address)
    answer_cache_ttl_minutes: int = 24 * 60
    smart_faq_approvals: str | None = None  # local reviewer-approved content-hash JSON; unset = disabled
    # questions per visitor per 5 minutes on the public chat. Keep 30 in production; a loopback-only STAGING
    # instance may raise it for the evaluation (MKS_PUBLIC_CHAT_LIMIT), never the public service.
    public_chat_limit: int = 30
    resident_evidence_chars: int = 4800  # conservative budget; never truncate curated evidence
    # the resident answer engine: "current" (mks/conversation.py) or "layers" (mks/engine: approved answers ->
    # structured rights records -> Haystack retrieval + one streamed local-model call). Default stays "current" until
    # the benchmark (deploy/tools/benchmark_engines.py) shows the new engine is better.
    answer_engine: str = "current"
    rag_model: str = "gemma4:e4b"                  # an Ollama model name
    rag_ollama_url: str = "http://127.0.0.1:11434"
    rag_top_k: int = 5
    rag_min_score: float = 0.35
    # retrieval benchmark 2026-12-04 (bge-m3, 396 cases): vector search alone over all records beat keyword fusion
    # and the domain filter (hit@1 80.7% vs 51.5%); both stay available for later re-tests
    # where the layered engine's rights records come from: "files" (the bundled knowledge/fair-2026 records), "sources"
    # (the admin portal's knowledge sources: crawled pages, uploads), "files+sources", or "none"
    # (no records: the knowledge base was dropped; every removal is kept in the index's version history)
    rag_records: str = "files"
    rag_refresh_s: float = 300.0          # "sources": how often the engine looks for changed source content
    rag_keywords: bool = False
    rag_domain_filter: bool = False

    # --- workers ----------------------------------------------------------------------------------------------
    worker_poll_s: float = 2.0
    scheduler_tick_s: float = 30.0
    job_max_attempts: int = 3

    # --- retention --------------------------------------------------------------------------------------------
    audit_retention_days: int = 7 * 365

    @property
    def is_test(self) -> bool:
        return self.environment == "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
