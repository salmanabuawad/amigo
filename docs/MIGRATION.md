# Moving the knowledge PC to a new machine

The knowledge PC runs the knowledge base, the local language model that writes the answers (Ollama, gemma4:e4b) and
the tunnel to the web server (185.229.226.37, amigo.kortexd.com). The web server does not change, so visitors and
kiosks keep the same address. Git holds the code; the backup holds everything else; the model is downloaded again.

| What | Where on the old PC | How it moves |
|---|---|---|
| Code | `~/amigo-kms` | `git clone git@github.com:salmanabuawad/amigo.git ~/amigo-kms` |
| Knowledge base, settings, administrators, audit log | PostgreSQL `~/.local/share/amigo-kms/pgdata` | `db.dump` in the backup |
| Secrets: DB password, JWT secret, **Fernet key** (decrypts confidential content) | `~/.config/amigo-kms/kms.env` | `kms.env` in the backup |
| Uploaded files | `~/.local/share/amigo-kms/storage` | `storage/` in the backup |
| ElevenLabs key, mayor's welcome recordings | in the database (the key encrypted with the Fernet key) | `db.dump` + `kms.env` |
| **Kiosk release signing key** (installed kiosks accept only updates signed with it) | `~/.config/amigo-kms/kiosk-release-key.pem` | `kiosk-release-key.pem` in the backup |
| Language model (gemma4:e4b, Ollama) | `~/.local/ollama`, `~/.ollama/models` | installed and downloaded again on the new PC (step 2) |

**Never lose the kiosk release signing key.** The kiosks have its public half built in: without the private key no
update can ever reach the installed kiosks again, and each would have to be reinstalled by hand. Keep a second copy
offline (USB in a safe), and do not wipe the old PC until the new one has published a kiosk release or the key's
SHA-256 on both PCs matches (`sha256sum ~/.config/amigo-kms/kiosk-release-key.pem`).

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

**Hardware:** an NVIDIA GPU with at least 16 GB of memory (the current PC: RTX 5060 Ti 16 GB, driver 595). The model
service is tuned for it (`deploy/pc/systemd/ollama.service`: 8k context, 4 requests at once). A smaller or slower GPU
makes answers slower than the 3-second target or fails to load the model; check `nvidia-smi` works before installing.

```bash
sudo apt install -y git curl openssl zstd python3.12 clamav-daemon     # clamd: uploads
curl -LsSf https://astral.sh/uv/install.sh | sh
# the local language model runtime, in the user's home (no root); install_pc.sh then downloads gemma4:e4b (several GB)
mkdir -p ~/.local/ollama && curl -fL https://ollama.com/download/ollama-linux-amd64.tar.zst | tar --zstd -x -C ~/.local/ollama
git clone git@github.com:salmanabuawad/amigo.git ~/amigo-kms
RESTORE=~/amigo-backup-<date> bash ~/amigo-kms/deploy/pc/install_pc.sh   # same secrets, data, files and kiosk key
```

Install Ollama **before** `install_pc.sh`: without it the script only warns, and answers fall back to quoting the
official passages. If it was installed afterwards, run `bash ~/amigo-kms/deploy/pc/install_pc.sh` again (no RESTORE).

### The tunnel to the web server

The new PC's SSH key must be allowed on the server (as root): `ssh-copy-id root@185.229.226.37` (or add
`~/.ssh/id_ed25519.pub` to the server's `/root/.ssh/authorized_keys`). **Stop the old PC's tunnel first**
(`systemctl --user disable --now amigo-kms-tunnel` on the old PC) - only one PC can hold the server's port 18125.
Then on the new PC: `systemctl --user restart amigo-kms-tunnel`.

## 3. Check

```bash
curl -s 127.0.0.1:8125/api/health
~/.local/ollama/bin/ollama list                                   # gemma4:e4b present
ls -l ~/.config/amigo-kms/kiosk-release-key.pem                   # present, mode -rw-------
curl -s https://amigo.kortexd.com/api/public/config | head -c 200
curl -s https://amigo.kortexd.com/api/public/chat -H 'content-type: application/json' \
     -d '{"question":"איך נרשמים לקופת חולים?","language":"he"}'
```

Then open https://amigo.kortexd.com on a phone (type a question) and the admin portal at
https://amigo.kortexd.com/admin (same administrators and passwords as before).
