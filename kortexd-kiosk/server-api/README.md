# Server API (in the AMIGO node)

The kiosk server side lives with the existing backend (FastAPI + PostgreSQL), reusing its authentication, roles,
audit log and deployment:

* `mks/kiosk.py` — tables (`kiosk_devices`, `kiosk_enrollments`, `kiosk_releases`, `kiosk_commands`, `kiosk_logs`;
  created by `mks migrate`, additive only), device credentials, configuration validation, release signing, log privacy.
* `mks/api/routers/kiosk.py` — `/api/kiosk/{version,register,config,heartbeat,commands,logs,releases/<v>/manifest}`
  and the administrators' `/api/admin/kiosks…`, `/api/admin/kiosk-enrollments…`, `/api/admin/kiosk-releases…`.
* `mks/cli.py` — `mks kiosk-keygen`, `mks kiosk-release`, `mks kiosk-enroll`.
* `deploy/server/amigo.kortexd.com.conf` — `/kiosk/download`, `/kiosk/download/setup.exe`, `/kiosk/releases/`.
* Tests: `tests/test_kiosk.py`.
