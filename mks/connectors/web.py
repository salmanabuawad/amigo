"""Websites: specific URLs, and whole sections crawled to a configurable depth."""
from __future__ import annotations

import re
import time
from collections import deque
from collections.abc import Iterator
from urllib import robotparser
from urllib.parse import unquote, urldefrag, urlsplit

from ..config import get_settings
from ..extract import ExtractionError, by_content_type
from ..security.ssrf import UnsafeURL, safe_get, validate_url
from .base import ConfigError, Item, ItemError, SyncContext, require

DOC_EXT = (".pdf", ".docx", ".xlsx", ".csv", ".txt")
SKIP_EXT = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".mp4", ".mp3", ".zip", ".exe", ".css", ".js", ".ico",
            ".woff", ".woff2", ".ttf", ".doc", ".xls", ".ppt", ".pptx")


def _canon(url: str) -> str:
    url = urldefrag(url)[0]
    parts = urlsplit(url)
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    q = "&".join(sorted(p for p in parts.query.split("&") if p and not p.lower().startswith(("utm_", "fbclid", "gclid"))))
    return f"{parts.scheme}://{parts.netloc.lower()}{path}" + (f"?{q}" if q else "")


def _fetch_item(url: str, headers: dict) -> Item | ItemError:
    try:
        r = safe_get(url, headers=headers)
    except UnsafeURL as e:
        return ItemError(url, "security", str(e))
    except Exception as e:  # noqa: BLE001 - network errors are reported, not fatal
        return ItemError(url, "crawl", f"fetch failed: {e}")
    if r.status >= 400:
        return ItemError(url, "crawl", f"HTTP {r.status}")
    try:
        ct = r.content_type or ("application/pdf" if url.lower().endswith(".pdf") else "text/html")
        ex = by_content_type(ct, r.content, r.url)
    except (ExtractionError, ValueError) as e:
        return ItemError(url, "extract", str(e))
    if not ex.title:
        ex.title = urlsplit(r.url).path.rsplit("/", 1)[-1] or r.url
    return Item(external_id=_canon(r.url), extracted=ex, url=r.url,
                language_hint=ex.meta.get("html_lang"),
                meta={"etag": r.headers.get("etag"), "last_modified": r.headers.get("last-modified")})


class UrlConnector:
    def validate_config(self, config: dict) -> dict:
        urls = require(config, "urls", list)
        if len(urls) > 500:
            raise ConfigError("at most 500 URLs per source")
        for u in urls:
            validate_url(u)
        return {"urls": [u.strip() for u in urls], "headers": config.get("headers") or {}}

    def items(self, ctx: SyncContext) -> Iterator[Item | ItemError]:
        headers = {**ctx.config.get("headers", {}), **ctx.secrets.get("headers", {})}
        for u in ctx.config["urls"]:
            yield _fetch_item(u, headers)


class WebsiteSectionConnector:
    """Breadth-first crawl of one website section.

    config: start_url, max_depth (0 = start page only), max_pages, path_prefix (default: the start URL's directory),
    include_patterns / exclude_patterns (regex), follow_documents (PDF/Word/Excel links), respect_robots.
    """

    def validate_config(self, config: dict) -> dict:
        start = require(config, "start_url")
        validate_url(start)
        depth = int(config.get("max_depth", 2))
        if not 0 <= depth <= 10:
            raise ConfigError("max_depth must be between 0 and 10")
        max_pages = int(config.get("max_pages", 200))
        if not 1 <= max_pages <= get_settings().crawl_max_pages:
            raise ConfigError(f"max_pages must be between 1 and {get_settings().crawl_max_pages}")
        path = urlsplit(start).path or "/"
        prefix = config.get("path_prefix") or (path if path.endswith("/") else path.rsplit("/", 1)[0] + "/")
        for p in (config.get("include_patterns") or []) + (config.get("exclude_patterns") or []):
            try:
                re.compile(p)
            except re.error as e:
                raise ConfigError(f"invalid pattern {p!r}: {e}") from e
        return {"start_url": start, "max_depth": depth, "max_pages": max_pages, "path_prefix": prefix,
                "include_patterns": config.get("include_patterns") or [],
                "exclude_patterns": config.get("exclude_patterns") or [],
                "follow_documents": bool(config.get("follow_documents", True)),
                "respect_robots": bool(config.get("respect_robots", True)),
                "headers": config.get("headers") or {}}

    def _robots(self, start: str) -> robotparser.RobotFileParser | None:
        p = urlsplit(start)
        rp = robotparser.RobotFileParser()
        try:
            r = safe_get(f"{p.scheme}://{p.netloc}/robots.txt", max_bytes=512 * 1024)
            if r.status >= 400:
                return None
            rp.parse(r.text().splitlines())
            return rp
        except Exception:  # noqa: BLE001
            return None

    def items(self, ctx: SyncContext) -> Iterator[Item | ItemError]:
        c = ctx.config
        s = get_settings()
        headers = {**c.get("headers", {}), **ctx.secrets.get("headers", {})}
        host = urlsplit(c["start_url"]).netloc.lower()
        inc = [re.compile(p) for p in c["include_patterns"]]
        exc = [re.compile(p) for p in c["exclude_patterns"]]
        robots = self._robots(c["start_url"]) if c["respect_robots"] else None
        seen: set[str] = set()
        queue: deque[tuple[str, int]] = deque([(_canon(c["start_url"]), 0)])
        fetched = 0
        while queue and fetched < c["max_pages"]:
            url, depth = queue.popleft()
            if url in seen:
                continue
            seen.add(url)
            if robots and not robots.can_fetch(s.user_agent, url):
                yield ItemError(url, "crawl", "disallowed by robots.txt")
                continue
            if fetched:
                time.sleep(s.crawl_delay_s)
            fetched += 1
            res = _fetch_item(url, headers)
            yield res
            if isinstance(res, ItemError) or depth >= c["max_depth"]:
                continue
            for link in res.extracted.links:
                link = _canon(link)
                lp = urlsplit(link)
                if lp.scheme not in ("http", "https") or lp.netloc.lower() != host or link in seen:
                    continue
                lower = lp.path.lower()
                if lower.endswith(SKIP_EXT):
                    continue
                is_doc = lower.endswith(DOC_EXT)
                if is_doc and not c["follow_documents"]:
                    continue
                if not is_doc and not lp.path.startswith(c["path_prefix"]):
                    continue
                readable = unquote(link)  # patterns see Hebrew paths as text, not %D7%..
                if inc and not any(p.search(readable) for p in inc):
                    continue
                if any(p.search(readable) for p in exc):
                    continue
                queue.append((link, depth + 1))
