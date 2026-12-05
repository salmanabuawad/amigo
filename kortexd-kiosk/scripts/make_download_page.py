"""The public download page (https://amigo.kortexd.com/kiosk/download), generated at release time from the signed
manifest: static HTML, no script, so it is served by nginx even when the AI PC is offline.

    python make_download_page.py <manifest.json> <out.html>
"""
import html
import json
import sys


def page(m: dict) -> str:
    s = m["files"]["setup"]
    size_mb = s["size"] / (1024 * 1024)
    e = html.escape
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>AMIGO for Windows — download</title>
<style>
  :root {{ --bg:#f4f6f9; --card:#fff; --ink:#1b2430; --muted:#5b6573; --accent:#115293; --line:#e1e6ee; }}
  @media (prefers-color-scheme: dark) {{ :root {{ --bg:#10161f; --card:#18212d; --ink:#e7edf5; --muted:#9aa7b7; --accent:#5aa2ea; --line:#283445; }} }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font:16px/1.55 "Segoe UI",system-ui,-apple-system,sans-serif; }}
  main {{ max-width:820px; margin:0 auto; padding:32px 16px 48px; }}
  h1 {{ font-size:28px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); margin:0 0 24px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:20px; margin-bottom:16px; }}
  .dl {{ display:inline-block; background:var(--accent); color:#fff; text-decoration:none; font-weight:600; font-size:18px;
         padding:14px 26px; border-radius:10px; }}
  .meta {{ color:var(--muted); font-size:14px; margin-top:12px; }}
  code {{ font-family:Consolas,ui-monospace,monospace; font-size:13px; word-break:break-all; }}
  ol {{ padding-inline-start:22px; }} li {{ margin:6px 0; }}
  .he {{ direction:rtl; text-align:right; }}
  h2 {{ font-size:19px; margin:0 0 8px; }}
</style>
</head>
<body>
<main>
  <h1>KortexD Kiosk</h1>
  <p class="sub">Windows kiosk application for municipal public-service stations (AMIGO Netanya).</p>
  <section class="card">
    <a class="dl" href="/kiosk/download/setup.exe" download>Download setup.exe</a>
    <div class="meta">Version {e(m["version"])} · released {e(m["released_at"][:10])} · {size_mb:.0f} MB · Windows 10 (1809+) / 11, 64-bit<br>
      SHA-256 <code>{e(s["sha256"])}</code></div>
  </section>
  <section class="card">
    <h2>Install</h2>
    <ol>
      <li>In the administration portal open <b>Kiosks → New enrollment code</b> and note the one-time code.</li>
      <li>On the kiosk computer, download <b>setup.exe</b> and run it as Administrator.</li>
      <li>Enter the enrollment code. Setup registers the computer, installs the WebView2 runtime if needed and the
          KortexD Kiosk service, and creates the <b>AMIGO</b> icon on the desktop and in the Start menu.</li>
      <li>AMIGO opens full screen, and again at every sign-in. Close it with Alt+F4 or the x key. It is managed from
          the portal (Kiosks); updates install automatically, signed and verified.</li>
    </ol>
    <p class="meta">setup.exe is not yet signed with a code-signing certificate, so Windows SmartScreen may warn
      ("More info → Run anyway"). Check the SHA-256 above before running it. Remove: Settings → Apps → KortexD Kiosk,
      or <code>setup.exe /uninstall</code>.</p>
  </section>
  <section class="card he" lang="he" dir="rtl">
    <h2>התקנה</h2>
    <ol>
      <li>בפורטל הניהול: <b>Kiosks ← New enrollment code</b> — קוד רישום חד־פעמי.</li>
      <li>במחשב העמדה: להוריד את <b>setup.exe</b> ולהריץ כמנהל מערכת.</li>
      <li>להזין את קוד הרישום. ההתקנה רושמת את המחשב ויוצרת סמל AMIGO בשולחן העבודה ובתפריט התחל.</li>
      <li>AMIGO נפתח במסך מלא, וגם בכל כניסה ל-Windows. סוגרים ב-Alt+F4 או במקש x. ניהול מהפורטל; עדכונים חתומים מותקנים אוטומטית.</li>
    </ol>
  </section>
</main>
</body>
</html>
"""


if __name__ == "__main__":
    manifest = json.load(open(sys.argv[1], encoding="utf-8"))
    open(sys.argv[2], "w", encoding="utf-8").write(page(manifest))
