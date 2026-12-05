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
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "?")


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
                        headers={"Cache-Control": "no-store"})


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
                    headers={"Cache-Control": "no-store"})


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
            f'<dt>response time</dt><dd>{result["response_time_ms"]} ms</dd>'
            f'<dt>answer cache</dt><dd>{"bypassed" if result.get("bypass_cache") else "allowed"}</dd>'
            f'<dt>session id</dt><dd><code>{escape(result["session_id"])}</code></dd></dl>'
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
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store"})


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
                    headers={"Cache-Control": "no-store"})


@router.post("/test", response_class=HTMLResponse, include_in_schema=False)
async def test_page_post(request: Request):
    form = await request.form()                    # a plain HTML form (application/x-www-form-urlencoded)
    f = {k: str(form.get(k) or "") for k in ("q", "lang", "session_id", "end", "bypass_cache")}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_handle, request, f["q"][:4000], f["lang"] or "auto", f["session_id"] or None,
                                   f["end"] or None, T.truthy(f["bypass_cache"]))
