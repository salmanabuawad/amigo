#!/usr/bin/env bash
# The AMIGO knowledge node on a RunPod GPU pod (a container: no systemd, so this script starts and watches the
# processes itself). Same layout as the AI PC (deploy/pc/install_pc.sh): ~/.local/share/amigo-kms, ~/.config/amigo-kms.
#
#   bash node.sh setup <backup-dir> <app.tgz>   # once: Python env, database restored from the backup, Ollama + model
#   bash node.sh start                          # database, Ollama, API, worker (+ tunnel with TUNNEL=on), watched
#   bash node.sh stop | status
#   bash node.sh replica-init                   # make this node a live copy of the AI PC (setup does it when the
#                                               # backup holds replica.env; needs the tunnel: TUNNEL=on)
#
# Live copy (docs/NODE_SYNC.md): with ~/.config/amigo-kms/replica.env this node's database follows the AI PC's through
# PostgreSQL logical replication (subscription amigo_sub, over the tunnel: this pod's 127.0.0.1:15435 -> the web
# server's 127.0.0.1:15435 -> the AI PC's database). The admin portal and the kiosks always use the AI PC (nginx), so
# nothing here changes the copied data; this node runs no worker. Its own rows (conversation log, answer cache, gaps)
# get ids from 1,000,000,000 up, never colliding with the AI PC's, and its conversation log is sent to the AI PC every
# 5 minutes.
#
# <backup-dir> is made on the AI PC by deploy/pc/backup_pc.sh (database, kms.env with the secrets, files, kiosk key);
# <app.tgz> is the AI PC's installed application folder (~/.local/share/amigo-kms/app). The container disk is erased
# when the pod stops: keep the AI PC node as the fallback.
set -euo pipefail
H=$HOME/.local/share/amigo-kms
CFG=$HOME/.config/amigo-kms
LOG=$H/logs
MODEL=${MODEL:-gemma4:e4b}
TUNNEL=${TUNNEL:-off}
TUNNEL_PORT=${TUNNEL_PORT:-18126}
export PATH=$HOME/.local/bin:$PATH

