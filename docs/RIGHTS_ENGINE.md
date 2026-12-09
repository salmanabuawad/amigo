# AMIGO rights-realization engine — components, deployment and rollback

AMIGO Netanya is a rights-realization assistant for new immigrants (מערכת חכמה למיצוי זכויות לעולים חדשים בנתניה),
not a general municipal chatbot. The owner's brief of 2026-12-08 was implemented in four phases on top of the
existing pipeline (same React apps, same local model, same knowledge base, no cloud AI).

## Components

| Component | Where | What it does |
|---|---|---|
| Emergency safety layer | `mks/scope.py` (`emergency`) | Before anything else: an obvious emergency in any of the six languages gets 101 / 100 / 102 / 118 — never a referral to the integration department, never medical advice |
| Out-of-scope handling | `mks/scope.py` (`municipal_service`) | A general municipal request that names no immigrant right (streetlight, garbage, parking fine…) gets AMIGO's purpose and the municipal hotline 106 |
| Resident Rights Profile | `mks/profile.py` (`build`) | What the resident said about themselves in this conversation (aliyah date, age, family, children, origin, housing, work, single parent, disability…), re-read every turn, never stored |
| Proactive discovery | `mks/profile.py` (`checklist`, `offer`, `picked`) | A situation description gets a numbered checklist of the rights that fit, most urgent first; a number picks one; after an answer, up to two more rights are offered once |
| Structured rights registry | `mks/data/rights/*.json`, `mks/registry.py` | 83 verified rights records; exported in the brief's field names at `GET /api/admin/rights-registry`; nothing invented |
| Coverage matrix | `docs/RIGHTS_COVERAGE.md` (`python -m mks.registry`) | Rights per domain A–G, missing fields, translation coverage |
| Deterministic eligibility | `mks/eligibility.py` | POTENTIALLY / LIKELY_ELIGIBLE, NOT_ELIGIBLE_UNDER_IDENTIFIED_RULE, ADDITIONAL_INFORMATION_REQUIRED, OFFICIAL_DETERMINATION_REQUIRED, ALREADY_UTILIZED, APPLICATION_DEADLINE_PASSED — from the record's rules and the resident's words, never the model; an ended period is answered "most likely no longer" |
| Answer validation | `mks/llm.py` (`covers`), `mks/conversation.py` | A question asking whether a benefit exists that names no known subject is checked against the chosen references first; a made-up benefit gets an honest "no official information" |
| Multilingual consistency | `mks/data/rights/i18n/*.json`, `mks/llm.py` prompt terms, `mks/script_check.py` | Verified translations of every record field; fixed terms per language; a word mixing Hebrew with another script is rejected; Hebrew weekdays translated, not dropped |
| Plain sentences | `mks/llm.py` (`rephrase`) | Form-like record sentences rewritten as plain sentences (en/fr/es/ru) only when every number survives; else the verified text |
| Conversation log | `mks/chat_log.py`, portal → Conversations | Every resident question and answer, 90 days, `audit.read` only |
| External QA | `/api/qa/ask`, `/api/qa/health`, `/test` | The production pipeline for black-box evaluators; GET by URL or POST JSON; rate-limited, not indexed |
| Regression suite | `deploy/tools/rights_suite.py`, `rights_suite_cases.py` | 151 black-box cases (97 dev, 54 holdout) over every category of the brief |
| Knowledge-base check | `deploy/tools/kb_eval.py` | In-process answer check (81 cases), run after every change |

## Where it runs

* **AI PC** (primary node): `~/.local/share/amigo-kms` — systemd user services `amigo-kms-api`, `amigo-kms-worker`,
  `amigo-kms-db` (PostgreSQL on 5435), `ollama`, `amigo-kms-tunnel` (to .37 port 18125).
