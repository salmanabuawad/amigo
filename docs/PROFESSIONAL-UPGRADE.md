# AMIGO Netanya — professional upgrade (2026-12-02)

## Changes
- Resident app uses a sober municipal service design, text and microphone input, readable written answers, optional speech, explicit language selection, citations and supporting quotations. The mayor's welcome remains available, but is no longer forced on every visit. The illustrated avatar is not part of the main conversation screen. No official city logo was supplied; the new mark is a neutral placeholder.
- The same validated answer is used for chat and voice. Generate structured claims with an exact quote per claim, validate their numbering, quotation and numbers/contacts, then run a separate local-model review before publishing. Invalid model output fails closed. This is not a guarantee of factual correctness: model review can still err, and retrieval can miss relevant conditions.
- Only active, approved public evidence can reach the resident answer pipeline. Removed, expired, future-dated and stale translations are filtered. Unresolved conflicts block a definitive answer. Scheduled sources require a successful check of the **specific document version** within twice their sync interval; newly changed but unapproved versions are not used. Old annual Netanya tax orders are not used as current rules. Existing scheduled documents must be resynced after installation to populate the new `last_checked_at` field in version metadata. No new SQL columns are needed.
- Unverified live lookup is no longer used for public responses. Missing evidence, failed validation and conflicts are logged through the existing knowledge-gap mechanism. The general consumer API and admin preview are not migrated to the new resident answer contract in this revision.
- Source seed script adds direct links for municipal tax, national benefits, housing, student assistance, employment, and tax. Government pages blocked by automated access must be saved as full originals by an administrator, preserving source URL and applicable date, and uploaded to the existing manual collection. Do not ingest search snippets or AI summaries as authoritative evidence. Source URLs were checked via public search on 2026-12-02; the ZIP contains no running database or successful crawl of those additions.

## Deploy on the existing AI PC
1. Back up the existing code, environment and PostgreSQL database using the existing deployment procedure. Review the diff before copying the updated project. Do not replace your database or environment file.
2. Install updated package in the existing environment (`pip install -e .`). Restart API and workers using your existing service names. Verify your local model supports OpenAI-compatible JSON response format and sufficient context length; both calls use the configured per-language model, or default model. No cloud AI added.
3. Add/update source definitions (do not use `--replace`):
   ```sh
   python deploy/tools/olim_sources.py --url http://127.0.0.1:8125 --user admin --password "$AMIGO_ADMIN_PASSWORD" --policy significant
   ```
   This updates approval policy for these source definitions. Use a protected shell for credentials. Resync **all scheduled public sources** including those not covered by this seed tool; review pending documents in Admin → Approvals. A failed or blocked page needs an administrator's attention, not an AI-generated replacement.
4. Verify Admin → Knowledge Health (`/api/admin/knowledge/health`), review failures, missing index entries, stale sources and knowledge gaps. For government manual uploads, set an owner and review schedule; this version does not enforce manual source recertification automatically.
5. Run the regression suite with PostgreSQL/pgvector configured and a real local model evaluation before public launch. The two-pass answer contract trades speed and coverage for stronger safeguards. Measure actual latency and accuracy on your hardware.

## Knowledge base acceptance checklist
- Each key service has an official source and reviewed original document, not just a portal landing page.
- Record jurisdiction, eligible population, conditions/exceptions, benefit amounts, effective/expiry dates, required documents, application route, contacts and original source reference where available.
- Use distinct documents for distinct benefits. Preserve historical versions and review policy changes before publishing.
- Validate the same questions in Hebrew, English, Russian, French, Spanish and Amharic; compare material facts across translations.
- Review the existing 600 questions against authoritative answers. Add an expert-authored gold set containing correct conditions, missing evidence, outdated policy, false assumptions and cross-benefit number traps. Coverage is not accuracy.
- Release gate: no known critical incorrect eligibility decision, amount, deadline or application route in the reviewed gold set; all claims traceable to exact source evidence; human reviewer signs off on unresolved gaps and language quality. Never promise the system is 100% accurate.

## Test status in this environment
- `python -m pytest --noconftest -q tests/test_evidence_contract.py`: 6 passed (exact quote, unsupported cross-source figures, invented quote, pending/conflict, malformed response, menu-only evidence).
- `python -m compileall -q mks deploy/tools`: passed.
- `node --check mks/admin_ui/static/chat.js`: passed.
- Full PostgreSQL tests cannot run here: pgvector and pgserver dependencies unavailable. Chromium browser smoke test attempted but blocked by environment's navigation policy. No live server, live AI inference, microphone test or fresh 600-question evaluation was run. No production-readiness claim is made.
