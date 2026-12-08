<#
.SYNOPSIS
  Make a Windows 10/11 PC start AMIGO by itself when it is switched on: automatic sign-in into a standard local
  account (AMIGO already starts at every sign-in), no sleep, Windows Update restarts outside opening hours.

.DESCRIPTION
  Run once on the kiosk PC after KortexD Kiosk is installed. Easiest: open
  https://amigo.kortexd.com/kiosk/download/AMIGO-AutoStart.cmd on the kiosk PC and run the downloaded file
  (it fetches this script and starts it as Administrator). Or, in PowerShell:

    powershell -ExecutionPolicy Bypass -File .\Enable-AmigoAutoStart.ps1                    # account "amigo", asks for its password
    powershell -ExecutionPolicy Bypass -File .\Enable-AmigoAutoStart.ps1 -User station1
    powershell -ExecutionPolicy Bypass -File .\Enable-AmigoAutoStart.ps1 -OpenHour 7 -CloseHour 20
    powershell -ExecutionPolicy Bypass -File .\Enable-AmigoAutoStart.ps1 -Disable           # turn automatic sign-in off again

  - Creates the account if it does not exist (standard user, not an administrator; password never expires).
  - Automatic sign-in: the password is stored as the encrypted LSA secret "DefaultPassword" (as Microsoft's Autologon
    tool does), never as plain text in the registry.
  - Turns off "Require Windows Hello sign-in for Microsoft accounts" (it blocks automatic sign-in).
  - Screen and sleep: never (on mains power); hibernation and Fast Startup off, so every power-on is a real boot.
  - Windows Update active hours = opening hours (no automatic restart then).
  Not possible from Windows: switching the PC on again after a power cut - set "Restore on AC power loss = Power On"
  in the BIOS/UEFI.

  Do not use the account name "kiosk": KortexD Kiosk setup removes automatic sign-in into "kiosk" (left from 1.0.x).
  Anyone who switches the PC on is signed in to this account: keep it a standard user with nothing private on it.
#>
[CmdletBinding()]
param(
    [string]$User = "amigo",
    [SecureString]$Password,
    [ValidateRange(0, 23)][int]$OpenHour = 8,
    [ValidateRange(0, 23)][int]$CloseHour = 18,
    [switch]$Disable
)
$ErrorActionPreference = "Stop"

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    # not elevated: start again as Administrator (Windows asks), in a window that stays open, with the same options
    if (-not $PSCommandPath) { Write-Host "Run this script in PowerShell opened as Administrator." -ForegroundColor Red; exit 1 }
    $argv = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-NoExit", "-File", "`"$PSCommandPath`"")
    foreach ($k in $PSBoundParameters.Keys) {
        $v = $PSBoundParameters[$k]
        if ($v -is [SecureString]) { continue }                       # a password is asked again in the new window
        if ($v -is [System.Management.Automation.SwitchParameter]) { if ($v) { $argv += "-$k" } }
        else { $argv += "-$k"; $argv += "`"$v`"" }
    }
    try { Start-Process powershell.exe -Verb RunAs -ArgumentList $argv }
    catch { Write-Host "Administrator permission is needed (answer Yes when Windows asks)." -ForegroundColor Red; exit 1 }
    exit 0
}

# --- LSA secret "DefaultPassword" (encrypted by Windows; read only by Winlogon) ---------------------------------
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class AmigoLsa {
    [StructLayout(LayoutKind.Sequential)] struct US { public ushort Length, MaximumLength; public IntPtr Buffer; }
    [StructLayout(LayoutKind.Sequential)] struct OA { public int Length; public IntPtr RootDirectory, ObjectName; public uint Attributes; public IntPtr SecurityDescriptor, SecurityQualityOfService; }
    [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr system, ref OA attrs, uint access, out IntPtr handle);
    [DllImport("advapi32.dll")] static extern uint LsaStorePrivateData(IntPtr policy, ref US key, IntPtr data);
    [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr policy);
    [DllImport("advapi32.dll")] static extern int LsaNtStatusToWinError(uint status);
    static US Make(string s) { var b = Marshal.StringToHGlobalUni(s); return new US { Buffer = b, Length = (ushort)(s.Length * 2), MaximumLength = (ushort)((s.Length + 1) * 2) }; }
    public static int Store(string password) {
        var oa = new OA { Length = Marshal.SizeOf(typeof(OA)) };
        IntPtr h; uint st = LsaOpenPolicy(IntPtr.Zero, ref oa, 0x20, out h);
        if (st != 0) return LsaNtStatusToWinError(st);
        var key = Make("DefaultPassword"); US data = new US(); IntPtr p = IntPtr.Zero;
        try {
            if (password != null) { data = Make(password); p = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(US))); Marshal.StructureToPtr(data, p, false); }
            st = LsaStorePrivateData(h, ref key, p);
            return st == 0 ? 0 : LsaNtStatusToWinError(st);
        } finally {
            if (data.Buffer != IntPtr.Zero) { for (int i = 0; i < data.Length; i++) Marshal.WriteByte(data.Buffer, i, 0); Marshal.FreeHGlobal(data.Buffer); }
            if (p != IntPtr.Zero) Marshal.FreeHGlobal(p);
            Marshal.FreeHGlobal(key.Buffer); LsaClose(h);
        }
    }
}
"@

$winlogon = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"

if ($Disable) {
    Set-ItemProperty $winlogon -Name AutoAdminLogon -Value "0"
    Remove-ItemProperty $winlogon -Name DefaultPassword -ErrorAction SilentlyContinue
    [void][AmigoLsa]::Store($null)
    Write-Host "Automatic sign-in is off. AMIGO still starts when someone signs in." -ForegroundColor Green
    exit 0
}

if ($User -ieq "kiosk") {
    Write-Host "Use another account name: KortexD Kiosk setup removes automatic sign-in into 'kiosk'." -ForegroundColor Red; exit 1
}
if ($OpenHour -eq $CloseHour) { Write-Host "-OpenHour and -CloseHour must differ." -ForegroundColor Red; exit 1 }

# --- 1. the account ----------------------------------------------------------------------------------------------
Write-Host "1/5 Account '$User'"
$account = Get-LocalUser -Name $User -ErrorAction SilentlyContinue
if (-not $Password) {
    $prompt = if ($account) { "Password of the existing account '$User'" } else { "Choose a password for the new account '$User'" }
    $Password = Read-Host -AsSecureString $prompt
    if (-not $account) {
        $again = Read-Host -AsSecureString "Type it again"
        $a = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($Password))
        $b = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($again))
        if ($a -cne $b) { Write-Host "The passwords differ." -ForegroundColor Red; exit 1 }
        $a = $null; $b = $null
    }
}
$plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($Password))
if ([string]::IsNullOrEmpty($plain)) { Write-Host "An empty password is not allowed." -ForegroundColor Red; exit 1 }

$usersGroup = (New-Object Security.Principal.SecurityIdentifier("S-1-5-32-545")).Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
$adminsGroup = (New-Object Security.Principal.SecurityIdentifier("S-1-5-32-544")).Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
if (-not $account) {
    New-LocalUser -Name $User -Password $Password -FullName "AMIGO" -Description "AMIGO station (automatic sign-in)" `
        -PasswordNeverExpires -UserMayNotChangePassword | Out-Null
    Add-LocalGroupMember -Group $usersGroup -Member $User
    Write-Host "    created (standard user)"
} else {
    Add-Type -AssemblyName System.DirectoryServices.AccountManagement
    $ctx = New-Object System.DirectoryServices.AccountManagement.PrincipalContext([System.DirectoryServices.AccountManagement.ContextType]::Machine)
    if (-not $ctx.ValidateCredentials($User, $plain)) { Write-Host "Wrong password for '$User'." -ForegroundColor Red; exit 1 }
    if (-not $account.Enabled) { Enable-LocalUser -Name $User }
    Set-LocalUser -Name $User -PasswordNeverExpires $true
    $isAdmin = Get-LocalGroupMember -Group $adminsGroup -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "*\$User" }
    if ($isAdmin) { Write-Host "    WARNING: '$User' is an administrator. For a public station use a standard account." -ForegroundColor Yellow }
    Write-Host "    exists, password checked"
}

