# One set of data for both AMIGO nodes (2026-12-09)

The AI PC holds AMIGO's database. The RunPod node keeps a **live copy** of it, so both nodes always have the same
knowledge base, rights records, settings, keywords, kiosks, releases, welcome recordings and administrators.

```
AI PC  PostgreSQL :5435 ──(amigo-kms-tunnel, -R 15435)──▶ web server 127.0.0.1:15435 ◀──(pod tunnel, -L 15435)── RunPod
       publication amigo_pub (FOR ALL TABLES)                                           subscription amigo_sub
```

## What goes where

| Traffic | Node |
|---|---|
| Admin portal, sign-in, kiosks' service API, external API (`/api/admin`, `/api/auth`, `/api/kiosk`, `/api/v1`, every other `/api/…`) | **AI PC only** (nginx `amigo_node_pc`), whatever the primary or the browser's node cookie |
| Resident chat and voice, `/test`, the QA API (`/api/public`, `/api/test`, `/api/qa`) | the primary, falling back to the other node (or the `/node/pc` / `/node/pod` cookie) |

So nothing changes the copy except replication. When the AI PC is down, residents are still answered by the pod from
its up-to-date copy; the admin portal and kiosk management wait for the AI PC.

## The pod's own rows

The pod writes its conversation log, answer cache and knowledge gaps. Its ids start at 1,000,000,000 (the AI PC's
stay below), so they never collide with replicated rows. Every 5 minutes the pod sends its new conversation-log rows
to the AI PC (`node.sh push-chats`, database user `amigo_chatsync`, which may only insert into `chat_log`); they then
come back to the pod through replication. The pod runs **no worker**: the AI PC's worker changes the data.

## Accounts and secrets

- `~/.config/amigo-kms/replica.env` on the AI PC (mode 600): the passwords of `amigo_repl` (replication, read-only
  `SELECT`) and `amigo_chatsync`. `deploy/pc/backup_pc.sh` copies it into the backup, so a pod built from a backup
  subscribes by itself.
- The web server's `authorized_keys`: the pod's key may only listen on 18126 and open 127.0.0.1:15435.
- The database port is reachable only on the web server's localhost, through the tunnels, with a password.

## New pod

Unchanged: `deploy/pc/backup_pc.sh`, copy the backup and `app.tgz`, then on the pod:
```
TUNNEL=on bash node.sh setup /root/restore /root/app.tgz     # also: empty the copy, subscribe
TUNNEL=on setsid nohup bash node.sh start &
```
Also on a new pod:
- put its tunnel key in the web server's `authorized_keys`, on the `amigo-runpod-node` line;
- copy the web server's host key to its `known_hosts`.

## Deploying a change with a new table or column

Logical replication copies rows, not the schema. Change the **pod first**, then the AI PC:
1. Pod: install the new version (its `mks.cli migrate` adds the column or table).
2. AI PC: install the new version.
3. For a new table, on the pod:
   ```
   psql … -c "ALTER SUBSCRIPTION amigo_sub REFRESH PUBLICATION"
   ```
If the AI PC gets a column first, replication stops (the pod logs the error) and resumes once the pod has it.

## Checking

- Pod: `bash node.sh status` prints `live copy: receiving, last change HH:MM:SS`.
- AI PC lag:
  ```
  psql -h ~/.local/share/amigo-kms/run -p 5435 -U postgres -c "select slot_name, active, pg_wal_lsn_diff(pg_current_wal_lsn(), confirmed_flush_lsn) from pg_replication_slots"
  ```
- **A stopped pod leaves its slot `amigo_sub` on the AI PC**, which keeps WAL for it, at most 2 GB
  (`max_slot_wal_keep_size`; then the slot is invalidated instead of filling the disk). A new pod's `replica-init`
  drops the old, inactive slot and creates its own. To drop it by hand when no pod will return:
  ```
  select pg_drop_replication_slot('amigo_sub')
  ```
  A new pod creates it again.

## Undo

1. Pod: `DROP SUBSCRIPTION amigo_sub` and remove `replica.env`. It is then an independent node again, with a worker.
2. AI PC: `DROP PUBLICATION amigo_pub`.
3. Restore the previous nginx config from `/root/amigo.kortexd.com.bak-*` on the web server.
