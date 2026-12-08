# Installing KortexD Kiosk (AMIGO) on Windows

KortexD Kiosk is a regular Windows application: it is installed for every user of the computer, opens AMIGO full
screen, starts when someone signs in to Windows, and has an **AMIGO** icon on the desktop and in the Start menu.
No special Windows user, no automatic sign-in and no Windows lockdown are set up.

## Requirements

* Windows 10 (1809 or later) or Windows 11, 64-bit.
* Internet access to `https://amigo.kortexd.com` (and, once, to Microsoft for the WebView2 runtime if missing).
* Touch screen (tested target: ViewSonic TD2423, portrait 1080×1920 or landscape 1920×1080), microphone, speakers or
  headphones, optional camera.
* A Windows administrator account to install.

## Install

1. Portal → **Kiosks → New enrollment code** (one-time, expires; enter the name and location).
2. Download `https://amigo.kortexd.com/kiosk/download/setup.exe` and run it as Administrator (check its SHA-256 on
   the download page). Until the installer is signed with a code-signing certificate, SmartScreen shows "Windows
   protected your PC" → **More info → Run anyway**.
3. Enter the enrollment code. Setup:
   * registers the computer and stores its credential with DPAPI in `C:\ProgramData\KortexD\Kiosk\secure`
     (SYSTEM and Administrators only);
   * installs the Microsoft WebView2 runtime if missing (only a Microsoft-signed installer is run);
   * installs `C:\Program Files\KortexD\Kiosk`;
   * installs the **KortexD Kiosk Service** (configuration, heartbeat, signed automatic updates; restarts on failure);
   * makes AMIGO start at every sign-in, and creates the **AMIGO** shortcuts (desktop and Start menu);
   * opens AMIGO.

Unattended: `setup.exe /code=ABCD-EFGH-JKLM /quiet`.
Uninstall: Settings → Apps → KortexD Kiosk, or `"C:\Program Files\KortexD\Kiosk\bin\setup.exe" /uninstall`.

## Using it

* AMIGO opens full screen. Alt+Tab, the Windows key and the taskbar work as usual.
* **Close it** with Alt+F4 or the **x** key (not while typing in a text field). It stays closed until it is started
  again from the AMIGO icon or at the next sign-in. The exit key is set per computer in the portal (Kiosks → computer
  → Exit key; empty = none).
* If AMIGO crashes or stops responding, it is restarted automatically (with increasing delays if it keeps failing).
* **Administrator panel:** hold the top-left corner of the screen for 5 seconds and enter the PIN set in the portal:
  hardware tests (connectivity, touch, microphone, speakers, camera), orientation, version, update, rollback,
  maintenance screen, close AMIGO.
* **Central management:** portal → Kiosks (status, configuration, commands, logs, versions).

## Bluetooth headset (1.2.0 and later)

1. The computer needs Bluetooth: built in (Device Manager → Bluetooth) or a USB Bluetooth 5.x dongle.
2. Portal → Kiosks → the computer → **Bluetooth headset address (MAC)**: the headset's address (AA:BB:CC:DD:EE:FF;
   any case, with `:` `-` or nothing between). Untick **Use the headset's microphone** to keep the kiosk's own
   microphone (the headset then plays at full quality; with its microphone, Windows plays at phone-call quality).
3. Switch the headset on in **pairing mode** near the kiosk. The KortexD Kiosk Service pairs exactly that address
   (never any other device; a headset that asks for a PIN gets 0000) and turns on its audio. Or pair it once in
   Windows Bluetooth settings.
4. From then on the service reconnects it whenever it is on and in range (at start, after sleep, after it drops), and
   AMIGO's sound and microphone go to it while it is connected; when it is not, the kiosk's own devices are used.
5. The portal shows it under Application health → headset (connected / not connected / not paired, with a hint).

## Computers installed with an earlier version (1.0.x, kiosk mode)

Versions 1.0.0–1.0.2 created a restricted Windows user `kiosk` with automatic sign-in. Running the 1.1.0 setup (or
later) turns the automatic sign-in off and removes that user's restrictions. The `kiosk` account itself is kept;
`setup.exe /remove-kiosk-user` deletes it (with its profile).

## Windows Update and power

Keep Windows Update on; set active hours to the opening hours (Settings → Windows Update → Advanced → Active hours).
For a public station you may also turn off sleep in the power settings.
