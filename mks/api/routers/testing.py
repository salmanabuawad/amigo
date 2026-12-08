"""Public text testing interface: /test (server-rendered HTML, works without JavaScript or cookies) and /api/test/chat
(JSON). Both ask the production conversation through mks.test_interface; see that module for what is its own."""
from __future__ import annotations

from html import escape
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from ... import test_interface as T

router = APIRouter(tags=["testing"])

LANGS = [("auto", "Automatic / אוטומטי"), ("he", "עברית"), ("en", "English"), ("fr", "Français"), ("es", "Español"),
         ("ru", "Русский"), ("am", "አማርኛ")]
EXAMPLES = ["What rights do new immigrants have?", "הנחת ארנונה בנתניה", "Какой телефон отдела абсорбции в Нетании?",
            "Quand a lieu la foire des droits pour les olim ?", "¿Qué ayuda hay para el alquiler?",
            "በናታንያ ለአዲስ ስደተኛ የአርኖና ቅናሽ ስንት ነው?"]
_CODES = {"invalid": 400, "rate_limited": 429, "busy": 503, "timeout": 504, "error": 500, "disabled": 503}


def _ip(request: Request) -> str:
    """The caller's address (nginx sets X-Real-IP on every public request). A request made on the AI PC itself,
    without that header (the QA runner), is "local": the per-address limit does not apply to it."""
    real = request.headers.get("x-real-ip")
    if real:
        return real
    host = request.client.host if request.client else "?"
    return "local" if host in ("127.0.0.1", "::1") else host


def _disabled_json() -> JSONResponse:
    return JSONResponse({"status": "disabled", "error_message": "The testing interface is switched off."}, 503)


# ------------------------------------------------------------------------------------------------ JSON
class TestChatIn(BaseModel):
    question: str | None = Field(None, max_length=4000)
    q: str | None = Field(None, max_length=4000)
    language: str | None = "auto"
    lang: str | None = None
    session_id: str | None = Field(None, max_length=100)
    bypass_cache: bool | str = False


def _json(result: dict) -> JSONResponse:
    return JSONResponse(result, status_code=_CODES.get(result["status"], 200),
                        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})


@router.get("/api/test/chat")
def test_chat_get(request: Request, q: str = "", question: str = "", lang: str = "auto", language: str = "",
                  session_id: str | None = None, bypass_cache: str = ""):
    if not T.enabled():
        return _disabled_json()
    return _json(T.ask(q or question, language=T.norm_language(language or lang), session_id=session_id, ip=_ip(request),
                       bypass_cache=T.truthy(bypass_cache)))


@router.head("/api/test/chat", include_in_schema=False)
def test_chat_head():
    """Web readers check a link with HEAD before fetching it: the headers only, no question is asked."""
    return Response(status_code=200 if T.enabled() else 503, media_type="application/json",
                    headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})


@router.post("/api/test/chat")
def test_chat_post(body: TestChatIn, request: Request):
    if not T.enabled():
        return _disabled_json()
    return _json(T.ask(body.question or body.q or "", language=T.norm_language(body.lang or body.language),
                       session_id=body.session_id, ip=_ip(request), bypass_cache=T.truthy(body.bypass_cache)))


# ------------------------------------------------------------------------------------------------ HTML
CSS = """
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--ink:#1b1f24;--muted:#5d6670;--line:#d9dee3;--acc:#0b5cad;--warn:#8a5a00;--bad:#a12a2a}
@media (prefers-color-scheme:dark){:root{--bg:#14171b;--card:#1d2127;--ink:#e8ebee;--muted:#a3adb7;--line:#343a42;--acc:#6fb1ff;--warn:#e0b04a;--bad:#ff8a8a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Arial,sans-serif}
main{max-width:860px;margin:0 auto;padding:20px 16px 40px}h1{font-size:1.4rem;margin:0 0 4px}h2{font-size:1.05rem;margin:0 0 8px}
.sub{color:var(--muted);margin:0 0 14px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:0 0 14px}
.warn{border-color:var(--warn);color:var(--ink)}.warn b{color:var(--warn)}.err{border-color:var(--bad)}.err b{color:var(--bad)}
textarea,select,button,input{font:inherit}textarea{width:100%;min-height:76px;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:10px}select{padding:6px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink)}
button{padding:8px 16px;border-radius:8px;border:1px solid var(--acc);background:var(--acc);color:#fff;cursor:pointer}button.sec{background:transparent;color:var(--acc)}
.turn{border-top:1px solid var(--line);padding-top:10px;margin-top:10px}.turn:first-of-type{border-top:0;margin-top:0;padding-top:0}
.q{font-weight:600}.a{white-space:pre-wrap;margin:6px 0}.meta{color:var(--muted);font-size:.85rem}ol{margin:6px 0;padding-inline-start:22px}
a{color:var(--acc)}code{font-size:.85rem;word-break:break-all}dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:6px 0}dt{color:var(--muted)}dd{margin:0;min-width:0;overflow-wrap:anywhere}
@media (max-width:560px){dl{grid-template-columns:1fr}dt{margin-top:6px}}
"""