setup() {
  local RESTORE=${1:?backup dir} APP=${2:?app.tgz}
  [ -s "$RESTORE/db.dump" ] && [ -s "$RESTORE/kms.env" ] || { echo "$RESTORE: db.dump / kms.env missing"; exit 1; }
  mkdir -p $H/{run,storage,logs} $CFG; chmod 700 $H $CFG
  echo "== application"
  rm -rf $H/app && mkdir -p $H/app && tar -xzf "$APP" -C $H/app
  echo "== Python environment"
  command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
  [ -x $H/venv/bin/python ] || uv venv -q --python 3.12 $H/venv
  uv pip install -q --python $H/venv/bin/python "$H/app" "pgserver>=0.1.4"
  ln -sfn "$($H/venv/bin/python -c 'import pgserver,pathlib;print(pathlib.Path(pgserver.__file__).parent/"pginstall/bin")')" $H/pgbin
  echo "== secrets and files"
  OLD_HOME=$(sed -n 's/.* home \(\/[^ ]*\).*/\1/p' "$RESTORE/MANIFEST.txt" | head -1)
  sed -e "s#${OLD_HOME:-__none__}#$HOME#g" "$RESTORE/kms.env" > $CFG/kms.env; chmod 600 $CFG/kms.env
  [ -s "$RESTORE/kiosk-release-key.pem" ] && install -m 600 "$RESTORE/kiosk-release-key.pem" $CFG/ || true
  cp -a "$RESTORE/storage/." $H/storage/
  [ -s "$RESTORE/replica.env" ] && install -m 600 "$RESTORE/replica.env" $CFG/ || true
  echo "== database"
  if [ ! -s $H/pgdata/PG_VERSION ]; then
    # postgres refuses to run as root: a dedicated system user owns the cluster
    id amigo-db >/dev/null 2>&1 || useradd -r -M -d /nonexistent -s /usr/sbin/nologin amigo-db
    # it may pass through (not list) the folders down to the cluster and the PostgreSQL binaries in the venv
    chmod o+x $HOME $HOME/.local $HOME/.local/share $H
    mkdir -p $H/pgdata && chown amigo-db $H/pgdata $H/run
    runuser -u amigo-db -- $H/pgbin/initdb -D $H/pgdata -U postgres --auth-local=trust --auth-host=scram-sha-256 -E UTF8 >/dev/null
    start_db
    local PW; PW=$(sed -n 's#^MKS_DATABASE_URL=[^:]*://[^:]*:\([^@]*\)@.*#\1#p' $CFG/kms.env)
    local PSQL="$H/pgbin/psql -h $H/run -p 5435 -U postgres -v ON_ERROR_STOP=1 -q"
    $PSQL -c "CREATE ROLE amigo_kms LOGIN PASSWORD '$PW'"
    $PSQL -c "CREATE DATABASE amigo_kms OWNER amigo_kms"
    $PSQL -d amigo_kms -c "CREATE EXTENSION IF NOT EXISTS vector" 2>/dev/null || true
    local LIST; LIST=$(mktemp); $H/pgbin/pg_restore -l "$RESTORE/db.dump" | grep -v " EXTENSION " > $LIST
    $H/pgbin/pg_restore -h $H/run -p 5435 -U postgres -d amigo_kms --no-owner --role=amigo_kms -L $LIST "$RESTORE/db.dump"
    rm -f $LIST
    $PSQL -d amigo_kms -c "GRANT ALL ON ALL TABLES IN SCHEMA public TO amigo_kms; GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO amigo_kms"
  else
    start_db
  fi
  (set -a; . $CFG/kms.env; set +a; cd $H; $H/venv/bin/python -m mks.cli migrate)
  echo "== Ollama and $MODEL"
  command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
  start_ollama
  ollama list 2>/dev/null | grep -q "^$MODEL " || ollama pull "$MODEL"
  # a pod shows every core of the host (e.g. 256) but may use only its CPU quota (cgroup cpu.max): the model's CPU
  # part then starts far too many threads and reads a prompt at ~10 tokens/s (AMIGO's answers time out). The model
  # keeps its name with the thread count fixed to the quota (measured 2026-12-08: 1,900 tokens/s with 6 threads).
  local q p t; read -r q p < /sys/fs/cgroup/cpu.max 2>/dev/null || q=max
  if [ "$q" != max ]; then t=$(( q / p )); else t=$(nproc); fi
  [ "$t" -gt 16 ] && t=16; [ "$t" -lt 2 ] && t=2
  printf 'FROM %s\nPARAMETER num_thread %s\n' "$MODEL" "$t" > /tmp/amigo.Modelfile
  ollama create "$MODEL" -f /tmp/amigo.Modelfile >/dev/null && echo "   $MODEL: $t CPU threads"
  if replica && [ "$TUNNEL" = on ]; then replica_init; elif replica; then echo "   live copy: run 'TUNNEL=on bash $0 replica-init'"; fi
  echo "setup done: bash $0 start"
}

alive() { [ -s "$H/run/$1.pid" ] && kill -0 "$(cat "$H/run/$1.pid")" 2>/dev/null; }
replica() { [ -s $CFG/replica.env ]; }
PSQL_SU="$H/pgbin/psql -h $H/run -p 5435 -U postgres -d amigo_kms -v ON_ERROR_STOP=1 -q -At"
OWN_FROM=1000000000          # this node's own rows: ids from here (the AI PC's stay below)

