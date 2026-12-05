# Windows installation and lockdown guide

## Requirements

* Windows 10 (1809 or later) or Windows 11, 64-bit. Pro, Enterprise, Education or IoT Enterprise recommended.
* Internet access to `https://amigo.kortexd.com` (and, once, to Microsoft for the WebView2 runtime if missing).
* Touch screen (tested target: ViewSonic TD2423, 1920×1080, used in portrait 1080×1920 or landscape), microphone,
  speakers or headphones, optional camera.
* A local Administrator account for installation and maintenance.

## Install

1. Portal → **Kiosks → New enrollment code** (one-time, expires; enter name and location).
2. On the kiosk computer, signed in as an Administrator: download `https://amigo.kortexd.com/kiosk/download/setup.exe`
   and run it (check its SHA-256 on the download page). Until the installer is signed with a code-signing
   certificate, SmartScreen shows "Windows protected your PC" → **More info → Run anyway**.
3. Enter the enrollment code. Setup:
   * registers the kiosk and stores its credential with DPAPI in `C:\ProgramData\KortexD\Kiosk\secure` (SYSTEM and
     Administrators only);
   * installs the Microsoft WebView2 runtime if missing (the downloaded installer runs only if Microsoft-signed);
   * installs `C:\Program Files\KortexD\Kiosk` (versions, agent, scripts, docs);
   * creates the restricted local user **kiosk** (standard user). Setup asks for its password: type the one you want
     (to sign in as `kiosk` for maintenance), or press Enter for a random one nobody knows. Automatic sign-in stores it
     as the LSA secret, never in the registry. Change it later with
     `"C:\Program Files\KortexD\Kiosk\bin\setup.exe" /set-kiosk-password` (as Administrator) — this updates the
     account and the automatic sign-in together; changing it with `net user` alone would break automatic sign-in;
   * installs the **KortexD Kiosk Service** (automatic, restarts on failure) and the **KortexD Kiosk Launcher**
     scheduled task (at the kiosk user's sign-in, restarted if it stops);
   * applies the lockdown below.
4. Restart Windows.

Unattended: `setup.exe /code=ABCD-EFGH-JKLM /quiet` (also `/kiosk-password=…`, `/user=name`, `/no-user`, `/lockdown=auto|shelllauncher|usershell|apponly|none`, `/server=https://…`).
Uninstall: Settings → Apps → KortexD Kiosk, or `"C:\Program Files\KortexD\Kiosk\bin\setup.exe" /uninstall [/remove-user]`.

## Lockdown by Windows edition (`scripts\Set-KioskLockdown.ps1`)

| Edition | Mode | What the kiosk user gets |
|---|---|---|
| Enterprise, Education, IoT Enterprise | `shelllauncher` | Windows Shell Launcher: the kiosk launcher **is** the shell (no Explorer, taskbar, Start or desktop); Windows restarts it if it exits. The first run enables the feature; run the script again after a restart. |
| Pro, Home | `usershell` | the kiosk user's own Winlogon `Shell` = the kiosk launcher (no Explorer, taskbar, Start or desktop for that user only). |
| any | `apponly` | Explorer stays; the policies below + the application's full-screen, topmost window, hidden taskbar and keyboard filter. Not a lockdown on its own. |

Policies for the kiosk user (its registry hive only): no Task Manager, no lock / change password / sign-out on
Ctrl+Alt+Del, no Run dialog, Control Panel, command prompt or registry editor, no Windows-key shortcuts, no context
menus, no notifications, no Sticky Keys shortcut; touch keyboard on text fields. Machine: no edge swipes, no lock
screen, no fast user switching, the display and the computer never sleep. Nothing else is changed: Defender, the
firewall, UAC and Windows Update stay on.

What an application cannot do (and this product does not claim): block Ctrl+Alt+Del (Windows design) — with the
options above removed it only offers "Cancel"; prevent someone with physical access to the power button or USB ports
from restarting or attaching devices — use the kiosk enclosure, BIOS/UEFI password, boot order lock and BitLocker.

## Administrator access

* **On the kiosk screen:** hold the top-left corner for 5 seconds → PIN (set per kiosk in the portal, 6–12 digits;
  5 wrong PINs lock it for 5 minutes). Tests (connectivity, touch, microphone, speakers, camera), orientation,
  version, force update, rollback, restart, maintenance, and **Exit to Windows desktop** (the kiosk user's desktop for
  30 minutes; the launcher pauses).
* **Exit key:** pressing **x** on a keyboard (not while typing in a text field) stops the kiosk and shows the Windows
  desktop until Windows restarts. The key is set per kiosk in the portal (Kiosks → kiosk → Exit key); clear it for
  kiosks where visitors can reach a keyboard.
* **Windows administrator:** restart Windows and hold **Shift** while the automatic sign-in starts → sign in as the
  Administrator. Or remotely through your normal management tools.
* **Centrally:** portal → Kiosks (configuration, commands, logs, versions).

## Windows Update and maintenance

Keep Windows Update on; set active hours to the opening hours (Settings → Windows Update → Advanced → Active hours)
so restarts happen at night. The kiosk restarts by itself after a Windows restart.
