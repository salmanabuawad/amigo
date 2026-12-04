#!/usr/bin/env bash
# Install / update the knowledge + AI node on this PC (no root needed; systemd user services, linger on).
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
# the knowledge-base snapshot behind the admin portal's "Regenerate from knowledge base" (not in git: built from knowledge/)
(cd "$SRC" && python3 -c 'import sys; from pathlib import Path; from mks import knowledge_graph as K; r, g = K.load_inputs(Path(".")); print(len(r), "records ->", K.write_snapshot(r, g, Path(sys.argv[1])))' "$HOME_DIR/app.new/mks/data/fair_kb")
rm -rf $HOME_DIR/app.old; [ -d $HOME_DIR/app ] && mv $HOME_DIR/app $HOME_DIR/app.old; mv $HOME_DIR/app.new $HOME_DIR/app

echo "== virtualenv"
[ -x $HOME_DIR/venv/bin/python ] || uv venv -q --python 3.12 $HOME_DIR/venv
uv pip install -q --python $HOME_DIR/venv/bin/python torch --index-url https://download.pytorch.org/whl/cpu
uv pip install -q --python $HOME_DIR/venv/bin/python "$HOME_DIR/app[embeddings,voice,rag]" "pgserver>=0.1.4" nvidia-cublas-cu12 "nvidia-cudnn-cu12>=9,<10"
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

echo "== systemd user units"
cp $HOME_DIR/app/deploy/pc/systemd/amigo-kms-*.service $HOME_DIR/app/deploy/pc/systemd/amigo-kms-*.timer $UNITS/
systemctl --user daemon-reload
systemctl --user enable -q --now amigo-kms-db
for i in $(seq 1 30); do $HOME_DIR/pgbin/pg_isready -q -h $HOME_DIR/run -p 5435 && break; sleep 1; done
PSQL="$HOME_DIR/pgbin/psql -h $HOME_DIR/run -p 5435 -U postgres -v ON_ERROR_STOP=1 -q"
if [ -n "${NEW_CLUSTER:-}" ]; then
  $PSQL -c "CREATE ROLE amigo_kms LOGIN PASSWORD '$NEW_CLUSTER'"
  $PSQL -c "CREATE DATABASE amigo_kms OWNER amigo_kms"
fi
$PSQL -d amigo_kms -c "CREATE EXTENSION IF NOT EXISTS vector"
if [ -n "$RESTORE" ] && [ -n "${NEW_CLUSTER:-}" ]; then
  echo "== restoring the database and files from $RESTORE"
  LIST=$(mktemp); $HOME_DIR/pgbin/pg_restore -l "$RESTORE/db.dump" | grep -v " EXTENSION " > $LIST
  $HOME_DIR/pgbin/pg_restore -h $HOME_DIR/run -p 5435 -U postgres -d amigo_kms --no-owner --role=amigo_kms -L $LIST "$RESTORE/db.dump"
  rm -f $LIST
  $PSQL -d amigo_kms -c "GRANT ALL ON ALL TABLES IN SCHEMA public TO amigo_kms; GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO amigo_kms"
  cp -a "$RESTORE/storage/." $HOME_DIR/storage/
fi

echo "== the rights map's question matcher (bge-m3 for CTranslate2, run on the GPU)"
if [ ! -s $HOME_DIR/models/bge-m3-ct2/model.bin ]; then
  mkdir -p $HOME_DIR/models
  # offline: converted from the bge-m3 already in the Hugging Face cache (the knowledge base's embedding model)
  HF_HUB_OFFLINE=1 $HOME_DIR/venv/bin/ct2-transformers-converter --model BAAI/bge-m3 --output_dir $HOME_DIR/models/bge-m3-ct2 \
    --quantization float16 --copy_files tokenizer.json tokenizer_config.json special_tokens_map.json sentencepiece.bpe.model \
    >/dev/null 2>&1 || echo "   conversion failed: the map uses the word-based matcher"
fi

echo "== schema and bootstrap"
run() { (set -a; . $CFG/kms.env; set +a; cd $HOME_DIR; HF_HUB_OFFLINE=1 $HOME_DIR/venv/bin/python -m mks.cli "$@"); }
run migrate
OUT=$(run bootstrap --admin admin)
if echo "$OUT" | grep -q "one-time password"; then
  (umask 077; echo "$OUT" > $CFG/initial-admin.txt)
  echo "   first administrator created: credentials in $CFG/initial-admin.txt"
fi

echo "== services"
# the language model: Amigo's own llama.cpp server when its binary is installed (docs/MIGRATION.md); on the first
# AI PC the shared MuniFlow router on :8081 served it instead
if [ -x $HOME_DIR/llama/llama-server ] && [ -s $HOME_DIR/models/gemma-4-E4B_q4_0-it.gguf ]; then
  systemctl --user enable -q --now amigo-kms-llm
fi
systemctl --user enable -q amigo-kms-api
# the tunnel takes over the web server's port 18125 from whichever PC holds it: only on the node that serves the site
if [ "$TUNNEL" = on ]; then systemctl --user enable -q amigo-kms-tunnel
else systemctl --user disable -q --now amigo-kms-tunnel 2>/dev/null || true; echo "   tunnel off (TUNNEL=$TUNNEL)"; fi
systemctl --user enable -q --now amigo-kms-improve.timer   # nightly self-improvement (drafts only, never publishes)
# workers: restarted only if they were running (an administrator may have paused ingestion)
WORKERS=""
for w in amigo-kms-worker amigo-kms-worker2; do systemctl --user is-active -q $w && WORKERS="$WORKERS $w"; done
[ -s $CFG/initial-admin.txt ] && WORKERS="amigo-kms-worker"  # first install: start ingestion
systemctl --user restart amigo-kms-api $WORKERS
# never restart a working tunnel (the server would keep the old session's port for a while); start it if it is down
if [ "$TUNNEL" = on ]; then systemctl --user is-active -q amigo-kms-tunnel || systemctl --user restart amigo-kms-tunnel; fi
for i in $(seq 1 90); do curl -fsS -m 3 127.0.0.1:8125/api/health >/dev/null 2>&1 && break; sleep 1; done
curl -fsS -m 5 127.0.0.1:8125/api/health && echo
systemctl --user is-active amigo-kms-db amigo-kms-api amigo-kms-tunnel || true
echo "workers: $(systemctl --user is-active amigo-kms-worker amigo-kms-worker2 | tr '\\n' ' ')"