replica_init() {
  # once: empty the copy, start this node's own ids at OWN_FROM, subscribe to the AI PC (it sends everything first)
  . $CFG/replica.env
  start_db
  $PSQL_SU -c "SELECT 1 FROM pg_subscription WHERE subname='amigo_sub'" | grep -q 1 && { echo "   live copy: already subscribed"; return; }
  start_tunnel
  for _ in $(seq 1 30); do (exec 3<>/dev/tcp/127.0.0.1/15435) 2>/dev/null && break; sleep 1; done
  push_chats || true        # conversations asked on this node before it became a copy
  # a pod that vanished (stopped, out of credit) leaves its replication slot on the AI PC: a new pod takes it over
  PGPASSWORD=$REPL_PASSWORD $H/pgbin/psql "host=127.0.0.1 port=15435 dbname=amigo_kms user=amigo_repl sslmode=disable" -qAt \
    -c "SELECT pg_drop_replication_slot(slot_name) FROM pg_replication_slots WHERE slot_name='amigo_sub' AND NOT active" >/dev/null
  local tables; tables=$($PSQL_SU -c "SELECT string_agg(format('%I', tablename), ',') FROM pg_tables WHERE schemaname='public'")
  $PSQL_SU -c "TRUNCATE $tables CASCADE"
  $PSQL_SU -c "SELECT setval(format('%I.%I', schemaname, sequencename), $OWN_FROM, false) FROM pg_sequences WHERE schemaname='public'" >/dev/null
  $PSQL_SU -c "CREATE SUBSCRIPTION amigo_sub CONNECTION 'host=127.0.0.1 port=15435 dbname=amigo_kms user=amigo_repl password=$REPL_PASSWORD sslmode=disable' PUBLICATION amigo_pub"
  echo $((OWN_FROM - 1)) > $CFG/chat_pushed_id
  echo "   live copy: subscribed (the first copy takes a minute)"
}

push_chats() {
  # this node's conversation log to the AI PC (new ids there); the AI PC's copy then comes back through replication
  . $CFG/replica.env
  local last cols n; last=$(cat $CFG/chat_pushed_id 2>/dev/null || echo 0)
  cols="at, records, ms, mode, language, question, previous, answer, status, answer_path, intent, node, session, caller"
  if [ "$last" = 0 ]; then         # before the first replica-init: the rows this node wrote itself
    n=$($PSQL_SU -c "SELECT coalesce(max(id), 0) FROM chat_log WHERE node = '$(hostname | cut -c1-40)'")
    where="node = '$(hostname | cut -c1-40)'"
  else
    n=$($PSQL_SU -c "SELECT coalesce(max(id), 0) FROM chat_log WHERE id > $last AND id >= $OWN_FROM")
    where="id > $last AND id >= $OWN_FROM"
  fi
  [ "$n" -gt 0 ] 2>/dev/null || return 0
  $PSQL_SU -c "\\copy (SELECT $cols FROM chat_log WHERE $where AND id <= $n ORDER BY id) TO STDOUT" |
    PGPASSWORD=$CHATSYNC_PASSWORD $H/pgbin/psql "host=127.0.0.1 port=15435 dbname=amigo_kms user=amigo_chatsync sslmode=disable" \
      -v ON_ERROR_STOP=1 -q -c "\\copy chat_log ($cols) FROM STDIN" && echo "$n" > $CFG/chat_pushed_id
}

start_db() {
  alive db && return
  runuser -u amigo-db -- $H/pgbin/postgres -D $H/pgdata -p 5435 -c listen_addresses=127.0.0.1 -k $H/run >>$LOG/db.log 2>&1 &
  echo $! > $H/run/db.pid
  for _ in $(seq 1 30); do $H/pgbin/pg_isready -q -h $H/run -p 5435 && return; sleep 1; done
  echo "database did not start (see $LOG/db.log)"; exit 1
}

start_ollama() {
  curl -fsS -m 2 127.0.0.1:11434/api/version >/dev/null 2>&1 && return
  # the AI PC's settings (deploy/pc/systemd/ollama.service); reachable only inside the pod
  OLLAMA_HOST=127.0.0.1:11434 OLLAMA_KEEP_ALIVE=24h OLLAMA_NUM_PARALLEL=4 OLLAMA_CONTEXT_LENGTH=8192 \
    OLLAMA_FLASH_ATTENTION=1 OLLAMA_MAX_LOADED_MODELS=2 nohup ollama serve >>$LOG/ollama.log 2>&1 &
  echo $! > $H/run/ollama.pid
  for _ in $(seq 1 30); do curl -fsS -m 2 127.0.0.1:11434/api/version >/dev/null 2>&1 && return; sleep 1; done
}

