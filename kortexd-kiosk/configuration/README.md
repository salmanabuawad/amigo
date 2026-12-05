# Configuration

* `release-signing-public.pem` — the release public key compiled into every kiosk binary (the private key is only
  on the release machine). Never replace it without a migration release signed by the old key.
* On a kiosk: `C:\ProgramData\KortexD\Kiosk\kiosk.json` (server URL + kiosk id, written by setup — example below),
  `secure\device.bin` (DPAPI), `state\config.json` (last configuration from the server), `state\active.json`
  (active / last good / previous version).
