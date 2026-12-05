<#
.SYNOPSIS
  Windows lockdown for the KortexD Kiosk user (run as Administrator; the installer runs it).

.DESCRIPTION
  Applies OS-level restrictions to ONE restricted local user (the kiosk user). Administrators are not affected and no
  Windows security feature (Defender, firewall, UAC, updates) is disabled.

  Modes
    auto           Shell Launcher on Enterprise / Education / IoT Enterprise, the per-user shell otherwise.
    shelllauncher  Windows Shell Launcher (Enterprise / Education / IoT Enterprise): the kiosk launcher replaces Explorer
                   for the kiosk user only; Windows restarts it if it exits.
    usershell      Pro / Home: the kiosk user's own Winlogon "Shell" value is the kiosk launcher (no Explorer, no
                   taskbar, no desktop for that user).
    apponly        Explorer stays; only the policies below and the application's own full-screen mode.

  Policies for the kiosk user: no Task Manager, no lock / password change / sign-out from Ctrl+Alt+Del, no Run, no
  Control Panel, no command prompt or registry editor, no Windows-key shortcuts, no context menus, no notifications,
  touch keyboard on text fields, no Sticky Keys shortcut.
  Machine: no edge swipes, no lock screen, no fast user switching, the display and the PC never sleep.

  Ctrl+Alt+Del itself cannot be disabled by any application or policy (by Windows design); with the options above
  removed it only offers "Cancel" to the kiosk user. Administrators sign in by restarting and holding Shift while the
  automatic sign-in runs (see docs\WINDOWS_LOCKDOWN.md).

.EXAMPLE
  .\Set-KioskLockdown.ps1 -KioskUser kiosk -Mode auto
  .\Set-KioskLockdown.ps1 -KioskUser kiosk -Remove
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string]$KioskUser,
  [ValidateSet('auto', 'shelllauncher', 'usershell', 'apponly')][string]$Mode = 'auto',
  [string]$Agent = "$env:ProgramFiles\KortexD\Kiosk\bin\KortexD.Kiosk.Agent.exe",
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw 'Run as Administrator.'
}

$sid = (New-Object Security.Principal.NTAccount($env:COMPUTERNAME, $KioskUser)).Translate([Security.Principal.SecurityIdentifier]).Value
$edition = (Get-CimInstance Win32_OperatingSystem).Caption
$shellCmd = "`"$Agent`" -launcher"
if ($Mode -eq 'auto') { $Mode = if ($edition -match 'Enterprise|Education|IoT') { 'shelllauncher' } else { 'usershell' } }
Write-Host "Kiosk user $KioskUser ($sid) on $edition - mode $Mode$(if ($Remove) { ' - REMOVE' })"

# ------------------------------------------------------------------------------------------------ the user's hive
$loaded = $false
$hive = "Registry::HKEY_USERS\$sid"
if (-not (Test-Path $hive)) {
  $profilePath = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$sid" -ErrorAction SilentlyContinue).ProfileImagePath
  if (-not $profilePath -or -not (Test-Path "$profilePath\NTUSER.DAT")) { throw "The profile of $KioskUser does not exist yet (sign in once, or run the installer)." }
  & reg.exe load "HKU\KortexDKiosk" "$profilePath\NTUSER.DAT" | Out-Null
  if ($LASTEXITCODE -ne 0) { throw 'Could not load the kiosk user registry hive.' }
  $hive = 'Registry::HKEY_USERS\KortexDKiosk'
  $loaded = $true
}

function Set-Values([string]$path, [hashtable]$values) {
  if ($Remove) {
    if (Test-Path $path) { foreach ($n in $values.Keys) { Remove-ItemProperty -Path $path -Name $n -ErrorAction SilentlyContinue } }
    return
  }
  if (-not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
  foreach ($n in $values.Keys) {
    $v = $values[$n]
    $type = if ($v -is [string]) { 'String' } else { 'DWord' }
    New-ItemProperty -Path $path -Name $n -Value $v -PropertyType $type -Force | Out-Null
  }
}

try {
  # ---------------------------------------------------------------------------------------------- per-user policies
  Set-Values "$hive\Software\Microsoft\Windows\CurrentVersion\Policies\System" @{
    DisableTaskMgr = 1; DisableLockWorkstation = 1; DisableChangePassword = 1; DisableRegistryTools = 1 }
  Set-Values "$hive\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer" @{
    NoWinKeys = 1; NoRun = 1; NoControlPanel = 1; NoViewContextMenu = 1; NoTrayContextMenu = 1; NoLogoff = 1;
    NoClose = 1; NoDesktop = 1; NoFileMenu = 1; NoSetTaskbar = 1 }
  Set-Values "$hive\Software\Policies\Microsoft\Windows\System" @{ DisableCMD = 1 }
  Set-Values "$hive\Software\Policies\Microsoft\Windows\Explorer" @{ DisableNotificationCenter = 1 }
  Set-Values "$hive\Software\Microsoft\Windows\CurrentVersion\PushNotifications" @{ ToastEnabled = 0 }
  Set-Values "$hive\Software\Microsoft\TabletTip\1.7" @{ EnableDesktopModeAutoInvoke = 1 }      # touch keyboard on text fields
  Set-Values "$hive\Control Panel\Accessibility\StickyKeys" @{ Flags = '506' }                   # no Shiftx5 shortcut

  # ---------------------------------------------------------------------------------------------- shell
  if ($Mode -eq 'usershell' -or $Remove) {
    Set-Values "$hive\Software\Microsoft\Windows NT\CurrentVersion\Winlogon" @{ Shell = $shellCmd }
  }
  if ($Mode -eq 'shelllauncher' -or ($Remove -and $edition -match 'Enterprise|Education|IoT')) {
    $feature = Get-WindowsOptionalFeature -Online -FeatureName Client-EmbeddedShellLauncher -ErrorAction SilentlyContinue
    if (-not $Remove -and $feature -and $feature.State -ne 'Enabled') {
      Enable-WindowsOptionalFeature -Online -FeatureName Client-EmbeddedShellLauncher -All -NoRestart | Out-Null
      Write-Warning 'Shell Launcher was just enabled: run this script again after a restart to assign the kiosk shell.'
    } elseif ($feature) {
      $wesl = [wmiclass]'\\localhost\root\standardcimv2\embedded:WESL_UserSetting'
      if ($Remove) {
        try { $wesl.RemoveCustomShell($sid) | Out-Null } catch { }
      } else {
        try { $wesl.RemoveCustomShell($sid) | Out-Null } catch { }
        $wesl.SetCustomShell($sid, $shellCmd, $null, $null, 0) | Out-Null     # 0 = restart the shell when it exits
        $wesl.SetEnabled($true) | Out-Null
      }
    } else {
      Write-Warning "Shell Launcher is not available on $edition; use -Mode usershell."
    }
  }

  # ---------------------------------------------------------------------------------------------- machine
  Set-Values 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\EdgeUI' @{ AllowEdgeSwipe = 0 }
  Set-Values 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Personalization' @{ NoLockScreen = 1 }
  Set-Values 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' @{ HideFastUserSwitching = 1 }
  if (-not $Remove) {
    foreach ($s in 'monitor-timeout-ac', 'standby-timeout-ac', 'hibernate-timeout-ac', 'disk-timeout-ac') { & powercfg.exe /change $s 0 }
    & powercfg.exe /hibernate off
  }
  Write-Host 'Done. Restart Windows to apply.'
}
finally {
  if ($loaded) {
    [gc]::Collect(); Start-Sleep -Milliseconds 500
    & reg.exe unload 'HKU\KortexDKiosk' | Out-Null
  }
}
