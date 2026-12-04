"""Local AI integration: an OpenAI-compatible model server on this machine / the municipal network.

`ensure_local` refuses any AI endpoint whose host resolves to a public address: no document content ever leaves for
an external AI service.
"""
from __future__ import annotations

import json
import logging
import re
import time
from functools import lru_cache
from urllib.parse import urlsplit

import httpx

from ..config import get_settings
from ..security.ssrf import is_local_or_private_host


log = logging.getLogger("mks.ai")


class ExternalAIRefused(RuntimeError):
    pass


class LLMUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=16)
def ensure_local(base_url: str) -> str:
    host = urlsplit(base_url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1") or is_local_or_private_host(host):
        return base_url.rstrip("/")
    raise ExternalAIRefused(f"AI endpoint {host} is not local; external AI processing is not allowed")


class LocalLLM:
    def __init__(self, base_url: str | None = None, model: str | None = None):
        s = get_settings()
        self._base_url = ensure_local(base_url or s.llm_base_url)
        self._model = model or s.llm_model
        self.timeout = s.llm_timeout_s
        self.enabled = s.llm_enabled

    def _override(self, key: str):
        try:
            from ..appsettings import get as get_setting  # noqa: PLC0415
            return get_setting("ai.models").get(key)
        except Exception:  # noqa: BLE001
            return None

    @property
    def base_url(self) -> str:
        """Administrators may point Amigo at another *local* model server in the portal (AI models)."""
        url = self._override("llm_base_url")
        return ensure_local(url) if url else self._base_url

    @property
    def model(self) -> str:
        return self._override("llm_model") or self._model

    _down_until: float = 0.0  # circuit breaker shared by all instances in the process

    def _available(self, interactive: bool = False) -> None:
        """Background work (ingestion) backs off for a while after a failure; a resident's question always tries."""
        s = get_settings()
        now = time.monotonic()
        if now < LocalLLM._down_until and not interactive:
            raise LLMUnavailable("local LLM unavailable (circuit open); retrying later")
        if s.llm_health_url:
            try:
                r = httpx.get(ensure_local(s.llm_health_url), timeout=5)
                ok = r.status_code == 200 and (r.json().get("ok", True) if "json" in r.headers.get("content-type", "") else True)
            except (httpx.HTTPError, ValueError):
                ok = False
            if not ok:
                if not interactive:
                    LocalLLM._down_until = now + 60
                log.warning("local model server not ready (health check)")
                raise LLMUnavailable("local model server reports it is not ready")

    def chat(self, messages: list[dict], *, max_tokens: int = 800, temperature: float = 0.1,
             json_mode: bool = False, interactive: bool = False, model: str | None = None) -> str:
        if not self.enabled:
            raise LLMUnavailable("local LLM disabled (MKS_LLM_ENABLED=false)")
        self._available(interactive)
        body: dict = {"model": model or self.model, "messages": messages, "max_tokens": max_tokens,
                      "temperature": temperature, "stream": False,
                      # Qwen-style models: no hidden reasoning for extraction tasks
                      "chat_template_kwargs": {"enable_thinking": False}}
        if get_settings().llm_reasoning_effort:      # Ollama: "none" switches a thinking model's reasoning off
            body["reasoning_effort"] = get_settings().llm_reasoning_effort
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout)
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"] or ""
        except (httpx.HTTPError, KeyError, ValueError) as e:
            if not interactive:
                LocalLLM._down_until = time.monotonic() + get_settings().llm_retry_after_s
            log.warning("local LLM call failed (%s): %s", "interactive" if interactive else "background", e)
            raise LLMUnavailable(f"local LLM call failed: {e}") from e
        return re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()

    def stream(self, messages: list[dict], *, max_tokens: int = 900, temperature: float = 0.0, model: str | None = None):
        """Yield the answer text as it is generated (OpenAI-compatible SSE)."""
        if not self.enabled:
            raise LLMUnavailable("local LLM disabled (MKS_LLM_ENABLED=false)")
        self._available(interactive=True)
        body = {"model": model or self.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature,
                "stream": True, "chat_template_kwargs": {"enable_thinking": False}}
        if get_settings().llm_reasoning_effort:
            body["reasoning_effort"] = get_settings().llm_reasoning_effort
        in_think = False
        try:
            with httpx.stream("POST", f"{self.base_url}/chat/completions", json=body, timeout=self.timeout) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        delta = json.loads(data)["choices"][0].get("delta", {}).get("content") or ""
                    except (ValueError, KeyError, IndexError):
                        continue
                    if "<think>" in delta:
                        in_think = True
                    if in_think:
                        if "</think>" in delta:
                            in_think = False
                            delta = delta.split("</think>", 1)[1]
                        else:
                            continue
                    if delta:
                        yield delta
        except httpx.HTTPError as e:
            log.warning("local LLM stream failed: %s", e)
            raise LLMUnavailable(f"local LLM call failed: {e}") from e

    def chat_json(self, messages: list[dict], **kw) -> dict | list:
        raw = self.chat(messages, json_mode=True, **kw)
        m = re.search(r"(\{.*\}|\[.*\])", raw, re.S)
        if not m:
            raise LLMUnavailable("LLM did not return JSON")
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError as e:
            raise LLMUnavailable(f"LLM returned invalid JSON: {e}") from e


_llm: LocalLLM | None = None


def get_llm() -> LocalLLM:
    global _llm
    if _llm is None:
        _llm = LocalLLM()
    return _llm


def set_llm(llm) -> None:
    """Tests / alternative runtimes inject their own client."""
    global _llm
    _llm = llm
