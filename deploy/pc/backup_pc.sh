#!/usr/bin/env bash
# Back up everything the AI PC holds that is NOT in git, to move Amigo to another PC (see docs/MIGRATION.md).
#
#   bash deploy/pc/backup_pc.sh [target-dir]        # default: ~/amigo-backup-<date>
#
# The backup contains SECRETS (kms.env: database password, JWT secret, the Fernet key that decrypts confidential
# content, the ElevenLabs key) and personal data (administrators, the mayor's recordings and consent). Keep it off
# git and off shared drives; copy it to the new PC directly (scp / USB) and delete it afterwards.
set -euo pipefail
umask 077   # the backup holds secrets and personal data

H=$HOME/.local/share/amigo-kms
CFG=$HOME/.config/amigo-kms
OUT=${1:-$HOME/amigo-backup-$(date +%Y%m%d-%H%M)}
mkdir -p "$OUT"; chmod 700 "$OUT"

echo "== database -> $OUT/db.dump"
"$H/pgbin/pg_dump" -h "$H/run" -p 5435 -U postgres -d amigo_kms -Fc -f "$OUT/db.dump"

echo "== configuration (secrets) -> $OUT/kms.env"
install -m 600 "$CFG/kms.env" "$OUT/kms.env"
[ -f "$CFG/initial-admin.txt" ] && install -m 600 "$CFG/initial-admin.txt" "$OUT/" || true

echo "== uploaded files -> $OUT/storage"
mkdir -p "$OUT/storage"; cp -a "$H/storage/." "$OUT/storage/"

{
  echo "Amigo Netanya AI-PC backup  $(date -Is)  from $(hostname)  home $HOME"
  echo "git commit: $(git -C "$(dirname "$0")/../.." rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "llm model: $(grep -E '^MKS_LLM_MODEL=' "$CFG/kms.env" | cut -d= -f2)"
  echo; (cd "$OUT" && find . -type f ! -name MANIFEST.txt -exec sha256sum {} + | sort -k2)
} > "$OUT/MANIFEST.txt"

du -sh "$OUT"
echo "done: copy $OUT to the new PC, then:  RESTORE=<that folder> bash deploy/pc/install_pc.sh"
