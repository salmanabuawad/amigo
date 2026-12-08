@echo off
rem AMIGO auto-start: makes this PC open AMIGO when it is switched on (automatic sign-in into a standard account,
rem no sleep, Windows Update restarts outside opening hours). Downloads Enable-AmigoAutoStart.ps1 from
rem https://amigo.kortexd.com and runs it as Administrator (Windows asks for permission).
echo.
echo  AMIGO - automatic start when the PC is switched on
echo  Downloading the setup script from amigo.kortexd.com ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $f = Join-Path $env:TEMP 'Enable-AmigoAutoStart.ps1'; Invoke-WebRequest -UseBasicParsing 'https://amigo.kortexd.com/kiosk/download/Enable-AmigoAutoStart.ps1' -OutFile $f; Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -NoExit -File \"' + $f + '\"')"
if errorlevel 1 (
  echo.
  echo  Failed: check the internet connection, and answer Yes when Windows asks for permission.
  pause
  exit /b 1
)
echo  Continue in the new Administrator window.
timeout /t 8 >nul
