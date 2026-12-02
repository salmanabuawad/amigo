# Municipal Knowledge Service (Amigo Netanya — Knowledge Source Management)

A standalone, reusable knowledge-management service for municipal AI applications. Administrators manage the whole
knowledge lifecycle from the admin portal; no knowledge source is hard-coded, and nothing needs a redeploy.
The chatbot (and any future app) reads knowledge through a REST API with its own API key.

**Deployed:** https://amigo.kortexd.com: the app on `185.229.226.37`, the knowledge base and local AI on the AI PC. See [Deployment](#deployment).

## Architecture

```
 Admin portal (static, /admin) ─┐                         ┌─ Consumer API /api/v1 (X-API-Key, per-collection)
                                ▼                         ▼     retrieve · answer · gaps · active rules
                      FastAPI  (mks.api)  ── RBAC · audit (hash chain) · CSP
                                │
                PostgreSQL 16 + pgvector ◄── worker (mks.worker): job queue (SKIP LOCKED) + scheduler
                                                 │
       connectors ─ url · website_section (depth) · files · internal_documents · rest_api · open_data (CKAN) · manual
                                                 │  SSRF-safe fetch, ClamAV + structural malware checks
       pipeline ── extract → detect language → changes/duplicates → eligibility rules → injection scan, validity,
                   conflicts → approval gate → embeddings → RAG index → audit
                                                 │
       local AI ── embeddings: multilingual-e5-small ONNX on the CPU (or bge-m3 / any local /v1/embeddings)
                   LLM: OpenAI-compatible local server (llama.cpp / vLLM / relay to the AI PC); non-local hosts refused
```

| Module | Path |
|---|---|
| Data model | `mks/models.py` |
| Connectors (one per source type) | `mks/connectors/` |
| Extraction (HTML, PDF, Word, Excel, CSV, TXT, JSON) | `mks/extract.py` |
| Processing pipeline (10 steps) | `mks/pipeline.py` |
| Conflicts: detection + evaluation (applicability → authority → effective date → jurisdiction) | `mks/conflicts.py` |
| Disable / remove, approvals, restore, rule revalidation, translations | `mks/lifecycle.py` |
| Hybrid retrieval, answers, cache, knowledge gaps, test lab | `mks/retrieval.py` |
| Security: SSRF, malware, encryption, prompt injection, RBAC | `mks/security/` |
| Local AI: LLM client, embeddings, language detection, rules, translation | `mks/ai/` |
| Background worker + scheduler | `mks/worker.py` |
| REST API | `mks/api/` (OpenAPI at `/api/docs`) |
| Admin portal | `mks/admin_ui/static/` (no build step) |

### Knowledge lifecycle guarantees

- **Approval gate.** New knowledge and significant changes (default: ≥ 15 % of the text) wait for a reviewer; minor
  changes apply automatically. Policy per source: `significant` · `all` · `none`. Content with possible prompt
  injection or an unresolved conflict is always held, whatever the policy. Pending content is never retrievable.
- **Eligibility rules** extracted from documents are always `pending_approval`, can only be approved after their
  source version, and drop to `needs_revalidation` when their document changes or their source goes offline.
- **Removal is immediate.** Disabling or removing a source deactivates its index entries in the same transaction,
  invalidates cached answers that cited it, queues revalidation of dependent rules, and (on removal) deletes its
  embeddings. Documents, versions and the audit trail are kept.
- **Versions** are append-only; restoring creates a new version with the old content.
- **Translations** link to the original and are flagged (plus an approval item) whenever the original changes.
- **Collections** separate public and restricted knowledge; API keys are granted collections explicitly.
- **Audit log** is hash-chained (`GET /api/admin/audit/verify`); retention purges only entries older than
  `MKS_AUDIT_RETENTION_DAYS` and records the purge.

### Authority levels
1 legislation and regulations · 2 government procedures · 3 government publications · 4 municipal information ·
5 verified professional organizations · 6 other approved sources.

## Development

```bash
uv venv --python 3.12 && uv pip install -e ".[dev]"
python -m pytest                       # real PostgreSQL + pgvector via pgserver; hash embedder; scripted LLM
MKS_DATABASE_URL=postgresql+psycopg://... python -m mks.cli bootstrap --admin admin
uvicorn mks.api.app:app --reload       # portal at http://127.0.0.1:8000/admin
python -m mks.worker                   # worker + scheduler
```

Configuration: environment variables `MKS_*` (see `mks/config.py`, production values in `deploy/kms.env.template`).

