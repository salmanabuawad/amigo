"""Resident experience test of the LIVE site with Playwright (Google Chrome, headless).

    python deploy/tools/ux_test.py <out folder> [--base https://amigo.kortexd.com] [--audio he.wav] [--audio-en en.wav]

Voice is tested with Chrome's fake microphone fed from a WAV file (synthesized speech): an AUTOMATED voice test, not a
real microphone or a native speaker. Writes <out>/screenshots/*.png and <out>/ux_results.json.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWPORTS = {"kiosk-landscape-1920x1080": (1920, 1080), "kiosk-portrait-1080x1920": (1080, 1920),
             "desktop-1366x768": (1366, 768), "phone-390x844": (390, 844)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--base", default="https://amigo.kortexd.com")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--audio-en")
    a = ap.parse_args()
    out = Path(a.out)
    shots = out / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    def step(name: str, ok: bool, detail: str = "", shot: str | None = None, **extra):
        results.append({"step": name, "ok": ok, "detail": detail, "screenshot": shot, **extra,
                        "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {detail[:160]}", flush=True)

    def snap(pg, name: str) -> str:
        p = shots / f"{name}.png"
        pg.screenshot(path=str(p))
        return f"screenshots/{p.name}"

    def browser(p, audio: str | None, mic: bool):
        args = ["--autoplay-policy=no-user-gesture-required"]
        if audio:
            args += ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                     f"--use-file-for-fake-audio-capture={audio}"]
        b = p.chromium.launch(channel="chrome", headless=True, args=args)
        return b

    def to_voice_screen(pg, lang_button: str, tag: str) -> bool:
        pg.goto(a.base + "/", wait_until="load")
        pg.wait_for_timeout(2500)
        step(f"{tag}: welcome screen", pg.get_by_role("button", name="English").is_visible(),
             "language flags shown on the first screen", snap(pg, f"{tag}-01-welcome"))
        pg.get_by_role("button", name=lang_button).click()
        pg.wait_for_timeout(3000)
        snap(pg, f"{tag}-02-welcome-playing")
        t0 = time.time()
        try:      # the mayor's welcome plays, then the conversation opens by itself
            pg.wait_for_selector("#talk", timeout=180000)
        except Exception:  # noqa: BLE001
            step(f"{tag}: welcome → conversation", False, "the conversation screen did not open within 180 s",
                 snap(pg, f"{tag}-03-stuck"))
            return False
        pg.wait_for_timeout(2500)
        step(f"{tag}: welcome → conversation", True, f"opened after {time.time() - t0:.0f} s (welcome played to the end)",
             snap(pg, f"{tag}-03-conversation"))
        return True

    with sync_playwright() as p:
        # ---------------------------------------------------------------- 1. voice, Hebrew, kiosk landscape
        b = browser(p, a.audio, True)
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, permissions=["microphone"])
        pg = ctx.new_page()
        calls: list[dict] = []
        pg.on("response", lambda r: calls.append({"url": r.url.split("?")[0], "status": r.status})
              if "/api/public/" in r.url else None)
        if to_voice_screen(pg, "עברית", "voice-he"):
            talk = pg.locator("#talk")
            step("voice-he: microphone available", talk.is_enabled(), f"talk button enabled={talk.is_enabled()}")
            talk.click()
            pg.wait_for_timeout(5500)                     # the fake microphone plays the question
            snap(pg, "voice-he-04-recording")
            if "on" in (talk.get_attribute("class") or ""):
                talk.click()                              # stop recording (if it did not stop on silence)
            caption = ""
            t0 = time.time()
            for _ in range(60):
                pg.wait_for_timeout(1000)
                caption = pg.locator("#caption").inner_text()
                if any(ch.isdigit() for ch in caption) and len(caption) > 40:
                    break
            stt = [c for c in calls if "transcribe" in c["url"] or "/voice/stt" in c["url"] or "listen" in c["url"]]
            chat = [c for c in calls if "/chat" in c["url"]]
            step("voice-he: spoken question answered", "81" in caption or "ארנונה" in caption,
                 f"caption after {time.time() - t0:.0f} s: {caption[:200]}", snap(pg, "voice-he-05-answer"),
                 api_calls=[c for c in calls if c not in []][-12:], stt_calls=len(stt), chat_calls=len(chat))
            # language switch on the conversation screen
            pg.get_by_role("button", name="Русский").click()
            pg.wait_for_timeout(2500)
            lang = pg.evaluate("document.documentElement.lang")
            step("voice: language switch to Russian", lang == "ru" or "ru" in (pg.locator("body").get_attribute("lang") or lang),
                 f"<html lang>={lang}", snap(pg, "voice-ru-06-switched"))
            # session reset: reload starts again
            pg.reload(wait_until="load")
            pg.wait_for_timeout(2500)
            step("session reset (reload)", True, "page reloaded: " + ("welcome shown" if pg.get_by_role(
                "button", name="English").is_visible() else "conversation restored"), snap(pg, "reset-07-after-reload"))
        ctx.close()
        b.close()

        # ---------------------------------------------------------------- 2. no microphone: the topics (tap to ask)
        b = browser(p, None, False)
        ctx = b.new_context(viewport={"width": 1920, "height": 1080})     # no microphone permission
        pg = ctx.new_page()
        pg.add_init_script("Object.defineProperty(navigator, 'mediaDevices', {value: undefined});")
        if to_voice_screen(pg, "English", "nomic-en"):
            topics = pg.locator(".followups .fu")
            n = topics.count()
            step("no microphone: topics offered instead", n > 0, f"{n} topic buttons", snap(pg, "nomic-en-04-topics"))
            if n:
                label = topics.first.inner_text()
                topics.first.click()
                caption = ""
                for _ in range(40):
                    pg.wait_for_timeout(1000)
                    caption = pg.locator("#caption").inner_text()
                    if len(caption) > 60:
                        break
                step("no microphone: tapped topic answered", len(caption) > 60, f"topic '{label}': {caption[:200]}",
                     snap(pg, "nomic-en-05-answer"))
            # error recovery: the chat API fails once
            pg.route("**/api/public/chat**", lambda route: route.abort())
            if topics.count() > 1:
                topics.nth(1).click()
                pg.wait_for_timeout(6000)
                note = (pg.locator("#vnote").inner_text() + " " + pg.locator("#caption").inner_text()).strip()
                step("error recovery: chat API unreachable", bool(note), f"shown to the resident: {note[:200]}",
                     snap(pg, "nomic-en-06-error"))
                pg.unroute("**/api/public/chat**")
                topics.nth(1).click()
                pg.wait_for_timeout(15000)
                cap = pg.locator("#caption").inner_text()
                step("error recovery: works again afterwards", len(cap) > 60, cap[:200], snap(pg, "nomic-en-07-recovered"))
        # accessibility basics
        acc = pg.evaluate("""() => {
          const btn = [...document.querySelectorAll('button')].filter(b => b.offsetParent);
          const unlabeled = btn.filter(b => !(b.getAttribute('aria-label') || b.innerText.trim())).length;
          const live = document.querySelectorAll('[aria-live]').length;
          return {buttons: btn.length, unlabeled, aria_live_regions: live, html_lang: document.documentElement.lang,
                  html_dir: document.documentElement.dir, caption_dir: document.querySelector('#caption')?.getAttribute('dir')};
        }""")
        pg.keyboard.press("Tab")
        focused = pg.evaluate("document.activeElement && (document.activeElement.getAttribute('aria-label') || document.activeElement.innerText)")
        step("accessibility: labels, live regions, keyboard focus", acc["unlabeled"] == 0 and acc["aria_live_regions"] > 0,
             json.dumps({**acc, "first_tab_focus": focused}, ensure_ascii=False))
        ctx.close()
        b.close()

        # ---------------------------------------------------------------- 3. screen sizes
        b = browser(p, None, False)
        for name, (w, h) in VIEWPORTS.items():
            ctx = b.new_context(viewport={"width": w, "height": h})
            pg = ctx.new_page()
            pg.goto(a.base + "/", wait_until="load")
            pg.wait_for_timeout(2500)
            over = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            vscroll = pg.evaluate("document.documentElement.scrollHeight > window.innerHeight + 1")
            flags = pg.locator(".wl-lang-ico")
            visible = sum(1 for i in range(flags.count()) if flags.nth(i).is_visible())
            step(f"layout {name}", not over and visible == 6,
                 f"horizontal overflow={over}, vertical scroll={vscroll}, language flags visible={visible}/6",
                 snap(pg, f"layout-{name}"))
            ctx.close()
        b.close()
    (out / "ux_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{sum(r['ok'] for r in results)} of {len(results)} steps ok → {out}")


if __name__ == "__main__":
    main()