def _sources_html(sources: list[dict]) -> str:
    if not sources:
        return ""
    items = []
    for s in sources:
        title = escape(s.get("title") or "")
        link = f'<a href="{escape(s["url"])}" rel="noopener nofollow">{title}</a>' if s.get("url") else title
        if s.get("kind") == "form":
            link = f'application form: {link}'
        auth = f' — {escape(s["authority"])}' if s.get("authority") else ""
        items.append(f'<li dir="auto">{link}{auth}</li>')
    return f'<div class="meta">Official sources used:</div><ol>{"".join(items)}</ol>'


def _domains_html(domains: list[dict]) -> str:
    if not domains:
        return ""
    return ('<div class="meta">Rights domains: ' + ", ".join(
        f'<span dir="auto">{escape(d.get("name") or "")}</span> (#{escape(str(d.get("id")))})' for d in domains) + "</div>")


def _turn_html(q: str, a: dict, latest: bool) -> str:
    meta = (f'status <b>{escape(str(a.get("status")))}</b> · language <b>{escape(str(a.get("language")))}</b> · '
            f'written by <b>{escape(str(a.get("answer_path") or "-"))}</b> · <b>{a.get("ms", 0)} ms</b>')
    ident = ' id="answer"' if latest else ""
    return (f'<div class="turn"><div class="q" dir="auto">Q: {escape(q)}</div>'
            f'<div class="a" dir="auto"{ident}>{escape(a.get("content") or "")}</div>'
            f'<div class="meta">{meta}</div>{_domains_html(a.get("domains") or [])}{_sources_html(a.get("sources") or [])}</div>')


def _version_html() -> str:
    v = T.version_info()
    rows = "".join(f"<dt>{escape(k.replace('_', ' '))}</dt><dd>{escape(str(x))}</dd>" for k, x in v.items())
    return f'<details class="card" id="version"><summary><b>Version</b> · {escape(v["application_version"])} · ' \
           f'{escape(v["git_commit"])} · deployed {escape(v["deployed_at_utc"])}</summary><dl>{rows}</dl></details>'