* **RunPod** (fallback node, a live copy of the AI PC's database — docs/NODE_SYNC.md): `/root/node.sh start|stop|status`,
  tunnel to .37 port 18126 (and the AI PC's database at .37 127.0.0.1:15435).
* **Web server .37**: nginx `amigo.kortexd.com` (cluster: PC primary, pod backup; `amigo-node status|use pc|use pod`),
  the static resident app and portal in `/var/www/amigo-kms/static`, the QA gateway `amigo-qa-tunnel` (localhost only).

## Deploying a change

1. On the AI PC, in the repository:
   ```
   .venv/bin/python -m pytest -q tests
   ```
2. Check the answers with the in-process knowledge-base check (with the service's environment):
   ```
   cd ~/.local/share/amigo-kms && (set -a; . ~/.config/amigo-kms/kms.env; set +a; PYTHONPATH=$HOME/amigo ./venv/bin/python $HOME/amigo/deploy/tools/kb_eval.py)
   ```
   Only the known variable cases may fail.
3. Install on the AI PC: `bash deploy/pc/install_pc.sh` (restarts the API; the site falls back to the pod meanwhile).
4. Install on the pod (a change that adds a table or column: the pod FIRST, then the AI PC — docs/NODE_SYNC.md): copy `~/.local/share/amigo-kms/app` as `app.tgz` to `/root`, unpack to
   `~/.local/share/amigo-kms/app`, `uv pip install` it into the venv, then `bash node.sh stop`, **wait until PostgreSQL
   has stopped**, and start detached: `TUNNEL=on TUNNEL_PORT=18126 setsid nohup bash node.sh start &`. (Starting while
   the database is still shutting down leaves the node down.)
5. Web app / portal changes: `cd web/resident && npm run build`, then copy the new `resident/assets/*` first and
   `chat.html` / `app.js` last to `/var/www/amigo-kms/static` on .37.
6. Verify from outside: `https://amigo.kortexd.com/api/qa/health` (both nodes: add the cookie `amigo_node=pc|pod`),
   then the regression suite: `python3 deploy/tools/rights_suite.py`.

## Rollback

The data changes are additive (one new table `chat_log`; registry records only gained optional fields), so an older
application version runs on the same database.

* **One change:** `git revert <commit>` and redeploy (steps 3–6).
* **To a known-good version:**
  ```
  git checkout <commit> -- mks deploy/pc && bash deploy/pc/install_pc.sh
  ```
  Then the pod (step 4), then commit the revert. Rollback points, newest first:
  | Commit | Contents |
  |---|---|
  | `4e5c708` | speed |
  | `b5fae14` | phase 3: eligibility, registry |
  | `b9e466d` | plain sentences |
  | `48ca209` | phase 2: profile, discovery, validation |
  | `00a10d8` | phase 1: safety, scope, QA fixes |
  | `edcbb8d` | QA API, conversation log |
  | `17074e1` | before the rights-engine work |
* **One node only:** `amigo-node use pc` or `amigo-node use pod` on .37 sends all traffic to the other node while
  one is rolled back.
* **nginx:** every config change keeps a backup in `/root/amigo.kortexd.com.bak-*` on .37.
  ```
  cp <backup> /etc/nginx/sites-available/amigo.kortexd.com && nginx -t && systemctl reload nginx
  ```
* **The QA gateway** (if not wanted):
  ```
  rm /etc/nginx/sites-enabled/amigo-qa-tunnel && nginx -t && systemctl reload nginx
  ```
  The quick tunnel service is not installed.
* **The mayor's welcome:** previous recordings are kept as "retired" in the portal (Mayor's welcome) and can be
  re-published there.

## Known limits (2026-12-09)

* Raw "Label: value" record text remains where the plain-sentence rewrite could not keep every number, and in Hebrew
  and Amharic. Sentence templates per registry field are the next step.
* Registry gaps to fill from official sources (see `docs/RIGHTS_COVERAGE.md`):
  * 58 rights have no application URL;
  * 70 have no application deadline;
  * no right has incompatible rights or an effective date;
  * housing has 3 rights.
* Data for the owner to supply or confirm:
  * the welfare department's own contact;
  * whether the Klita manager's mobile number may be published.
* Speed targets (mean < 2 s, p95 < 4 s) are met when the GPU is not shared with another service.
