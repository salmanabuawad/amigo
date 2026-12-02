# Moving the AI PC to a new machine

The AI PC runs the knowledge base, the local AI (language model, embeddings, speech) and the tunnel to the web server
(185.229.226.37, amigo.kortexd.com). The web server does not change. Git holds the code; the backup holds everything
else.

| What | Where on the old PC | How it moves |
|---|---|---|
| Code | `~/amigo-kms` | `git clone git@github.com:salmanabuawad/amigo.git ~/amigo-kms` |
| Knowledge base, settings, administrators, the mayor's welcome (texts, recordings, photo, consent), audit log | PostgreSQL `~/.local/share/amigo-kms/pgdata` | `db.dump` in the backup |
| Secrets: DB password, JWT secret, **Fernet key** (decrypts confidential content), ElevenLabs key | `~/.config/amigo-kms/kms.env` | `kms.env` in the backup |
| Uploaded files | `~/.local/share/amigo-kms/storage` | `storage/` in the backup |
| Models (~12 GB) | Hugging Face cache, `~/muniflow/models` | downloaded again: `deploy/pc/fetch_models.py` |

The backup contains secrets and personal data: copy it directly to the new PC (scp / USB), never to git or a shared
drive, and delete the copies once the new PC works.

## 1. On the old PC

```bash
cd ~/amigo-kms && git pull && bash deploy/pc/backup_pc.sh          # -> ~/amigo-backup-<date>
scp -r ~/amigo-backup-<date> <user>@<new-pc>:~/
```

Make the backup right before the switch (later changes on the old PC would be lost). Stop ingestion first if you
like: `systemctl --user stop amigo-kms-worker`.

## 2. On the new PC (Ubuntu, NVIDIA driver installed, user with linger: `sudo loginctl enable-linger $USER`)

```bash
sudo apt install -y git curl openssl python3.12 ffmpeg clamav-daemon     # ffmpeg: voice formats; clamd: uploads
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone git@github.com:salmanabuawad/amigo.git ~/amigo-kms
RESTORE=~/amigo-backup-<date> bash ~/amigo-kms/deploy/pc/install_pc.sh   # same secrets, data and files
~/.local/share/amigo-kms/venv/bin/python ~/amigo-kms/deploy/pc/fetch_models.py
```

### The language model (llama.cpp)

Install a CUDA build of llama.cpp's server as `~/.local/share/amigo-kms/llama/llama-server` (release archive from
https://github.com/ggml-org/llama.cpp/releases, its `.so` files in the same folder, or build it with
`-DGGML_CUDA=ON`), then:

```bash
systemctl --user enable --now amigo-kms-llm        # Gemma 4 E4B on 127.0.0.1:8081, alias gemma-4-e4b
curl -s 127.0.0.1:8081/v1/models
```

`kms.env` keeps `MKS_LLM_BASE_URL=http://127.0.0.1:8081/v1` and `MKS_LLM_MODEL=gemma-4-e4b`.

### Speech-to-text on the GPU (a card with ≥ 10 GB)

In `~/.config/amigo-kms/kms.env`: `MKS_WHISPER_DEVICE=cuda`, `MKS_WHISPER_COMPUTE_TYPE=int8_float16`, then
`systemctl --user restart amigo-kms-api` (≈ 0.5 s per spoken question instead of ≈ 3 s on the CPU). Leave
`MKS_WHISPER_GPU_MODELS` empty there; the old 6 GB PC uses `MKS_WHISPER_GPU_MODELS=he` (only the Hebrew model fits
next to the language model; the other languages run on the CPU).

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
     -d '{"question":"איך נרשמים לקופת חולים?","language":"he","mode":"voice"}'
```

Then open https://amigo.kortexd.com on a phone (mayor's welcome, a spoken question) and the admin portal at
https://amigo.kortexd.com/admin (same administrators and passwords as before).
