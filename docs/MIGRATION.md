# Moving the knowledge PC to a new machine

The knowledge PC runs the knowledge base (no AI) and the tunnel to the web server
(185.229.226.37, amigo.kortexd.com). The web server does not change. Git holds the code; the backup holds everything
else.

| What | Where on the old PC | How it moves |
|---|---|---|
| Code | `~/amigo-kms` | `git clone git@github.com:salmanabuawad/amigo.git ~/amigo-kms` |
| Knowledge base, settings, administrators, audit log | PostgreSQL `~/.local/share/amigo-kms/pgdata` | `db.dump` in the backup |
| Secrets: DB password, JWT secret, **Fernet key** (decrypts confidential content) | `~/.config/amigo-kms/kms.env` | `kms.env` in the backup |
| Uploaded files | `~/.local/share/amigo-kms/storage` | `storage/` in the backup |

The backup contains secrets and personal data: copy it directly to the new PC (scp / USB), never to git or a shared
drive, and delete the copies once the new PC works.

## 1. On the old PC

```bash
cd ~/amigo-kms && git pull && bash deploy/pc/backup_pc.sh          # -> ~/amigo-backup-<date>
scp -r ~/amigo-backup-<date> <user>@<new-pc>:~/
```

Make the backup right before the switch (later changes on the old PC would be lost). Stop ingestion first if you
like: `systemctl --user stop amigo-kms-worker`.

## 2. On the new PC (Ubuntu, user with linger: `sudo loginctl enable-linger $USER`)

```bash
sudo apt install -y git curl openssl python3.12 clamav-daemon     # clamd: uploads
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone git@github.com:salmanabuawad/amigo.git ~/amigo-kms
RESTORE=~/amigo-backup-<date> bash ~/amigo-kms/deploy/pc/install_pc.sh   # same secrets, data and files
```

### The tunnel to the web server

The new PC's SSH key must be allowed on the server (as root): `ssh-copy-id root@185.229.226.37` (or add
`~/.ssh/id_ed25519.pub` to the server's `/root/.ssh/authorized_keys`). **Stop the old PC's tunnel first**
(`systemctl --user disable --now amigo-kms-tunnel` on the old PC) - only one PC can hold the server's port 18125.
Then on the new PC: `systemctl --user restart amigo-kms-tunnel`.

## 3. Check

```bash
curl -s 127.0.0.1:8125/api/health
curl -s https://amigo.kortexd.com/api/public/config | head -c 200
curl -s https://amigo.kortexd.com/api/public/chat -H 'content-type: application/json' \
     -d '{"question":"איך נרשמים לקופת חולים?","language":"he"}'
```

Then open https://amigo.kortexd.com on a phone (type a question) and the admin portal at
https://amigo.kortexd.com/admin (same administrators and passwords as before).
