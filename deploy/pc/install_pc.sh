#!/usr/bin/env bash
# Install / update the knowledge node on this PC (no root needed; systemd user services, linger on).
#
#   bash deploy/pc/install_pc.sh            # from the project folder
#   TUNNEL=off bash deploy/pc/install_pc.sh # a local / test node: never connects to the web server (its tunnel stays off)
#   RESTORE=~/amigo-backup-<date> bash deploy/pc/install_pc.sh
#                                           # a NEW PC: same secrets, database and files as the old one
#                                           # (the backup is made by deploy/pc/backup_pc.sh; see docs/MIGRATION.md)
#
# Layout: ~/.local/share/amigo-kms/{app,venv,pgbin,pgdata,run,storage} · ~/.config/amigo-kms/kms.env
# Services: amigo-kms-db (127.0.0.1:5435) · amigo-kms-api (127.0.0.1:8125) · amigo-kms-worker · amigo-kms-tunnel
set -euo pipefail

SRC=$(cd "$(dirname "$0")/../.." && pwd)
HOME_DIR=$HOME/.local/share/amigo-kms
CFG=$HOME/.config/amigo-kms
UNITS=$HOME/.config/systemd/user
TUNNEL=${TUNNEL:-on}

echo "== application -> $HOME_DIR/app"
mkdir -p $HOME_DIR/{run,storage} $CFG $UNITS
chmod 700 $HOME_DIR $CFG
rm -rf $HOME_DIR/app.new && mkdir -p $HOME_DIR/app.new
tar -C "$SRC" --exclude=__pycache__ --exclude=.git -cf - pyproject.toml README.md mks deploy | tar -C $HOME_DIR/app.new -xf -
# what is deployed (shown on /test): the commit (with "+local changes" when the tree is not clean) and the time
COMMIT=$(git -C "$SRC" rev-parse --short HEAD 2>/dev/null || echo unknown)
git -C "$SRC" diff --quiet HEAD 2>/dev/null || COMMIT="$COMMIT+local-changes"
printf '{"commit": "%s", "deployed_at": "%s"}\n' "$COMMIT" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > $HOME_DIR/app.new/mks/BUILD.json
# the knowledge-base snapshot behind the admin portal's "Regenerate from knowledge base" (not in git: built from knowledge/)
(cd "$SRC" && python3 -c 'import sys; from pathlib import Path; from mks import knowledge_graph as K; r, g = K.load_inputs(Path(".")); print(len(r), "records ->", K.write_snapshot(r, g, Path(sys.argv[1])))' "$HOME_DIR/app.new/mks/data/fair_kb") \
  || echo "   no knowledge records in the project: the graph snapshot is skipped"
rm -rf $HOME_DIR/app.old; [ -d $HOME_DIR/app ] && mv $HOME_DIR/app $HOME_DIR/app.old; mv $HOME_DIR/app.new $HOME_DIR/app

echo "== virtualenv"
[ -x $HOME_DIR/venv/bin/python ] || uv venv -q --python 3.12 $HOME_DIR/venv
uv pip install -q --python $HOME_DIR/venv/bin/python "$HOME_DIR/app" "pgserver>=0.1.4"
# no AI: the model, embedding, voice and answer-engine packages of earlier versions go (pgserver stays: it runs the database)
uv pip uninstall -q --python $HOME_DIR/venv/bin/python torch sentence-transformers transformers huggingface-hub \
  onnxruntime tokenizers ctranslate2 faster-whisper piper-tts phonikud phonikud-onnx piper-onnx uroman \
  haystack-ai ollama-haystack ollama pgvector-haystack pgvector nvidia-cublas-cu12 nvidia-cudnn-cu12 2>/dev/null || true
ln -sfn "$($HOME_DIR/venv/bin/python -c 'import pgserver,pathlib;print(pathlib.Path(pgserver.__file__).parent/"pginstall/bin")')" $HOME_DIR/pgbin