def _page(*, sid: str | None, lang: str, result: dict | None, status: int = 200, disabled: bool = False) -> HTMLResponse:
    hist = T.history(sid) if sid else []
    turns = []
    for i in range(0, len(hist) - 1, 2):
        turns.append(_turn_html(hist[i]["content"], hist[i + 1], latest=i == len(hist) - 2))
    opts = "".join(f'<option value="{c}"{" selected" if c == lang else ""}>{escape(n)}</option>' for c, n in LANGS)
    parts = [f'<h1>Amigo Netanya — text testing</h1><p class="sub">Ask in Hebrew, English, French, Spanish, Russian or '
             f'Amharic. Answers come from the live Amigo engine (local AI over the official knowledge base), without '
             f'voice. Works without JavaScript; questions can also be sent as <code>/test?q=…</code> (add <code>&amp;session_id=…</code> to continue a '
             f'conversation, <code>&amp;bypass_cache=true</code> to answer afresh) or to '
             f'<code>/api/test/chat</code> (JSON).</p>',
             '<p><a href="/test/suite"><b>QA suite: 150 test questions (10 per rights domain) and the latest results →</b></a></p>',
             _version_html(),
             '<div class="card warn" role="note"><b>Do not enter personal or sensitive information</b> (names, ID '
             'numbers, phone numbers, addresses, health details), especially in a link: addresses are kept in browser '
             'history and server logs. Test conversations are kept in memory for 30 minutes and are not stored.</div>']
    if disabled:
        parts.append('<div class="card err"><b>The testing interface is switched off by the administrators.</b></div>')
        return _html("".join(parts), 503)
    if result and result.get("error_message"):
        parts.append(f'<div class="card err" role="alert"><b>{escape(result["status"])}:</b> '
                     f'{escape(result["error_message"])}</div>')
    if result and result.get("notice"):
        parts.append(f'<div class="card warn">{escape(result["notice"])}</div>')
    if result and result.get("status") not in (None, "invalid", "rate_limited", "busy", "timeout", "error"):
        parts.append(
            '<div class="card"><h2>Latest answer</h2><dl>'
            f'<dt>question</dt><dd dir="auto">{escape(result["question"])}</dd>'
            f'<dt>answer</dt><dd dir="auto" style="white-space:pre-wrap">{escape(result.get("answer") or "")}</dd>'
            f'<dt>status</dt><dd>{escape(result["status"])}</dd>'
            f'<dt>detected language</dt><dd>{escape(str(result.get("detected_language")))}</dd>'
            f'<dt>response language</dt><dd>{escape(str(result.get("response_language")))}</dd>'
            f'<dt>written by</dt><dd>{escape(str(result.get("answer_path")))}</dd>'
            f'<dt>intent</dt><dd>{escape(str(result.get("detected_intent")))}</dd>'
            f'<dt>cache</dt><dd>{escape(str(result.get("cache_status")))}</dd>'
            f'<dt>timings</dt><dd>{escape(", ".join(f"{k} {v}" for k, v in (result.get("timings_ms") or {}).items()))}</dd>'
            f'<dt>response time</dt><dd>{result["response_time_ms"]} ms</dd>'
            f'<dt>answer cache</dt><dd>{"bypassed" if result.get("bypass_cache") else "allowed"}</dd>'
            f'<dt>session id</dt><dd><code>{escape(result["session_id"])}</code></dd>'
            f'<dt>request id</dt><dd><code>{escape(str(result.get("request_id")))}</code></dd>'
            f'<dt>generated at</dt><dd>{escape(str(result.get("generated_at_utc")))} UTC</dd>'
            f'<dt>records used</dt><dd>{escape(", ".join(result.get("structured_records") or []) or "-")}</dd></dl>'
            f'{_domains_html(result.get("detected_rights_domains") or [])}'
            f'{_sources_html(result.get("knowledge_sources") or [])}</div>')
    hidden = f'<input type="hidden" name="session_id" value="{escape(sid)}">' if sid else ""
    parts.append(
        f'<form class="card" method="post" action="/test"><label for="q"><h2>Your question</h2></label>'
        f'<textarea id="q" name="q" dir="auto" maxlength="{T.MAX_QUESTION}" required></textarea>{hidden}'
        f'<div class="row"><label for="lang">Language</label><select id="lang" name="lang">{opts}</select>'
        f'<button type="submit">Ask</button></div></form>')
    if sid:
        parts.append(f'<form method="post" action="/test" class="row" style="margin:-4px 0 14px">'
                     f'<input type="hidden" name="end" value="{escape(sid)}"><button class="sec" type="submit">'
                     f'New conversation</button><span class="meta">session <code>{escape(sid)}</code> · follow-up '
                     f'link: <code>/test?session_id={escape(sid)}&amp;q=…</code></span></form>')
    if turns:
        parts.append(f'<section class="card"><h2>Conversation</h2>{"".join(turns)}</section>')
    else:
        ex = "".join(f'<li dir="auto"><a href="/test?{escape(urlencode({"q": e}))}">{escape(e)}</a></li>' for e in EXAMPLES)
        parts.append(f'<section class="card"><h2>Examples</h2><ul>{ex}</ul></section>')
    return _html("".join(parts), status)


