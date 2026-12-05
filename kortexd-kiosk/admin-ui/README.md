# Kiosk Management (administration portal)

Portal → **Kiosks** (`mks/admin_ui/static/app.js`, section "KortexD kiosks"): list with online status, state, version
and errors; per kiosk: status and hardware, commands (restart application, end session, reload configuration, update
now or scheduled, rollback, maintenance on/off, restart computer), assignment (name, municipality, location,
application URL, enabled, maintenance, local admin PIN), display and devices (orientation, volume, preferred
microphone / camera / speaker), sessions and hours (inactivity reset, presence detection, operating hours), software
updates (channel, pinned version, update window), operational logs; enrollment codes; releases (withdraw = rollback).
Permissions: `kiosks.read`, `kiosks.manage`, `kiosks.power`. Every action is in the audit log.
