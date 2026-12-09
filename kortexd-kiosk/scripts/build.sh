#!/usr/bin/env bash
# Build KortexD Kiosk for Windows (x64) on Linux or Windows (bash) with the .NET 10 SDK.
#
#   scripts/build.sh [version]
#
# Produces build/<version>/:
#   package.zip   the application update package (what kiosks download and verify)
#   setup.exe     the installer (application + agent + scripts + docs embedded)
# then run scripts/publish_release.sh <version> to sign, register and upload them.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' "$ROOT/Directory.Build.props")}"
export PATH="$HOME/.dotnet:$PATH" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
OUT="$ROOT/build/$VERSION"
STAGE="$ROOT/build/stage"
rm -rf "$OUT" "$STAGE" "$ROOT/build/payload.zip"
mkdir -p "$OUT" "$STAGE"/{app,bin,scripts,docs}

echo "== tests"
dotnet test "$ROOT/tests/KortexD.Kiosk.Tests" -c Release -p:Version="$VERSION" --nologo -v q

echo "== application $VERSION"
dotnet publish "$ROOT/desktop/KortexD.Kiosk" -c Release -p:Version="$VERSION" -o "$STAGE/app" --nologo -v q
echo "== agent (service + launcher)"
dotnet publish "$ROOT/watchdog/KortexD.Kiosk.Agent" -c Release -p:Version="$VERSION" -o "$STAGE/agent" --nologo -v q
cp "$STAGE/agent/KortexD.Kiosk.Agent.exe" "$STAGE/bin/"
cp "$ROOT/desktop/KortexD.Kiosk/kiosk.ico" "$STAGE/bin/amigo.ico"     # the desktop / Start menu icon (outside the version folders)
cp "$ROOT"/docs/*.md "$STAGE/docs/" 2>/dev/null || true

mkdir -p "$STAGE/app/agent"; cp "$STAGE/agent/KortexD.Kiosk.Agent.exe" "$STAGE/app/agent/"   # the service updates itself from the package (SelfUpdate.cs)
echo "== packages"
(cd "$STAGE/app" && zip -q -r -X "$OUT/package.zip" .)
(cd "$STAGE" && zip -q -r -X "$ROOT/build/payload.zip" app bin scripts docs)

echo "== setup.exe"
dotnet publish "$ROOT/installer/KortexD.Kiosk.Setup" -c Release -p:Version="$VERSION" -o "$STAGE/setup" --nologo -v q
cp "$STAGE/setup/setup.exe" "$OUT/setup.exe"
rm -rf "$STAGE" "$ROOT/build/payload.zip"
( cd "$OUT" && sha256sum package.zip setup.exe | tee SHA256SUMS )
ls -la "$OUT"
