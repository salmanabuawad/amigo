"""Text and structured-data extraction: HTML, PDF, Word, Excel, CSV, TXT, JSON."""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field

from lxml import html as lhtml

from .security import injection


class ExtractionError(ValueError):
    pass


@dataclass
class Extracted:
    title: str
    text: str
    tables: list[dict] = field(default_factory=list)  # [{name, columns, rows}]
    links: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    hidden_findings: list[dict] = field(default_factory=list)


def _norm(text: str) -> str:
    text = injection.sanitize(text)
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def _table_text(t: dict) -> str:
    lines = [f"[{t['name']}]"] if t.get("name") else []
    for row in t["rows"]:
        lines.append(" | ".join(f"{c}: {v}" for c, v in zip(t["columns"], row) if str(v).strip()))
    return "\n".join(lines)


def from_html(raw: str, url: str = "") -> Extracted:
    hidden = injection.hidden_html_text(raw)
    try:
        doc = lhtml.fromstring(raw)
    except Exception as e:  # noqa: BLE001
        raise ExtractionError(f"unparseable HTML: {e}") from e
    if url:
        doc.make_links_absolute(url, resolve_base_href=True)
    links = [h for h in doc.xpath("//a/@href") if isinstance(h, str)]
    title = (doc.findtext(".//title") or "").strip()
    h1 = doc.xpath("string(//h1)").strip()
    # Pick the content region first, then drop boilerplate inside it only: on malformed pages (unclosed menu tags,
    # e.g. netanya.muni.il) the parser nests the whole content inside <header>, and dropping headers first loses it.
    main = (doc.xpath("//main") or doc.xpath("//*[@role='main']")
            # SharePoint (municipal / government sites), MediaWiki (Kol Zchut), common CMS content regions
            or doc.xpath("//*[@id='DeltaPlaceHolderMain']") or doc.xpath("//*[contains(@id,'PlaceHolderMain')]")
            or doc.xpath("//*[@id='mw-content-text']") or doc.xpath("//article") or doc.xpath("//*[@id='content']")
            or doc.xpath("//body") or [doc])
    root = main[0]
    for bad in root.xpath(".//script|.//style|.//noscript|.//template|.//svg|.//nav|.//header|.//footer|.//aside|"
                          ".//input|.//select|.//textarea|.//button|.//*[@hidden]|.//*[@aria-hidden='true']|"
                          ".//*[contains(translate(@style,' ',''),'display:none')]"):
        if bad.getparent() is not None:
            bad.drop_tree()
    tables = []
    for i, t in enumerate(root.xpath(".//table")):
        rows = [[c.text_content().strip() for c in tr.xpath("./th|./td")] for tr in t.xpath(".//tr")]
        rows = [r for r in rows if any(r)]
        if len(rows) >= 2:
            tables.append({"name": f"table {i + 1}", "columns": rows[0], "rows": rows[1:]})
    for block in root.xpath(".//p|.//div|.//li|.//h1|.//h2|.//h3|.//h4|.//tr|.//br"):
        block.tail = ("\n" + block.tail) if block.tail else "\n"
    text = _norm(root.text_content())
    lang = (doc.xpath("string(/html/@lang)") or "").split("-")[0].lower() or None
    return Extracted(title=h1 or title, text=text, tables=tables, links=links,
                     meta={"html_lang": lang, "mime": "text/html"}, hidden_findings=hidden)