start_api() {
  alive api && return
  (set -a; . $CFG/kms.env; set +a; cd $H; PYTHONUNBUFFERED=1 exec $H/venv/bin/uvicorn mks.api.app:app --host 127.0.0.1 \
     --port 8125 --workers 1 --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-access-log) >>$LOG/api.log 2>&1 &
  echo $! > $H/run/api.pid
}

start_worker() {
  alive worker && return
  (set -a; . $CFG/kms.env; set +a; cd $H; PYTHONUNBUFFERED=1 exec nice -n 19 $H/venv/bin/python -m mks.worker) >>$LOG/worker.log 2>&1 &
  echo $! > $H/run/worker.pid
}

start_tunnel() {
  # a reverse tunnel like the AI PC's (amigo-kms-tunnel), to this node's own port on the web server: the AI PC holds
  # 18125, this node 18126 (deploy/server/amigo-node.sh picks the primary). Its key there may only hold that port.
  alive tunnel && return
  local copy=(); replica && copy=(-L 127.0.0.1:15435:127.0.0.1:15435)     # the AI PC's database, for the live copy
  nohup ssh -N -T -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=5 -o ServerAliveCountMax=3 \
    -R 127.0.0.1:${TUNNEL_PORT}:127.0.0.1:8125 "${copy[@]}" root@185.229.226.37 >>$LOG/tunnel.log 2>&1 &
  echo $! > $H/run/tunnel.pid
}

start() {
  mkdir -p $LOG
  if [ "${1:-}" != "--watch" ]; then
    alive watch && { echo "already running"; status; return; }
    nohup bash "$0" start --watch >>$LOG/watch.log 2>&1 &
    echo $! > $H/run/watch.pid
    sleep 8; status; return
  fi
  local pushed=0
  while true; do      # the watchdog: restarts whatever stopped (systemd's Restart= on the AI PC)
    start_db; start_ollama; start_api
    if replica; then    # a live copy runs no worker: the AI PC's worker changes the data, the copy follows
      alive worker && { kill "$(cat $H/run/worker.pid)"; rm -f $H/run/worker.pid; }
    else start_worker; fi
    [ "$TUNNEL" = on ] && start_tunnel
    if replica && [ $(( $(date +%s) - pushed )) -ge 300 ]; then push_chats >>$LOG/chat_push.log 2>&1 || true; pushed=$(date +%s); fi
    sleep 10
  done
}

stop() {
  for p in watch tunnel worker api ollama db; do
    alive $p && kill "$(cat $H/run/$p.pid)" 2>/dev/null || true
    rm -f $H/run/$p.pid
  done
  pkill -f "ollama serve" 2>/dev/null || true
  echo stopped
}

status() {
  for p in watch db ollama api worker tunnel; do printf "%-7s %s\n" $p "$(alive $p && echo running || echo -)"; done
  replica && $PSQL_SU -c "SELECT 'live copy: ' || CASE WHEN pid IS NULL THEN 'NOT receiving' ELSE 'receiving, last change '
    || coalesce(to_char(latest_end_time, 'HH24:MI:SS'), '?') END FROM pg_stat_subscription WHERE subname='amigo_sub' AND relid IS NULL" 2>/dev/null
  curl -fsS -m 3 127.0.0.1:8125/api/health && echo || echo "api: not answering"
  ollama list 2>/dev/null | grep "^$MODEL " || echo "model $MODEL: missing"
}

case "${1:-}" in
  setup) shift; setup "$@" ;;
  replica-init) replica_init ;;
  push-chats) push_chats ;;
  start) shift; start "$@" ;;
  stop) stop ;;
  status) status ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