def _html(body: str, status: int) -> HTMLResponse:
    doc = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
           'content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">'
           f'<title>Amigo Netanya — text testing</title><style>{CSS}</style></head><body><main>{body}</main></body></html>')
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})


def _handle(request: Request, q: str, lang: str, session_id: str | None, end: str | None,
            bypass_cache: bool = False) -> HTMLResponse:
    if not T.enabled():
        return _page(sid=None, lang="auto", result=None, disabled=True)
    lang = lang if any(c == lang for c, _ in LANGS) else "auto"
    if end:
        T.end(end)
        return _page(sid=None, lang=lang, result=None)
    if not q.strip():
        sid = session_id if session_id and T.history(session_id) else None
        return _page(sid=sid, lang=lang, result=None)
    r = T.ask(q, language=T.norm_language(lang), session_id=session_id, ip=_ip(request), bypass_cache=bypass_cache)
    return _page(sid=r["session_id"], lang=lang, result=r, status=_CODES.get(r["status"], 200))


@router.get("/test", response_class=HTMLResponse, include_in_schema=False)
def test_page(request: Request, q: str = "", question: str = "", lang: str = "auto", language: str = "",
              session_id: str | None = None, bypass_cache: str = ""):
    return _handle(request, q or question, language or lang, session_id, None, T.truthy(bypass_cache))


@router.head("/test", include_in_schema=False)
def test_page_head():
    """Headers only (web readers check links with HEAD first); no question is asked."""
    return Response(status_code=200 if T.enabled() else 503, media_type="text/html; charset=utf-8",
                    headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})


@router.post("/test", response_class=HTMLResponse, include_in_schema=False)
async def test_page_post(request: Request):
    form = await request.form()                    # a plain HTML form (application/x-www-form-urlencoded)
    f = {k: str(form.get(k) or "") for k in ("q", "lang", "session_id", "end", "bypass_cache")}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_handle, request, f["q"][:4000], f["lang"] or "auto", f["session_id"] or None,
                                   f["end"] or None, T.truthy(f["bypass_cache"]))


# ------------------------------------------------------------------------------------------------ QA suite
def _qa_dirs() -> list:
    from pathlib import Path
    here = Path(__file__).resolve()
    return [p / "deploy" / "tools" / "qa" for p in (here.parents[3], Path.cwd(), Path.cwd() / "app")]


def _suite_cases() -> list[dict]:
    import json
    for d in _qa_dirs():
        files = sorted(d.glob("cases_domain_*.json"))
        if files:
            out = []
            for f in files:
                out += json.loads(f.read_text(encoding="utf-8"))
            return out
    return []


def _results_file(ext: str):
    from ...config import get_settings
    return get_settings().storage_dir / "qa" / f"latest.{ext}"


@router.get("/test/suite", response_class=HTMLResponse, include_in_schema=False)
def test_suite():
    """150 clickable questions (10 per rights domain) and the latest QA run's results, without JavaScript."""
    if not T.enabled():
        return _page(sid=None, lang="auto", result=None, disabled=True)
    import json
    cases = _suite_cases()
    try:
        from ...db import SessionLocal
        from ...rights_records import domain_labels
        db = SessionLocal()
        try:
            he, en = dict(domain_labels(db, "he")), dict(domain_labels(db, "en"))
        finally:
            db.close()
    except Exception:  # noqa: BLE001 - names are decoration
        he, en = {}, {}
    meta = ""
    f = _results_file("json")
    if f.exists():
        try:
            m = json.loads(f.read_text(encoding="utf-8")).get("meta", {})
            meta = (f'<p>Latest production QA run: <b>{m.get("passed")} of {m.get("cases")} passed</b>, finished '
                    f'{escape(str(m.get("run_finished", ""))[:16])} UTC. Download the answers: '
                    f'<a href="/test/suite/results.csv">CSV</a> · <a href="/test/suite/results.json">JSON</a></p>')
        except Exception:  # noqa: BLE001
            meta = ""
    groups: dict[str, list[dict]] = {}
    for c in cases:
        groups.setdefault(str(c.get("domain")), []).append(c)
    parts = ['<h1>Amigo Netanya — QA suite</h1><p class="sub">Each question opens the live answer on '
             '<a href="/test">/test</a> (the production pipeline; works without JavaScript). The same questions are '
             'asked by the QA runner, whose results can be downloaded below.</p>',
             f'<div class="card">{meta or "<p>No QA run has been published yet.</p>"}</div>']
    for did in sorted(groups, key=lambda x: int(x) if x.isdigit() else 99):
        items = "".join(
            f'<li dir="auto"><a href="/test?{escape(urlencode({"q": c["question"], "bypass_cache": "true"}))}">'
            f'{escape(c["question"])}</a> <span class="meta">({escape(c.get("language") or "")}, '
            f'{escape(c.get("intent") or "")})</span></li>' for c in groups[did])
        title = f'{did}. {escape(en.get(did, ""))} · <span dir="rtl">{escape(he.get(did, ""))}</span>'
        parts.append(f'<section class="card"><h2>{title}</h2><ol>{items}</ol></section>')
    return _html("".join(parts), 200)


