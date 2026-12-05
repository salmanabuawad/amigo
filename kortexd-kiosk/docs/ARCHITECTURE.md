# KortexD Kiosk — architecture

```
amigo.kortexd.com (nginx, app server)                      AI PC (AMIGO node, FastAPI + PostgreSQL)
  /kiosk/download            static page  ─┐                 /api/kiosk/register    one-time enrollment code → device credential
  /kiosk/download/setup.exe  installer     │ files in        /api/kiosk/config      configuration + signed release manifest
  /kiosk/releases/<v>/…      packages     ─┘ /var/www/        /api/kiosk/heartbeat   status, versions, hardware, health
                                             kortexd-kiosk    /api/kiosk/commands    allowlisted commands (+ /{id}/result)
  /api/kiosk/*  ──────────── proxied through the tunnel ───▶  /api/kiosk/logs       operational events (no visitor content)
  /admin  (portal → Kiosks)                                    /api/kiosk/version     public: latest version
                                                               /api/admin/kiosks…     Kiosk Management (RBAC, audited)

Kiosk computer (Windows 10/11 x64)
  KortexDKioskService (SYSTEM) ── KortexD.Kiosk.Agent.exe -service
     config → ProgramData\KortexD\Kiosk\state\config.json (read by the app)
     signed updates → Program Files\KortexD\Kiosk\versions\<v>, state\active.json
     heartbeat / commands / logs ↔ server; control file → the application
     watchdog: restarts the launcher task when AMIGO stopped without being closed by the user
  user session ── KortexD.Kiosk.Agent.exe -launcher  (sign-in task for every user, AMIGO desktop / Start menu icon)
     starts versions\<active>\KortexD.Kiosk.exe; restarts it after a crash (backoff 2 s → 5 min), kills a hung one;
     ends when the user closes AMIGO (Alt+F4, exit key) — the service does not reopen a closed AMIGO
  KortexD.Kiosk.exe (WPF + WebView2) ── https://amigo.kortexd.com/
     writes runtime\app-status.json every 3 s; reads runtime\control.json
```

## States

`STARTING → CONNECTING → IDLE ⇄ USER_DETECTED → ACTIVE_SESSION → SESSION_RESET → CONNECTING …`, plus `OFFLINE`
(server unreachable: multilingual "service unavailable" screen, reconnect with backoff 5 s → 60 s), `UPDATING`,
`MAINTENANCE` (maintenance, disabled, outside operating hours), `ERROR`. Allowed transitions: `StateRules` (an active
session always ends with a reset; never updating during a session).

## A visitor session

* Activity = touch / key in the page (bridge script) or sound playing (`IsDocumentPlayingAudio`).
* Presence (optional): the page reports it (`window.kortexdKiosk.presence(true)`), from its own local motion check.
* Reset after `inactivity_seconds` without touch or sound, at the end of operating hours, on the `reset_session`
  command, or when the page reports its session ended: the page gets `kortexd:session.reset`, then
  `about:blank` (stops microphone capture and audio), then **all browsing data is cleared** (cookies, local/session
  storage, IndexedDB, cache, history), then the start URL loads again — the next visitor starts with nothing from the
  previous one, and the language is reset with it.

## Updates

1. The service reads the target version in its configuration (channel latest, or a pinned version).
2. The manifest must verify with the embedded release public key (ECDSA P-256 / SHA-256); otherwise nothing is
   downloaded.
3. `package.zip` is downloaded to `ProgramData\…\staging` (size capped by the manifest), its SHA-256 compared with
   the signed one, extracted with zip-slip protection to `versions\<v>.staging` and renamed into place.
4. Activation only when no visitor session is active and (in the update window, or forced, or a rollback, or staged
   for 24 h). The application restarts into the new version.
5. Health check: the new version must report `webview=ok` and a loaded page within 3 minutes; otherwise the last
   good version returns and the failed version is never retried automatically.
6. Without the server, the last good version keeps running on the cached configuration.

## Generic

Nothing in the kiosk is AMIGO-specific: the site, allowed origins, name, location and all behaviour come from the
server configuration. Another municipal project = another application URL on an approved origin.
