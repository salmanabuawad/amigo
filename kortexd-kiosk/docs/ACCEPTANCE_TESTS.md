# Acceptance tests — status (2026-12-05, release 1.0.0)

Legend: **Verified** = run and passed; **Automated** = covered by automated tests that passed; **Built, pending
Windows** = implemented and compiled, but needs a Windows computer / the touchscreen to run (no Windows machine or
touchscreen was available to the build machine, which is Linux).

## Verified / automated

| Test | Result | Evidence |
|---|---|---|
| Server: enrollment (one-time, expiry, rate limit), device auth, config, heartbeat, commands allowlist + once-only delivery, logs privacy, signed releases, rollback by withdrawal, RBAC, admin PIN as hash, decommission | **Automated: 11/11** | `tests/test_kiosk.py` (AMIGO repo); full AMIGO suite 149 passed |
| Kiosk core: manifest signatures (incl. signed by the Python release signer and the real 1.0.0 release with the embedded key), tampered / unsigned / foreign-key rejection, zip-slip, health check → rollback, bad version never retried, cleanup, URL allowlist, PIN lockout, backoff, state rules, log privacy, operating hours, update window, HTTPS-only client | **Automated: 27/27** | `kortexd-kiosk/tests` (`dotnet test`) |
| Public HTTPS distribution | **Verified** | `/kiosk/download` 200; `setup.exe` downloads, SHA-256 matches the published one; `/api/kiosk/version` → 1.0.0 |
| Multiple kiosk registration, wrong code (403), reused code (403), wrong secret (401), config with signed manifest verifying with the embedded public key, package size + SHA-256 from `/kiosk/releases/1.0.0/`, heartbeat → online/IDLE, command delivered and acknowledged, logs with a visitor-text field (dropped by the server), decommission → 401 | **Verified** over public HTTPS | end-to-end run against https://amigo.kortexd.com |
| Rejection of unsigned updates / unauthorized remote commands | **Automated** (both sides) | tests above |
| Build: application, agent, installer for win-x64, self-contained | **Verified** | `scripts/build.sh` (setup.exe 137 MB PE32+ x64, package.zip 67 MB) |
| Existing AMIGO web application regression | **Verified** (unit) | 149 Python tests pass; the AMIGO site, portal and APIs unchanged except the new Kiosks module |

## Built, pending a Windows computer and the ViewSonic TD2423

| Test | Procedure |
|---|---|
| Clean installation | Fresh Windows 11 Pro: run `setup.exe`, enter a code, restart → signs in as `kiosk`, AMIGO full screen. Portal → Kiosks shows it online. |
| Automatic startup | Restart Windows; the kiosk returns without a touch. |
| Full screen, no taskbar / title bar / browser controls | Visual; try Win key, Alt+Tab, Alt+F4, right-click, F12, Ctrl+P, edge swipes → nothing happens. |
| Portrait and landscape | Portal: orientation portrait / landscape → the screen rotates within a minute; AMIGO layout adapts (the AMIGO site's kiosk-portrait 1080×1920 layout was verified earlier with Playwright). |
| Touch, multi-touch, touch keyboard | Admin mode → Test touchscreen (multi-point drawing); tap a text field → the touch keyboard opens. |
| Microphone, speakers, camera | Admin mode → hardware tests; then a spoken AMIGO question in Hebrew and Russian. |
| Camera permission only for AMIGO | Admin can't navigate elsewhere; any other origin is blocked before loading. |
| Hebrew RTL | AMIGO in Hebrew; status screens (unplug the network) show Hebrew right-to-left. |
| Unauthorized exit prevention | As a visitor try every key combination and gesture; Ctrl+Alt+Del shows only Cancel (Shell Launcher / user shell mode). |
| Administrator access | 5-second corner hold → PIN; wrong PIN ×5 → locked 5 min; exit to desktop → back after 30 min or restart. |
| Session privacy and reset | Ask a question, wait the inactivity time → welcome screen, language reset, no previous conversation (storage cleared). |
| Network loss and recovery | Unplug the network → multilingual "service unavailable"; plug back → AMIGO returns by itself. |
| Crash recovery | Task Manager is disabled for the kiosk user: from an admin session `taskkill /im KortexD.Kiosk.exe /f` → the launcher restarts it; repeat quickly → backoff grows (logs). |
| Remote configuration | Change volume, inactivity time, URL, operating hours in the portal → applied within a minute. |
| Automatic update | Publish 1.0.1 → staged, installed between visitors, health-checked; portal shows 1.0.1. |
| Failed update rollback | Publish a build whose application exits at start → after 3 minutes the kiosk returns to 1.0.0 and reports it; the bad version is not retried. |
