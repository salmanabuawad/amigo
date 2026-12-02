# AMIGO review update — 2026-12-03

## Changes
- Normalized the active 375-record fair corpus, retaining qualifications and separate source metadata. Added service catalog and review queue. Two conflicting records have safe interim summaries; originals retained for review, not import.
- Local language detection and explicit language locking; answer language checks and one retry. Per-turn automatic voice detection when not locked.
- Batched keyword and document-frequency SQL; complete curated evidence loaded in a batch; configurable character budget; timing logs for rewrite, retrieval, generation and audit. The model audit is retained. No reviewed FAQ fast path or independently verified translations are implemented yet.
- Graph rebuilt from the active import corpus. Replaced radial visualization with a responsive HTML service tree. Sources distinguished by actual backend retrieval vs audited citation event; partial sources marked; contacts shown only from cited non-partial records. No booth numbers inferred.

## Offline checks
- Python compileall: passed.
- Import dry-run: 375 unique records, passed.
- Normalization idempotence, limitations included, two conflict records isolated: passed.
- Supplied 100 questions x six languages: 600/600 text-language detections correct. This is not an unseen test or answer-quality/STT evaluation.
- Graph: 375/375 mapped; 15 organizations including municipality and generic source, 65 services, 40 links; 335 records have unambiguous URL mapping. No live source-ID mappings in offline regenerated seed.
- TypeScript transpile syntax check of four edited files: passed. Full typecheck/browser build unavailable: npm offline cache missing zustand. PostgreSQL/pgvector integration tests and live AI/GPU latency not run (dependencies/services unavailable). No performance improvement measured on production.

## Deployment (staging first)
1. Back up existing project, database and knowledge source configuration. Merge the source files, not production secrets. Review changes against the deployed commit.
2. Install Python project dependencies and run pytest with PostgreSQL/pgvector fixture. In web/resident run `npm ci && npm run build`; ensure generated resident assets and chat entrypoint are deployed together. Archived static assets are from original handover and are NOT the new frontend build.
3. Run `python deploy/tools/import_fair_kb.py --dry-run` from project root. Import via `python deploy/tools/import_fair_kb.py --url http://127.0.0.1:8125` after reviewing the review queue. Verify ingestion jobs, re-embedding, document versions, retirement of superseded records and approvals before serving new evidence. Do not auto-approve partial records. Check that old conflicting records cannot remain active.
4. Run `python deploy/tools/build_knowledge_graph.py --url http://127.0.0.1:8125 --upload` after checking live source mappings and backing up any custom graph configuration. Restart services according to existing deployment procedure.
5. Run the full multilingual evaluation, manually verify factual answers against official sources (especially the partial and conflict records), test mobile/kiosk and voice, and compare p50/p95 timing by stage. Rotate weak admin credentials reported in handover. No live deployment was performed here.

## Known limits
Source summaries were structurally improved but not independently re-researched. 115 records remain classified partial. Actual production performance, STT accuracy, answer correctness and browser rendering remain unverified. The service catalog has empty translation objects; do not represent them as reviewed translations. The previous historical research corpus is preserved, not the active import source.