# --- 2. automatic sign-in ----------------------------------------------------------------------------------------
Write-Host "2/5 Automatic sign-in"
$err = [AmigoLsa]::Store($plain)
$plain = $null
if ($err -ne 0) { Write-Host "Could not store the password (error $err)." -ForegroundColor Red; exit 1 }
Set-ItemProperty $winlogon -Name AutoAdminLogon -Value "1"
Set-ItemProperty $winlogon -Name DefaultUserName -Value $User
Set-ItemProperty $winlogon -Name DefaultDomainName -Value $env:COMPUTERNAME
Remove-ItemProperty $winlogon -Name DefaultPassword -ErrorAction SilentlyContinue   # never plain text
Remove-ItemProperty $winlogon -Name AutoLogonCount -ErrorAction SilentlyContinue    # not only N times
$pwless = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device"
if (-not (Test-Path $pwless)) { New-Item $pwless -Force | Out-Null }
Set-ItemProperty $pwless -Name DevicePasswordLessBuildVersion -Value 0 -Type DWord      # "Require Windows Hello" off

# --- 3. power ----------------------------------------------------------------------------------------------------
Write-Host "3/5 Power: screen and sleep never (on mains power), hibernation and Fast Startup off"
powercfg /change monitor-timeout-ac 0
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /hibernate off

# --- 4. Windows Update active hours ------------------------------------------------------------------------------
Write-Host ("4/5 Windows Update: no automatic restart {0:00}:00-{1:00}:00" -f $OpenHour, $CloseHour)
$span = ($CloseHour - $OpenHour + 24) % 24
if ($span -gt 18) { Write-Host "    note: Windows allows at most 18 active hours; the end is moved to $(($OpenHour + 18) % 24):00" -ForegroundColor Yellow; $CloseHour = ($OpenHour + 18) % 24 }
$ux = "HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings"
if (-not (Test-Path $ux)) { New-Item $ux -Force | Out-Null }
Set-ItemProperty $ux -Name SmartActiveHoursState -Value 0 -Type DWord
Set-ItemProperty $ux -Name ActiveHoursStart -Value $OpenHour -Type DWord
Set-ItemProperty $ux -Name ActiveHoursEnd -Value $CloseHour -Type DWord

# --- 5. AMIGO itself ---------------------------------------------------------------------------------------------
Write-Host "5/5 AMIGO start at sign-in"
$task = Get-ScheduledTask -TaskName "KortexD Kiosk Launcher" -ErrorAction SilentlyContinue
$svc = Get-Service -Name "KortexDKioskService" -ErrorAction SilentlyContinue
if ($task -and $svc) {
    Write-Host "    OK: AMIGO starts at every sign-in (task 'KortexD Kiosk Launcher'); service is $($svc.Status)"
} else {
    Write-Host "    WARNING: KortexD Kiosk is not (fully) installed: run setup.exe as Administrator, then restart." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Done. Restart the PC: Windows signs in as '$User' and AMIGO opens full screen." -ForegroundColor Green
Write-Host "Also set 'Restore on AC power loss = Power On' in the BIOS/UEFI so the PC starts again after a power cut."
Write-Host "To undo: run this script with -Disable."
