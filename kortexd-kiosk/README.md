# KortexD Kiosk

A regular Windows application for municipal public-service stations, first used for AMIGO Netanya. It shows one
approved website full screen (WebView2), starts at sign-in and from its AMIGO desktop icon, is enrolled and managed
centrally, updates itself with signed packages, and recovers from crashes. No special Windows user or lockdown. All AI
processing stays on the AMIGO server; the computer needs no GPU.

**Install a kiosk:** open <https://amigo.kortexd.com/kiosk/download>, create an enrollment code in the portal
(Kiosks → New enrollment code), run `setup.exe` as Administrator on the computer, enter the code. AMIGO opens, and has a desktop icon.

## Components

| Folder | What | Runs as |
|---|---|---|
| `desktop/KortexD.Kiosk` | WPF + WebView2 application: full screen, allowlisted site, permissions, session reset, status screens, hidden admin mode | the signed-in user |
| `launcher/KortexD.Kiosk.Launcher` | starts the active version, restarts it after crashes / hangs / memory growth (exponential backoff); ends when the user closes AMIGO | the signed-in user (sign-in task, AMIGO icon) |
| `watchdog/KortexD.Kiosk.Agent` | `KortexD.Kiosk.Agent.exe`: `-service` = Windows service (config, heartbeat, commands, logs, updates, launcher watchdog); `-launcher` = the launcher above | SYSTEM / the signed-in user |
| `updater/KortexD.Kiosk.Updater` | signed-manifest check, download, SHA-256, staging, activation, health check, rollback | (library of the service) |
| `installer/KortexD.Kiosk.Setup` | `setup.exe`: enrollment, WebView2 runtime, files, ACLs, service, start at sign-in, AMIGO shortcuts, uninstall | Administrator |
| `shared/KortexD.Kiosk.Core` | paths, models, server client, DPAPI secret store, URL allowlist, PIN verifier, logs, backoff, states | — |
| `server-api/` | pointer: the server side is `mks/kiosk.py` + `mks/api/routers/kiosk.py` (FastAPI, PostgreSQL) | AMIGO node |
| `admin-ui/` | pointer: Kiosk Management screens in `mks/admin_ui/static/app.js` (portal → Kiosks) | browser |
| `configuration/` | the release public key (built into every kiosk binary), example device files | — |
| `scripts/` | `build.sh`, `publish_release.sh`, `make_download_page.py` | — |
| `tests/` | xUnit tests (C#); server tests are `tests/test_kiosk.py` in the AMIGO repository | — |
| `docs/` | installation, architecture, security, acceptance tests | — |

## Build and release (on the AI PC, which holds the release signing key)

```bash
kortexd-kiosk/scripts/build.sh 1.0.1            # tests, application, agent, package.zip, setup.exe
kortexd-kiosk/scripts/publish_release.sh 1.0.1 stable "notes"
```

The .NET 10 SDK is in `~/.dotnet` (Windows targeting on Linux). Kiosks pick the new version up within a minute and
install it between visitors (preferably in the update window). Rollback: portal → Kiosks → Releases → Withdraw, or
pin a kiosk to an earlier version, or the `rollback` command.

See `docs/INSTALL.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/ACCEPTANCE_TESTS.md`.
