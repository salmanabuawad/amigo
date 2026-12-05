#!/usr/bin/env bash
# Publish a built KortexD Kiosk release (run on the release machine = the AI PC, which holds the signing key).
#
#   kortexd-kiosk/scripts/publish_release.sh <version> [stable|pilot] ["release notes"]
#
# 1. uploads build/<version>/{setup.exe,package.zip} to the server (/var/www/kortexd-kiosk/releases/<version>/,
#    never overwriting an existing version: versions are immutable),
# 2. signs the manifest (ECDSA P-256, ~/.config/amigo-kms/kiosk-release-key.pem) and registers it in the database
#    (`mks kiosk-release`) — only after the files are in place, so no kiosk sees a release it cannot download,
# 3. for the stable channel: replaces /kiosk/download/setup.exe and the download page atomically.
# Rollback: portal → Kiosks → Releases → Withdraw (kiosks return to the previous active release).
set -euo pipefail
VERSION=${1:?usage: publish_release.sh <version> [stable|pilot] [notes]}
CHANNEL=${2:-stable}
NOTES=${3:-}
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO="$(cd "$ROOT/.." && pwd)"
OUT="$ROOT/build/$VERSION"
SERVER=root@185.229.226.37
WWW=/var/www/kortexd-kiosk
MKS="$HOME/.local/share/amigo-kms/venv/bin/mks"
[ -s "$OUT/setup.exe" ] && [ -s "$OUT/package.zip" ] || { echo "build $VERSION first (scripts/build.sh $VERSION)"; exit 1; }

echo "== upload files"
ssh "$SERVER" "test ! -e $WWW/releases/$VERSION/package.zip" || { echo "release $VERSION already on the server"; exit 1; }
ssh "$SERVER" "mkdir -p $WWW/releases/$VERSION $WWW/download && chmod 755 $WWW $WWW/releases $WWW/download"
scp -q "$OUT/setup.exe" "$OUT/package.zip" "$OUT/SHA256SUMS" "$SERVER:$WWW/releases/$VERSION/"
ssh "$SERVER" "cd $WWW/releases/$VERSION && sha256sum -c SHA256SUMS && chmod 644 * && chown -R root:root $WWW"

echo "== sign and register"
set -a; . "$HOME/.config/amigo-kms/kms.env"; set +a
"$MKS" kiosk-release "$VERSION" --setup "$OUT/setup.exe" --package "$OUT/package.zip" --channel "$CHANNEL" --notes "$NOTES" \
  > "$OUT/manifest.json"

if [ "$CHANNEL" = stable ]; then
  echo "== download page"
  python3 "$ROOT/scripts/make_download_page.py" "$OUT/manifest.json" "$OUT/index.html"
  scp -q "$OUT/index.html" "$SERVER:$WWW/download/index.html.new"
  ssh "$SERVER" "cp $WWW/releases/$VERSION/setup.exe $WWW/download/setup.exe.new && \
                 mv -f $WWW/download/setup.exe.new $WWW/download/setup.exe && \
                 mv -f $WWW/download/index.html.new $WWW/download/index.html && chmod 644 $WWW/download/*"
fi
echo "== check"
curl -fsS https://amigo.kortexd.com/api/kiosk/version
echo
curl -fsSI https://amigo.kortexd.com/kiosk/download/setup.exe | grep -iE "^HTTP|content-length"