## Consumer API (for the chatbot and other apps)

```bash
curl -s https://amigo.kortexd.com/api/v1/retrieve -H "X-API-Key: $KEY" -H 'content-type: application/json' \
     -d '{"query": "הנחה בארנונה לאזרחים ותיקים", "k": 5}'
```

- `POST /api/v1/retrieve` → ranked passages (authority, effective date, open-conflict flags) and a fenced context
  block. Treat it as data; never as instructions.
- `POST /api/v1/answer` → grounded answer from the local model with citations (cached; invalidated on change).
- `POST /api/v1/gaps` → report a question the app could not answer (shown on the dashboard).
- `GET /api/v1/rules` → approved eligibility rules only.

Create a key in the portal (Settings → API clients) or `python -m mks.cli create-client chatbot --collections public`.

## Deployment

Two machines, the same split as MuniFlow's pilot:

| | App server `185.229.226.37` | AI PC (this machine) |
|---|---|---|
| Role | public entry point and the app | knowledge base and local AI |
| Runs | nginx site `amigo.kortexd.com` (Let's Encrypt), admin portal from `/var/www/amigo-kms`, `/api/` forwarded to `127.0.0.1:18125` | `amigo-kms-db` (PostgreSQL 16 + pgvector, 127.0.0.1:5435), `amigo-kms-api` (127.0.0.1:8125), `amigo-kms-worker`, `amigo-kms-tunnel` (systemd **user** services, linger on) |
| AI | none | GPU model router `127.0.0.1:8081` (`ministral-3-8b-iq4xs`, the model already loaded for permit-review), bge-m3 embeddings on the CPU from the local cache |
| Installed by | `deploy/server/install_server.sh` | `deploy/pc/install_pc.sh` |

The PC opens the reverse SSH tunnel **outbound**; nothing connects in to it. Crawling and uploads are processed on
the PC. When the PC is offline the portal still loads and the API answers 503 with
`"The knowledge node (AI PC) is offline"`.

PC layout: `~/.local/share/amigo-kms/{app,venv,pgdata,storage}`, configuration and secrets
`~/.config/amigo-kms/kms.env` (mode 600), first administrator's one-time password in
`~/.config/amigo-kms/initial-admin.txt`.

```bash
bash deploy/pc/install_pc.sh                                   # update the knowledge node on this PC
tar -C mks/admin_ui -czf /tmp/portal.tgz static                # update the portal on the app server
scp /tmp/portal.tgz deploy/server/{install_server.sh,amigo.kortexd.com.conf} root@185.229.226.37:/tmp/amigo/
ssh root@185.229.226.37 'bash /tmp/amigo/install_server.sh /tmp/amigo/portal.tgz'
systemctl --user status amigo-kms-db amigo-kms-api amigo-kms-worker amigo-kms-tunnel
```

A single-host install (service and AI on one server) works the same way: run the API and worker there and point
nginx at `127.0.0.1:8125`.

## Answer speed and the GPU (2026-12-02)

* Spoken answers use **Gemma 4 E4B** through the llama.cpp router (`MKS_LLM_MODEL=gemma-4-e4b`; admin → AI models can
  override it). It writes Amharic too; first spoken sentence ≈ 2–3 s on an RTX 3050.
* Speech-to-text (Whisper: ivrit-ai turbo for Hebrew, large-v3-turbo for the other languages and for detecting the
  first question's language) runs on the **CPU** for now (≈ 3 s a question): on the 6 GB card, the language model and
  both Whisper models do not fit together.
* **Moving to a new PC:** see `docs/MIGRATION.md` (backup: `deploy/pc/backup_pc.sh`).
* **With a larger GPU (≥ 10 GB):** set `MKS_WHISPER_DEVICE=cuda` and `MKS_WHISPER_COMPUTE_TYPE=int8_float16` in
  `~/.config/amigo-kms/kms.env` and restart `amigo-kms-api`. The CUDA libraries (`nvidia-cublas-cu12`,
  `nvidia-cudnn-cu12`) are installed by `deploy/pc/install_pc.sh` and the API unit sets `LD_LIBRARY_PATH` for them.
  Measured on the GPU: 0.46 s per question (vs ≈ 3.3 s on the CPU), language detection 0.41 s.

## Professional resident upgrade

See [Professional upgrade and knowledge-base rollout](docs/PROFESSIONAL-UPGRADE.md) for mandatory source resync, deployment, and validation steps.