_BIDI_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def _pdftotext(data: bytes) -> list[str] | None:
    """Pages via poppler's pdftotext, which keeps Hebrew/Arabic text and its numbers in logical order (pypdf often
    glues digits to the wrong words in right-to-left lines: "תוספת של18" instead of "תוספת של 3"). None when the tool
    is missing or fails; the caller falls back to pypdf. Runs on a private temp file with a timeout, no shell."""
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        try:
            r = subprocess.run([exe, "-enc", "UTF-8", "-q", f.name, "-"],
                               capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
    if r.returncode != 0 or not r.stdout:
        return None
    text = _BIDI_MARKS.sub(" ", r.stdout.decode("utf-8", "replace"))   # the marks separate numbers from words
    return [rtl_tidy(pg) for pg in text.split("\f")]


_HE = re.compile(r"[֐-׿]")
_PUNCT_BEFORE = re.compile(r"(?<=\S) ([,.;:!?])(?=[֐-׿\"״(])")     # "דיור ,תעסוקה" -> "דיור, תעסוקה"
_PREFIXED_NUMBER = re.compile(r"(?<![֐-׿])([הבלמו]) (\d[\d.,]*)-(?=\s|$)")   # mirrored "ה-7", "ב-2026", "ל-3"
_MIRRORED = re.compile(r"\)([^()\n]{1,200})\(")                   # ")שלוש נקודות(" -> "(שלוש נקודות)"


def rtl_tidy(text: str) -> str:
    """Right-to-left layout artifacts of pdftotext in Hebrew lines: punctuation on the wrong side of the space and
    mirrored parentheses. Lines without Hebrew are left as they are."""
    out = []
    for line in text.split("\n"):
        if _HE.search(line):
            line = re.sub(r"[ \t]{2,}", " ", line).strip()
            line = _PUNCT_BEFORE.sub(lambda m: m.group(1) + " ", line)
            line = re.sub(r" ([,.;:!?])(?=\s|$)", r"\1", line)              # "בחשבון ," -> "בחשבון,"
            line = _PREFIXED_NUMBER.sub(lambda m: f"{m.group(1)}-{m.group(2)}", line)   # "ה 7-" -> "ה-7"
            line = _MIRRORED.sub(lambda m: "(" + m.group(1) + ")", line)
            line = re.sub(r"(?<=[֐-׿]) (\d[\d.,]*): (?=[֐-׿])", r": \1 ", line)      # "הסיוע 6: חודשים" -> "הסיוע: 6 חודשים"
        out.append(line)
    return "\n".join(out)


def from_pdf(data: bytes) -> Extracted:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("encrypted PDF")
        pages = _pdftotext(data) or [p.extract_text() or "" for p in reader.pages]
    except ExtractionError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ExtractionError(f"PDF extraction failed: {e}") from e
    text = _norm("\n\n".join(pages))
    if len(text) < 20:
        raise ExtractionError("PDF has no text layer (scanned document; OCR is not enabled on this server)")
    title = ""
    try:
        title = (reader.metadata.title or "") if reader.metadata else ""
    except Exception:  # noqa: BLE001
        pass
    return Extracted(title=title.strip(), text=text, meta={"pages": len(pages), "mime": "application/pdf"})


def from_docx(data: bytes) -> Extracted:
    import docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as e:  # noqa: BLE001
        raise ExtractionError(f"Word extraction failed: {e}") from e
    paras = [p.text for p in d.paragraphs]
    tables = []
    for i, t in enumerate(d.tables):
        rows = [[c.text.strip() for c in r.cells] for r in t.rows]
        if len(rows) >= 2:
            tables.append({"name": f"table {i + 1}", "columns": rows[0], "rows": rows[1:]})
    text = _norm("\n".join(paras) + "\n\n" + "\n\n".join(_table_text(t) for t in tables))
    title = (d.core_properties.title or "").strip() or next((p.text for p in d.paragraphs if p.text.strip()), "")
    return Extracted(title=title[:300], text=text, tables=tables, meta={"mime": "docx", "paragraphs": len(paras)})


def from_xlsx(data: bytes) -> Extracted:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001
        raise ExtractionError(f"Excel extraction failed: {e}") from e
    tables = []
    for ws in wb.worksheets:
        rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c.strip() for c in r)]
        if len(rows) >= 2:
            tables.append({"name": ws.title, "columns": rows[0], "rows": rows[1:5000]})
    if not tables:
        raise ExtractionError("spreadsheet has no data")
    return Extracted(title="", text=_norm("\n\n".join(_table_text(t) for t in tables)), tables=tables,
                     meta={"mime": "xlsx", "sheets": len(tables)})


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1255", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def from_csv(data: bytes) -> Extracted:
    raw = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(raw[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [r for r in csv.reader(io.StringIO(raw), dialect) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ExtractionError("CSV has no data rows")
    t = {"name": "", "columns": rows[0], "rows": rows[1:20000]}
    return Extracted(title="", text=_norm(_table_text(t)), tables=[t], meta={"mime": "csv", "rows": len(rows) - 1})


def from_text(data: bytes) -> Extracted:
    text = _norm(_decode(data))
    if not text:
        raise ExtractionError("empty text file")
    first = text.splitlines()[0][:200]
    return Extracted(title=first, text=text, meta={"mime": "text/plain"})


def from_json(obj) -> Extracted:
    """JSON records (REST APIs / open data): flattened `key: value` lines plus a table when it is a list."""
    records = obj if isinstance(obj, list) else [obj]
    cols: list[str] = []
    for r in records[:2000]:
        if isinstance(r, dict):
            for k in r:
                if k not in cols:
                    cols.append(k)
    lines = []
    for r in records[:2000]:
        if isinstance(r, dict):
            lines.append("\n".join(f"{k}: {_scalar(v)}" for k, v in r.items() if _scalar(v)))
        else:
            lines.append(_scalar(r))
    tables = []
    if cols and all(isinstance(r, dict) for r in records):
        tables.append({"name": "records", "columns": cols, "rows": [[_scalar(r.get(c)) for c in cols] for r in records[:2000]]})
    return Extracted(title="", text=_norm("\n\n".join(lines)), tables=tables, meta={"mime": "application/json",
                                                                                 "records": len(records)})


def _scalar(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)[:2000]
    return str(v)


def by_filename(filename: str, data: bytes) -> Extracted:
    name = filename.lower()
    if name.endswith(".pdf"):
        ex = from_pdf(data)
    elif name.endswith(".docx"):
        ex = from_docx(data)
    elif name.endswith(".xlsx"):
        ex = from_xlsx(data)
    elif name.endswith(".csv"):
        ex = from_csv(data)
    elif name.endswith((".html", ".htm")):
        ex = from_html(_decode(data))
    elif name.endswith(".json"):
        try:
            ex = from_json(json.loads(_decode(data)))
        except json.JSONDecodeError as e:
            raise ExtractionError(f"invalid JSON: {e}") from e
    elif name.endswith((".txt", ".md")):
        ex = from_text(data)
    else:
        raise ExtractionError(f"unsupported file type: {filename}")
    if not ex.title:
        ex.title = re.sub(r"\.[a-z0-9]+$", "", filename.rsplit("/", 1)[-1])
    return ex


def by_content_type(content_type: str, data: bytes, url: str = "") -> Extracted:
    ct = content_type.lower()
    if "html" in ct or not ct:
        return from_html(_decode(data), url)
    if "pdf" in ct:
        return from_pdf(data)
    if "wordprocessingml" in ct:
        return from_docx(data)
    if "spreadsheetml" in ct:
        return from_xlsx(data)
    if "csv" in ct:
        return from_csv(data)
    if "json" in ct:
        return from_json(json.loads(_decode(data)))
    if ct.startswith("text/"):
        return from_text(data)
    raise ExtractionError(f"unsupported content type {content_type}")


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Paragraph-aware chunks of about `size` characters with `overlap` characters of context."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        while len(p) > size:  # very long paragraph: split at sentence/space boundaries
            cut = max(p.rfind(". ", 0, size), p.rfind(" ", 0, size))
            cut = cut if cut > size // 2 else size
            pieces = p[:cut + 1].strip()
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(pieces)
            p = p[max(0, cut + 1 - overlap):].strip()
        if len(cur) + len(p) + 2 <= size:
            cur = f"{cur}\n\n{p}" if cur else p
        else:
            if cur:
                chunks.append(cur)
            tail = cur[-overlap:] if cur and overlap else ""
            cur = f"{tail}\n\n{p}".strip() if tail else p
    if cur:
        chunks.append(cur)
    return chunks


# ------------------------------------------------------------------------------------------- site boilerplate
# Menus, share buttons, page widgets and contact-form fields that the content regions of the olim sources still carry
# (netanya.muni.il SharePoint pages, kolzchut.org.il, btl.gov.il). Left in, they fill the model's prompt and make it
# repeat things like "call 106" that have nothing to do with the question.
_BOILER_LINES = {
    "פניה למוקד 106", "שירותים ותשלומים", "בינה-תניה צאט", "הדפס", "שלח לחבר", "שתף", "תאריך", "תוכן עניינים",
    "Getting your Trinity Audio player ready...", "חזרה לראש הדף", ">חזרה לראש הדף", "פרטי התקשרות", "יצירת קשר",
    "הערותהזמן תור", "האם העמוד סייע לכם?", "יש לכם הצעות לעדכון?", "הציעו שינוי", "עזרו לנו להמשיך לסייע לכם",
    "לתמיכהעיגול לטובה", "יכול לעניין אותך גם...", "קבצים מצורפים", "צרפו קבצים (עד 3)", "בחר נושא פניה", "טלפון נוסף",
    "לאנשי קשר", "תוים.", "נשארו",
}
_BOILER_RE = re.compile(
    r"\{\{|^בחרו בכל זכות כאתר מועדף|^תקציר מידע שנערך על בסיס מקור ציבורי|^עודכן לאחרונה ב|^אוחזר מתוך|^\*\S.{0,20}$|^מקסימום \d+ תוים|"
    r"^אני מאשר כי כל הפרטים|שדה חובה$|^\d{1,2}/\d{1,2}/\d{4}$|^\d{1,4}$|oldid=\d+")


def strip_boilerplate(text: str) -> str:
    out = []
    for line in text.split("\n"):
        t = line.strip()
        if t in _BOILER_LINES or (t and _BOILER_RE.search(t)):
            continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
