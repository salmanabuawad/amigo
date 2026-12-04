"""REST APIs, government open-data repositories (CKAN), uploaded files / internal documents, manual knowledge."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import date, datetime

from ..extract import ExtractionError, Extracted, by_content_type, by_filename, from_json
from ..security.ssrf import UnsafeURL, safe_get, validate_url
from .base import ConfigError, Item, ItemError, SyncContext, require
from .web import UrlConnector


def _rules_cfg(config: dict) -> dict:
    """Per-source eligibility-rule extraction: heuristic (cue patterns, the default) | off, and a per-document cap."""
    mode = config.get("rules_extraction") or "heuristic"
    if mode not in ("heuristic", "off"):
        raise ConfigError("rules_extraction must be heuristic or off")
    out = {"rules_extraction": mode}
    if config.get("rules_max_per_document"):
        out["rules_max_per_document"] = max(1, min(int(config["rules_max_per_document"]), 50))
    return out


def _dig(obj, path: str | None):
    if not path:
        return obj
    for part in path.split("."):
        if isinstance(obj, dict):
            obj = obj.get(part)
        elif isinstance(obj, list) and part.isdigit():
            obj = obj[int(part)] if int(part) < len(obj) else None
        else:
            return None
    return obj


def _parse_date(v) -> date | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        try:
            return datetime.strptime(str(v), "%d/%m/%Y").date()
        except ValueError:
            return None


class RestApiConnector:
    """config:
      url, params {}, headers {} (non-secret), records_path ("data.items"; empty = whole response),
      id_field, title_field, text_fields [] (empty = all fields), url_template ("https://…/{id}"), date_field,
      pagination {type: none|page|offset|cursor, param, size_param, size, max_pages, cursor_path}
    secrets: headers {"Authorization": "Bearer …"} or {"X-Api-Key": …}
    """

    def validate_config(self, config: dict) -> dict:
        validate_url(require(config, "url"))
        pag = config.get("pagination") or {"type": "none"}
        if pag.get("type", "none") not in ("none", "page", "offset", "cursor"):
            raise ConfigError("pagination.type must be none, page, offset or cursor")
        return {**config, "pagination": pag, "params": config.get("params") or {},
                "headers": config.get("headers") or {}, "text_fields": config.get("text_fields") or []}

    def _pages(self, ctx: SyncContext):
        c = ctx.config
        pag = c["pagination"]
        headers = {"Accept": "application/json", **c["headers"], **ctx.secrets.get("headers", {})}
        params = dict(c["params"])
        size = int(pag.get("size", 100))
        if pag.get("size_param"):
            params[pag["size_param"]] = size
        max_pages = int(pag.get("max_pages", 50))
        cursor = None
        for i in range(max_pages):
            if pag["type"] == "page":
                params[pag.get("param", "page")] = i + int(pag.get("start", 1))
            elif pag["type"] == "offset":
                params[pag.get("param", "offset")] = i * size
            elif pag["type"] == "cursor" and cursor:
                params[pag.get("param", "cursor")] = cursor
            r = safe_get(c["url"], headers=headers, params=params)
            if r.status >= 400:
                raise RuntimeError(f"HTTP {r.status} from API")
            body = json.loads(r.text())
            records = _dig(body, c.get("records_path"))
            records = records if isinstance(records, list) else [records] if records else []
            yield records
            if pag["type"] == "none" or not records or (pag["type"] != "cursor" and len(records) < size):
                return
            if pag["type"] == "cursor":
                cursor = _dig(body, pag.get("cursor_path", "next"))
                if not cursor:
                    return

    def items(self, ctx: SyncContext) -> Iterator[Item | ItemError]:
        c = ctx.config
        try:
            for records in self._pages(ctx):
                for rec in records:
                    if not isinstance(rec, dict):
                        continue
                    rid = str(rec.get(c.get("id_field") or "id") or
                              hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()[:16])
                    view = {k: rec.get(k) for k in c["text_fields"]} if c["text_fields"] else rec
                    ex = from_json(view)
                    ex.title = str(rec.get(c.get("title_field") or "title") or rid)[:300]
                    ex.tables = []
                    url = c["url_template"].format(id=rid, **{k: v for k, v in rec.items() if isinstance(v, (str, int))}) \
                        if c.get("url_template") else None
                    yield Item(external_id=f"record:{rid}", extracted=ex, url=url,
                               effective_date=_parse_date(rec.get(c.get("date_field") or "")))
        except UnsafeURL as e:
            yield ItemError(c["url"], "security", str(e))
        except Exception as e:  # noqa: BLE001
            yield ItemError(c["url"], "crawl", f"API error: {e}")


class OpenDataConnector:
    """Government open-data repository with a CKAN API (e.g. https://data.gov.il).

    config: portal_url, dataset_ids [] and / or organization, formats ["csv","xlsx","json","pdf"], max_resources
    """

    def validate_config(self, config: dict) -> dict:
        portal = require(config, "portal_url").rstrip("/")
        validate_url(portal)
        if not config.get("dataset_ids") and not config.get("organization"):
            raise ConfigError("dataset_ids or organization is required")
        return {"portal_url": portal, "dataset_ids": config.get("dataset_ids") or [],
                "organization": config.get("organization") or "",
                "formats": [f.lower() for f in (config.get("formats") or ["csv", "xlsx", "json", "pdf"])],
                "max_resources": int(config.get("max_resources", 50))}

    def _api(self, portal: str, action: str, params: dict):
        r = safe_get(f"{portal}/api/3/action/{action}", params=params, headers={"Accept": "application/json"})
        body = json.loads(r.text())
        if not body.get("success"):
            raise RuntimeError(f"CKAN {action} failed: {body.get('error')}")
        return body["result"]

    def items(self, ctx: SyncContext) -> Iterator[Item | ItemError]:
        c = ctx.config
        portal = c["portal_url"]
        try:
            ids = list(c["dataset_ids"])
            if c["organization"]:
                res = self._api(portal, "package_search", {"fq": f"organization:{c['organization']}", "rows": 100})
                ids += [p["name"] for p in res.get("results", [])]
        except Exception as e:  # noqa: BLE001
            yield ItemError(portal, "crawl", f"open-data catalog error: {e}")
            return
        count = 0
        for ds in ids:
            try:
                pkg = self._api(portal, "package_show", {"id": ds})
            except Exception as e:  # noqa: BLE001
                yield ItemError(f"{portal} dataset {ds}", "crawl", str(e))
                continue
            for res in pkg.get("resources", []):
                fmt = (res.get("format") or "").lower()
                if fmt not in c["formats"] or count >= c["max_resources"]:
                    continue
                count += 1
                url = res.get("url") or ""
                try:
                    r = safe_get(url)
                    if r.status >= 400:
                        raise RuntimeError(f"HTTP {r.status}")
                    ex = by_filename(f"resource.{fmt}", r.content) if fmt in ("csv", "xlsx", "json", "pdf", "txt") \
                        else by_content_type(r.content_type, r.content, url)
                except UnsafeURL as e:
                    yield ItemError(url, "security", str(e))
                    continue
                except (ExtractionError, Exception) as e:  # noqa: BLE001
                    yield ItemError(url, "extract", str(e))
                    continue
                ex.title = f"{pkg.get('title') or ds} — {res.get('name') or fmt}"
                ex.meta.update({"dataset": ds, "resource_id": res.get("id"), "license": pkg.get("license_title")})
                yield Item(external_id=f"ckan:{ds}:{res.get('id')}", extracted=ex, url=url,
                           effective_date=_parse_date(res.get("last_modified") or pkg.get("metadata_modified")))


class FilesConnector:
    """Uploaded files (PDF, Word, Excel, CSV, TXT, JSON). Internal documents may also list internal-server URLs.

    Record files: a .jsonl file (or a .json list, with `rows_as_records`) holds one knowledge item per record:
    {id, title, text, url?, category?, language?, updated_at?, effective_date?}. Each record becomes its own document
    (external id `record:<id>`), so a re-uploaded export updates, adds and archives records one by one. Only the latest
    upload of each file name counts.
    """

    def __init__(self, allow_urls: bool = False):
        self.allow_urls = allow_urls

    def validate_config(self, config: dict) -> dict:
        out = {"rows_as_records": bool(config.get("rows_as_records", False))}
        # the official address of each uploaded file, so answers can cite it: {"filename.pdf": "https://..."}
        urls = config.get("file_urls") or {}
        if not isinstance(urls, dict) or not all(isinstance(u, str) and u.startswith("https://") for u in urls.values()):
            raise ConfigError("file_urls must map file names to https:// addresses")
        out["file_urls"] = urls
        out.update(_rules_cfg(config))
        if self.allow_urls and config.get("urls"):
            out.update(UrlConnector().validate_config({"urls": config["urls"]}))
        return out

    def _is_records(self, f, ctx: SyncContext) -> bool:
        name = f.filename.lower()
        return name.endswith(".jsonl") or (name.endswith(".json") and ctx.config.get("rows_as_records"))

    def _records(self, f, data: bytes) -> Iterator[Item | ItemError]:
        from ..extract import _decode, _norm
        from ..knowledge_records import normalize_record

        raw = _decode(data)
        if f.filename.lower().endswith(".jsonl"):
            rows = []
            for n, line in enumerate(raw.splitlines(), 1):
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError as e:
                        yield ItemError(f"{f.filename} line {n}", "extract", f"invalid JSON: {e}")
        else:
            try:
                rows = json.loads(raw)
            except json.JSONDecodeError as e:
                yield ItemError(f.filename, "extract", f"invalid JSON: {e}")
                return
            rows = rows if isinstance(rows, list) else [rows]
        for r in rows:
            if not isinstance(r, dict):
                continue
            r = normalize_record(r)
            rid = str(r.get("id") or "").strip()
            text = _norm(str(r.get("text") or r.get("content") or ""))
            title = str(r.get("title") or "").strip()
            if not rid or not text:
                yield ItemError(f"{f.filename} record {rid or '?'}", "extract", "record needs an id and a text")
                continue
            url = r.get("url") if isinstance(r.get("url"), str) and r["url"].startswith(("http://", "https://")) else None
            if title and not text.startswith(title):
                # the title is often the resident's own wording ("סיוע במשכנתא"): searchable, and the first line the
                # answering model reads
                text = f"{title}\n{text}"
            yield Item(external_id=f"record:{rid}"[:1000],
                       extracted=Extracted(title=(title or rid)[:500], text=text, meta={"mime": "record",
                                                                                        "file": f.filename}),
                       url=url, language_hint=r.get("language") if isinstance(r.get("language"), str) else None,
                       effective_date=_parse_date(r.get("effective_date") or r.get("updated_at")),
                       category=str(r["category"])[:200] if r.get("category") else None,
                       meta={"file_id": f.id, "record_id": rid, **{k: r[k] for k in ("verification_status", "review_status", "source_access", "reviewed_at", "provider_id", "conflict_review", "record_schema_version") if k in r}})

    def items(self, ctx: SyncContext) -> Iterator[Item | ItemError]:
        latest: dict[str, object] = {}
        for f in ctx.files:
            if self._is_records(f, ctx) and (f.filename not in latest or f.id > latest[f.filename].id):
                latest[f.filename] = f
        for f in ctx.files:
            if f.scan_status != "clean":
                yield ItemError(f.filename, "security", f"file not processed: malware scan {f.scan_status}")
                continue
            if self._is_records(f, ctx):
                if latest.get(f.filename) is f:
                    yield from self._records(f, ctx.read_file(f))
                continue
            try:
                ex = by_filename(f.filename, ctx.read_file(f))
            except ExtractionError as e:
                yield ItemError(f.filename, "extract", str(e))
                continue
            yield Item(external_id=f"file:{f.id}", extracted=ex, url=(ctx.config.get("file_urls") or {}).get(f.filename),
                       language_hint=f.language_hint,
                       meta={"filename": f.filename, "sha256": f.sha256, "file_id": f.id})
        if self.allow_urls and ctx.config.get("urls"):
            yield from UrlConnector().items(ctx)


class ManualConnector:
    """Knowledge typed in by administrators: config.entries = [{id, title, text, language, effective_date, url}]
    (url: the official page the text comes from, shown with the answer)."""

    def validate_config(self, config: dict) -> dict:
        entries = config.get("entries") or []
        seen = set()
        for i, e in enumerate(entries):
            if not str(e.get("title", "")).strip() or not str(e.get("text", "")).strip():
                raise ConfigError(f"entry {i + 1}: title and text are required")
            e["id"] = str(e.get("id") or hashlib.sha256(e["title"].encode()).hexdigest()[:12])
            if e["id"] in seen:
                raise ConfigError(f"duplicate entry id {e['id']}")
            seen.add(e["id"])
            if e.get("url"):
                validate_url(str(e["url"]))
        return {"entries": entries}

    def items(self, ctx: SyncContext) -> Iterator[Item | ItemError]:
        from ..extract import _norm

        for e in ctx.config.get("entries", []):
            yield Item(external_id=f"manual:{e['id']}",
                       extracted=Extracted(title=e["title"].strip(), text=_norm(e["text"]), meta={"mime": "manual"}),
                       language_hint=e.get("language"), effective_date=_parse_date(e.get("effective_date")),
                       url=e.get("url") or None)
