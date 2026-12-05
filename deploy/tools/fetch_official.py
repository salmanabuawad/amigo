"""Save an official page as a text snapshot (knowledge/official/<slug>.txt) for Amigo's structured rights records.

    python deploy/tools/fetch_official.py <slug> <url>          # prints the snapshot's first lines

Snapshot format: line 1 = the page's title, line 2 = its address, line 3 = "fetched: <UTC time>", line 4 empty, then the
page's main text (navigation, menus and footers removed). The records' quotes are checked against these files
(deploy/tools/verify_records.py), so a record can only state what an official page says.

gov.il refuses automated access (HTTP 403): its pages are read in a browser and saved in the same format by hand.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[2] / "knowledge" / "official"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
# the main content of each site (the rest is navigation)
MAIN = [r'<div[^>]+id="mw-content-text"', r"<main\b", r'<div[^>]+id="content"', r"<article\b", r"<body\b"]
DROP = r"<(script|style|noscript|nav|header|footer|svg|iframe)\b.*?</\1>"
# forms are dropped one by one, except SharePoint's page-wide <form id="aspnetForm"> (btl.gov.il, netanya.muni.il),
# which wraps the whole page
FORM = r'<form\b(?![^>]*id="aspnetForm")[^>]*>.*?</form>'



def netanya_main(html: str, base: str) -> str:
    """netanya.muni.il (SharePoint): only the page's own content area — between the breadcrumbs (or the main
    placeholder) and the web-part zone / contact box; otherwise the site's contact-form widget is all that is saved.
    Relative links become absolute, and entity-encoded addresses (https&#58;//) are decoded."""
    from urllib.parse import urljoin
    s = html.find('class="breadcrumbs')
    if s < 0:
        s = html.find("PlaceHolderMain")
    ends = [x for x in (html.find('data-name="WebPartZone"', max(s, 0)), html.find('id="contact_box', max(s, 0))) if x > 0]
    e = min(ends) if ends else -1
    frag = html[max(s, 0):e if e > 0 else len(html)]
    frag = re.sub(r'href="([^"]*)"', lambda m: 'href="' + unescape(m.group(1)).replace("&", "&amp;") + '"', frag)
    frag = re.sub(r'href="(/[^"]*)"', lambda m: f'href="{urljoin(base, m.group(1))}"', frag)
    frag = re.sub(r"href='(/[^']*)'", lambda m: f'href="{urljoin(base, m.group(1))}"', frag)
    title = (re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I) or [None, ""])[1]
    return f"<html><head><title>{title}</title></head><body>{frag}</body></html>"


def text_of(html: str, find_main: bool = True) -> tuple[str, str]:
    title = unescape(re.sub(r"\s+", " ", (re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I) or [None, ""])[1])).strip()
    start = 0
    for pat in (MAIN if find_main else []):
        m = re.search(pat, html, re.I)
        if m:
            start = m.start()
            break
    body = re.sub(DROP, " ", html[start:], flags=re.S | re.I)
    body = re.sub(FORM, " ", body, flags=re.S | re.I)
    body = re.sub(r'<div[^>]+class="[^"]*(printfooter|catlinks|mw-jump|toc|navbox|sidebar)[^"]*".*?</div>', " ", body,
                  flags=re.S | re.I)
    # links keep their address, so a record can quote an official link that is on the page
    body = re.sub(r'<a\b[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', lambda m: f"{m.group(2)} [{m.group(1)}]", body,
                  flags=re.S | re.I)
    body = re.sub(r"<(br|/p|/li|/h\d|/tr|/div|/dd|/dt)\b[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<li\b[^>]*>", "\n- ", body, flags=re.I)
    body = unescape(re.sub(r"<[^>]+>", " ", body))
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in body.split("\n")]
    out, blank = [], False
    for ln in lines:
        if not ln:
            if not blank and out:
                out.append("")
            blank = True
            continue
        out.append(ln)
        blank = False
    return title, "\n".join(out).strip()


def main() -> None:
    slug, url = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,80}", slug):
        sys.exit("slug: lowercase letters, digits and dashes")
    r = httpx.get(url, headers={"User-Agent": UA, "Accept-Language": "he,en;q=0.8"}, follow_redirects=True, timeout=30)
    if r.status_code != 200:
        sys.exit(f"HTTP {r.status_code} for {url}")
    netanya = "netanya.muni.il" in str(r.url)
    html = netanya_main(r.text, str(r.url)) if netanya else r.text
    title, text = text_of(html, find_main=not netanya)
    if "netanya.muni.il" in str(r.url) and len(text) < 400:
        # the page's content is in web parts after the zone marker: take the main placeholder up to the contact box
        s0 = max(r.text.find("PlaceHolderMain"), 0)
        e0 = r.text.find('id="contact_box', s0)
        frag = r.text[s0:e0 if e0 > 0 else len(r.text)]
        t2, text2 = text_of(netanya_main(f'<title>{title}</title><div class="breadcrumbs">{frag}', str(r.url)),
                            find_main=False)
        if len(text2) > len(text):
            text = text2
    if len(text) < 200:
        sys.exit(f"too little text ({len(text)} characters) at {url}")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    (OUT / f"{slug}.txt").write_text(f"{title}\n{str(r.url)}\nfetched: {stamp}\n\n{text}\n", encoding="utf-8")
    print(f"saved knowledge/official/{slug}.txt ({len(text)} characters): {title}")
    print("\n".join(text.split("\n")[:12]))


if __name__ == "__main__":
    main()