echo "== database cluster"
RESTORE=${RESTORE:-}
if [ -n "$RESTORE" ] && [ ! -s $HOME_DIR/pgdata/PG_VERSION ]; then
  # new PC from a backup: keep the old secrets (the Fernet key decrypts confidential content, the JWT secret keeps
  # sessions and API keys valid); only the home-directory paths change
  [ -s "$RESTORE/db.dump" ] && [ -s "$RESTORE/kms.env" ] || { echo "RESTORE=$RESTORE: db.dump / kms.env missing"; exit 1; }
  $HOME_DIR/pgbin/initdb -D $HOME_DIR/pgdata -U postgres --auth-local=trust --auth-host=scram-sha-256 -E UTF8 >/dev/null
  OLD_HOME=$(sed -n 's/.* home \(\/[^ ]*\).*/\1/p' "$RESTORE/MANIFEST.txt" | head -1)
  sed -e "s#${OLD_HOME:-__none__}#$HOME#g" "$RESTORE/kms.env" > $CFG/kms.env; chmod 600 $CFG/kms.env
  NEW_CLUSTER=$(sed -n 's#^MKS_DATABASE_URL=[^:]*://[^:]*:\([^@]*\)@.*#\1#p' $CFG/kms.env)
elif [ ! -s $HOME_DIR/pgdata/PG_VERSION ]; then
  PWF=$(mktemp); openssl rand -hex 24 > $PWF
  $HOME_DIR/pgbin/initdb -D $HOME_DIR/pgdata -U postgres --auth-local=trust --auth-host=scram-sha-256 -E UTF8 >/dev/null
  DBPW=$(cat $PWF); rm -f $PWF
  JWT=$(openssl rand -hex 32)
  KEY=$($HOME_DIR/venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')
  sed -e "s#__DB_PASSWORD__#$DBPW#" -e "s#__JWT_SECRET__#$JWT#" -e "s#__FERNET_KEY__#$KEY#" -e "s#__HOME__#$HOME#" \
      $HOME_DIR/app/deploy/pc/kms.env.template > $CFG/kms.env
  chmod 600 $CFG/kms.env
  NEW_CLUSTER=$DBPW
fi

# the kiosk release key (kiosks accept only updates signed with it): restored when the backup has it, never overwritten
if [ -n "$RESTORE" ] && [ -s "$RESTORE/kiosk-release-key.pem" ]; then
  if [ -e $CFG/kiosk-release-key.pem ]; then
    cmp -s "$RESTORE/kiosk-release-key.pem" $CFG/kiosk-release-key.pem \
      || echo "   WARNING: $CFG/kiosk-release-key.pem differs from the backup's; kept as it is (kiosks trust the backup's key)"
  else
    install -m 600 "$RESTORE/kiosk-release-key.pem" $CFG/kiosk-release-key.pem
    echo "== kiosk release signing key restored"
  fi
fi
echo "== systemd user units"
cp $HOME_DIR/app/deploy/pc/systemd/amigo-kms-*.service $UNITS/
systemctl --user daemon-reload
systemctl --user enable -q --now amigo-kms-db
for i in $(seq 1 30); do $HOME_DIR/pgbin/pg_isready -q -h $HOME_DIR/run -p 5435 && break; sleep 1; done
PSQL="$HOME_DIR/pgbin/psql -h $HOME_DIR/run -p 5435 -U postgres -v ON_ERROR_STOP=1 -q"
if [ -n "${NEW_CLUSTER:-}" ]; then
  $PSQL -c "CREATE ROLE amigo_kms LOGIN PASSWORD '$NEW_CLUSTER'"
  $PSQL -c "CREATE DATABASE amigo_kms OWNER amigo_kms"
fi
if [ -n "$RESTORE" ] && [ -n "${NEW_CLUSTER:-}" ]; then
  echo "== restoring the database and files from $RESTORE"
  # a backup made before the AI removal still has the pgvector column (dropped again by "migrate" below)
  $PSQL -d amigo_kms -c "CREATE EXTENSION IF NOT EXISTS vector"
  LIST=$(mktemp); $HOME_DIR/pgbin/pg_restore -l "$RESTORE/db.dump" | grep -v " EXTENSION " > $LIST
  $HOME_DIR/pgbin/pg_restore -h $HOME_DIR/run -p 5435 -U postgres -d amigo_kms --no-owner --role=amigo_kms -L $LIST "$RESTORE/db.dump"
  rm -f $LIST
  $PSQL -d amigo_kms -c "GRANT ALL ON ALL TABLES IN SCHEMA public TO amigo_kms; GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO amigo_kms"
  cp -a "$RESTORE/storage/." $HOME_DIR/storage/
fi

echo "== no AI: retire the model services and settings of earlier versions"
for u in amigo-kms-llm.service amigo-kms-improve.service amigo-kms-improve.timer; do
  systemctl --user disable -q --now $u 2>/dev/null || true; rm -f $UNITS/$u
done
systemctl --user daemon-reload
# the language-model, embedding, voice and answer-engine settings (and the ElevenLabs key) are no longer read;
# the similarity thresholds now mean word overlap, so the old embedding values are dropped too
if grep -qE '^MKS_(LLM_HEALTH|LLM_REASONING|EMBEDDING|WHISPER|RAG|ANSWER_ENGINE|RIGHTS|RETRIEVAL_MIN_SCORE|CONFLICT_SIMILARITY|DUPLICATE_SIMILARITY|RULE_SUPPORT_SIMILARITY|CONFLICT_LLM)' $CFG/kms.env; then
  sed -i -E '/^MKS_(LLM_HEALTH|LLM_REASONING|EMBEDDING|WHISPER|RAG|ANSWER_ENGINE|RIGHTS|RETRIEVAL_MIN_SCORE|CONFLICT_SIMILARITY|DUPLICATE_SIMILARITY|RULE_SUPPORT_SIMILARITY|CONFLICT_LLM)[A-Z_]*=/d' $CFG/kms.env
  echo "   AI settings removed from kms.env"
fi

echo "== the local language model that writes the answers (Ollama, ~/.local/ollama; model gemma4:e4b)"
if [ -x $HOME/.local/ollama/bin/ollama ]; then
  cp $HOME_DIR/app/deploy/pc/systemd/ollama.service $UNITS/ && systemctl --user daemon-reload
  systemctl --user enable -q --now ollama
  for i in $(seq 1 30); do curl -fsS -m 2 127.0.0.1:11434/api/version >/dev/null 2>&1 && break; sleep 1; done
  MODEL=$(sed -n 's/^MKS_LLM_MODEL=//p' $CFG/kms.env); MODEL=${MODEL:-gemma4:e4b}
  $HOME/.local/ollama/bin/ollama list 2>/dev/null | grep -q "^$MODEL " || $HOME/.local/ollama/bin/ollama pull "$MODEL"
else
  echo "   Ollama is not installed in ~/.local/ollama: answers quote the official passages"
fi

echo "== schema and bootstrap"
run() { (set -a; . $CFG/kms.env; set +a; cd $HOME_DIR; $HOME_DIR/venv/bin/python -m mks.cli "$@"); }
run migrate
OUT=$(run bootstrap --admin admin)
if echo "$OUT" | grep -q "one-time password"; then
  (umask 077; echo "$OUT" > $CFG/initial-admin.txt)
  echo "   first administrator created: credentials in $CFG/initial-admin.txt"
fi

echo "== services"
systemctl --user enable -q amigo-kms-api
# the tunnel takes over the web server's port 18125 from whichever PC holds it: only on the node that serves the site
if [ "$TUNNEL" = on ]; then systemctl --user enable -q amigo-kms-tunnel
else systemctl --user disable -q --now amigo-kms-tunnel 2>/dev/null || true; echo "   tunnel off (TUNNEL=$TUNNEL)"; fi
# workers: restarted only if they were running (an administrator may have paused ingestion)
WORKERS=""
for w in amigo-kms-worker amigo-kms-worker2; do systemctl --user is-active -q $w && WORKERS="$WORKERS $w"; done
[ -s $CFG/initial-admin.txt ] && WORKERS="amigo-kms-worker"  # first install: start ingestion
systemctl --user restart amigo-kms-api $WORKERS
# never restart a working tunnel (the server would keep the old session's port for a while); start it if it is down
if [ "$TUNNEL" = on ]; then systemctl --user is-active -q amigo-kms-tunnel || systemctl --user restart amigo-kms-tunnel; fi
for i in $(seq 1 90); do curl -fsS -m 3 127.0.0.1:8125/api/health >/dev/null 2>&1 && break; sleep 1; done
echo "== voice: the fixed phrases spoken in advance (stored on disk; nothing to do when they already are)"
run voice-prewarm || echo "   voice prewarm skipped"
curl -fsS -m 5 127.0.0.1:8125/api/health && echo
systemctl --user is-active amigo-kms-db amigo-kms-api amigo-kms-tunnel || true
echo "workers: $(systemctl --user is-active amigo-kms-worker amigo-kms-worker2 | tr '\\n' ' ')"