@router.get("/test/suite/results.{ext}", include_in_schema=False)
def test_suite_results(ext: str):
    if ext not in ("json", "csv") or not T.enabled():
        return Response(status_code=404)
    f = _results_file(ext)
    if not f.exists():
        return Response("No QA run has been published yet.", status_code=404, media_type="text/plain")
    media = "application/json" if ext == "json" else "text/csv; charset=utf-8"
    return Response(f.read_bytes(), media_type=media, headers={
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Content-Disposition": f'attachment; filename="amigo-qa-results.{ext}"'})


# ------------------------------------------------------------------------------------------------ external QA API
# POST/GET /api/qa/ask (owner 2026-12-08: independent black-box QA by external evaluators, including AI assistants
# that can only open URLs). The same production conversation as /test and the residents' chat (T.ask → chat_events):
# no separate engine, prompts or knowledge. Caller-named synthetic sessions ("external-qa-001") carry follow-ups; the
# per-address and concurrency limits of /test apply; nothing is stored beyond the 30-minute session; responses are
# never cached or indexed.
_QA_HEADERS = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0",
               "X-Robots-Tag": "noindex, nofollow, noarchive"}


class QaAskIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    language: str | None = "auto"
    session_id: str | None = Field(None, max_length=64)
    new_conversation: bool = False


def _qa_name(session_id: str | None) -> tuple[str, bool]:
    """(session name, whether it is a one-question conversation): without a valid session_id each call stands alone —
    unrelated evaluators never share a conversation."""
    name = (session_id or "").strip()
    if T.QA_SESSION.match(name):
        return name, False
    import secrets
    return f"single-{secrets.token_hex(6)}", True


def _qa_result(q: str, language: str | None, session_id: str | None, new: bool, request: Request) -> tuple[dict, str]:
    name, single = _qa_name(session_id)
    if new:
        T.end(f"qa:{name}")
    r = T.ask(q, language=T.norm_language(language), session_id=None, ip=_ip(request), qa_name=name)
    turns = len(T.history(f"qa:{name}")) // 2
    if single:
        T.end(f"qa:{name}")
        name = None
    out = {"answer": r.get("answer"), "language": r.get("response_language"), "question": r.get("question"),
           "sources": [{"n": s.get("n"), "title": s.get("title"), "url": s.get("url"), "authority": s.get("authority"),
                        "kind": s.get("kind")} for s in r.get("knowledge_sources") or []],
           "response_time_ms": r.get("response_time_ms"), "session_id": name, "conversation_turns": turns,
           "status": r.get("status"), "error_message": r.get("error_message"),
           "detected_language": r.get("detected_language"), "answer_path": r.get("answer_path"),
           "eligibility": r.get("eligibility"),
           "knowledge_base_version": r.get("knowledge_base_version"), "git_commit": r.get("git_commit"),
           "generated_at_utc": r.get("generated_at_utc")}
    return out, r.get("status") or "error"


def _qa_disabled(fmt: str) -> Response:
    msg = "The QA interface is switched off."
    if fmt == "json":
        return JSONResponse({"status": "disabled", "error_message": msg}, 503, headers=_QA_HEADERS)
    return Response(msg, 503, media_type="text/plain; charset=utf-8", headers=_QA_HEADERS)


@router.post("/api/qa/ask")
def qa_ask_post(body: QaAskIn, request: Request):
    """Ask AMIGO one question (JSON). Send the same session_id again for a follow-up; new_conversation=true starts over."""
    if not T.enabled():
        return _qa_disabled("json")
    out, status = _qa_result(body.question, body.language, body.session_id, body.new_conversation, request)
    return JSONResponse(out, status_code=_CODES.get(status, 200), headers=_QA_HEADERS)


@router.head("/api/qa/ask", include_in_schema=False)
def qa_ask_head():
    return Response(status_code=200 if T.enabled() else 503, media_type="text/html", headers=_QA_HEADERS)


@router.get("/api/qa/ask")
def qa_ask_get(request: Request, q: str = "", question: str = "", language: str = "auto", lang: str = "",
               session_id: str | None = None, new: str = "", format: str = "html"):
    """Ask AMIGO one question by URL: readable HTML (default), format=text (plain text) or format=json."""
    fmt = format if format in ("html", "text", "json") else "html"
    if not T.enabled():
        return _qa_disabled(fmt)
    question_ = (q or question).strip()
    if not question_:
        return _qa_help(fmt)
    out, status = _qa_result(question_, lang or language, session_id, T.truthy(new), request)
    code = _CODES.get(status, 200)
    if fmt == "json":
        return JSONResponse(out, status_code=code, headers=_QA_HEADERS)
    if fmt == "text":
        lines = [f"Question: {out['question']}", f"Language: {out['language']}", "",
                 out["answer"] or f"[{out['status']}] {out['error_message'] or ''}", ""]
        if out["sources"]:
            lines.append("Sources:")
            lines += [f"[{s['n']}] {s['title']}" + (f" — {s['url']}" if s["url"] else "") for s in out["sources"]]
        lines += ["", (f"Session: {out['session_id']} (turn {out['conversation_turns']})" if out["session_id"]
                       else "Session: none — one question (add &session_id=NAME to hold a conversation)"),
                  f"Response time: {out['response_time_ms']} ms", f"Status: {out['status']}"]
        return Response("\n".join(lines) + "\n", code, media_type="text/plain; charset=utf-8", headers=_QA_HEADERS)
    return _qa_page(out, code)


def _qa_page(out: dict, code: int) -> HTMLResponse:
    rtl = out.get("language") == "he"
    src = "".join(f"<li>{escape(s['title'] or '')}" + (f' — <a href="{escape(s["url"])}">{escape(s["url"])}</a>' if s["url"] else "")
                  + "</li>" for s in out["sources"])
    sname = out["session_id"] or "my-qa-session"
    nxt = "/api/qa/ask?" + urlencode({"session_id": sname, "q": "QUESTION"})
    new = "/api/qa/ask?" + urlencode({"session_id": sname, "new": "1", "q": "QUESTION"})
    body = (f'<main><h1>AMIGO Netanya — QA answer</h1>'
            f'<div class="card"><p class="q" dir="auto">Q: {escape(out["question"] or "")}</p>'
            f'<div class="a" dir="{"rtl" if rtl else "auto"}">{escape(out["answer"] or ("[" + str(out["status"]) + "] " + str(out["error_message"] or "")))}</div>'
            + (f'<h2>Sources</h2><ol>{src}</ol>' if src else "")
            + f'<dl><dt>Language</dt><dd>{escape(str(out["language"]))}</dd><dt>Status</dt><dd>{escape(str(out["status"]))}</dd>'
              f'<dt>Response time</dt><dd>{out["response_time_ms"]} ms</dd><dt>Session</dt><dd>' + (f'<code>{escape(out["session_id"])}</code> (turn {out["conversation_turns"]})'
                                         if out["session_id"] else 'none — one question') + f'</dd><dt>Knowledge base</dt><dd><code>{escape(str(out["knowledge_base_version"]))}</code></dd></dl></div>'
              f'<div class="card meta">Follow-up in this conversation: <code>{escape(nxt)}</code><br>'
              f'New conversation: <code>{escape(new)}</code><br>Also: <code>&amp;format=text</code> or <code>&amp;format=json</code>.</div></main>')
    return HTMLResponse(f'<!doctype html><html lang="{escape(str(out["language"] or "en"))}"><head><meta charset="utf-8">'
                        f'<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow,noarchive">'
                        f'<title>AMIGO QA answer</title><style>{CSS}</style></head><body>{body}</body></html>', code, headers=_QA_HEADERS)


def _qa_health_data() -> dict:
    """Readable availability of the parts a QA answer needs — no addresses, hosts or internal names."""
    import httpx

    from ... import llm
    from ...config import get_settings
    from ...db import SessionLocal
    from ...models import Document
    from ...rights_records import records
    from sqlalchemy import func, select
    v = T.version_info()
    ai = False
    try:
        s = get_settings()
        if llm.available():
            base = s.llm_base_url.rstrip("/").removesuffix("/v1")
            tags = httpx.get(f"{base}/api/tags", timeout=4).json().get("models") or []
            ai = any(m.get("name", "").split(":")[0] == s.llm_model.split(":")[0] for m in tags)
    except Exception:  # noqa: BLE001
        ai = False
    docs, recs = 0, 0
    try:
        with SessionLocal() as db:
            docs = db.scalar(select(func.count()).select_from(Document)) or 0
        recs = len(records())
    except Exception:  # noqa: BLE001
        pass
    qa = T.enabled()
    return {"application": "available", "ai_engine": "available" if ai else "unavailable",
            "knowledge_base": "available" if docs and recs else "unavailable",
            "knowledge_base_size": f"{docs} documents, {recs} structured rights records",
            "qa_interface": "available" if qa else "switched off",
            "application_version": v["application_version"], "git_commit": v["git_commit"],
            "server_time_utc": v["server_time_utc"]}


@router.get("/api/qa/health")
def qa_health(format: str = "text"):
    """Is the QA path working end to end? (application, local AI model, knowledge base, QA interface)"""
    d = _qa_health_data()
    ok = d["ai_engine"] == "available" and d["knowledge_base"] == "available" and d["qa_interface"] == "available"
    code = 200 if ok else 503
    if format == "json":
        return JSONResponse({"ok": ok, **d}, status_code=code, headers=_QA_HEADERS)
    lines = ["AMIGO Netanya — QA health", "", *[f"{k.replace('_', ' ')}: {val}" for k, val in d.items()],
             "", f"overall: {'OK' if ok else 'NOT READY'}",
             "", "Ask: https://amigo.kortexd.com/api/qa/ask?language=en&q=QUESTION"]
    return Response("\n".join(lines) + "\n", code, media_type="text/plain; charset=utf-8", headers=_QA_HEADERS)


QA_HELP = """AMIGO Netanya — external QA API (the production answer pipeline: same model, knowledge base, retrieval,
prompts, source priority, conflict resolution and conversation handling as the residents' chat).

GET  /api/qa/ask?q=QUESTION&language=en&session_id=external-qa-001     readable HTML answer with sources
     add &format=text (plain text) or &format=json; &new=1 starts the session over
POST /api/qa/ask   {"question": "...", "language": "en", "session_id": "external-qa-001", "new_conversation": false}
     -> {"answer", "language", "sources": [{"n", "title", "url"}], "response_time_ms", "session_id", "status", ...}

language: auto (default), he, en, fr, es, ru, am. session_id: 1-64 letters, digits, "-", "_" or "."; the same id again
is a follow-up in the same conversation (kept 30 minutes). Limits: 60 questions per 5 minutes per address, 2 answered
at a time. Responses are not cached and not indexed. The interactive page is /test.
"""


def _qa_help(fmt: str) -> Response:
    if fmt == "json":
        return JSONResponse({"help": QA_HELP}, headers=_QA_HEADERS)
    if fmt == "text":
        return Response(QA_HELP, media_type="text/plain; charset=utf-8", headers=_QA_HEADERS)
    return HTMLResponse(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow">'
                        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>AMIGO QA API</title>'
                        f'<style>{CSS}</style></head><body><main><h1>AMIGO Netanya — QA API</h1><div class="card"><pre style="white-space:pre-wrap">'
                        f'{escape(QA_HELP)}</pre></div></main></body></html>', headers=_QA_HEADERS)
