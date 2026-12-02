# AMIGO — release readiness update (2026-12-03)

Based on AMIGO_NETANYA_FAIR_13_UPDATED.zip. The latest corpus and participant roster are preserved.

## Implemented
- Added a 375-row source review queue, sorted with two conflicts first, then 113 other partial records, then 260 previously labeled verified. Each row includes the canonical text hash, source URL, question, limitations and reviewer fields. Existing verification labels are not independent certifications.
- Added 600 staging test cases (existing supplied questions, not an independently authored or verified benchmark). Expected factual answers and source fields deliberately blank pending review. Legacy fact hints may be wrong; not used for automatic factual scoring.
- Added a staging-only evaluation tool that records answer, citations, detected language and timing, rejects missing/mismatched citations and clear language errors, and never equates an automatic check with factual correctness. Gate requires all 600 manually approved answers and current corpus review. This is an operational checklist, not a cryptographically authenticated approval system.
- Fixed nonstreaming chat to return only audited sources, not retrieval candidates. Audited partial records retain the under-review indicator. Full integration tests still required.
- Official-source spot check notes for four records. No new eligibility facts added or approvals granted.

## Run locally on staging
From project root:
```
python tests/offline/review_checks.py
python tests/offline/release_checks.py
python deploy/tools/import_fair_kb.py --dry-run
python deploy/tools/release_gate.py inventory --out release_qa
python deploy/tools/release_gate.py run --out release_qa --limit 6
```
Inventory overwrites empty review templates; preserve completed reviews before rerunning it. A full run (omit --limit) requires an isolated authorized staging test configuration for rate limits, not a public rate-limit bypass. Run overwrites live-results.jsonl; archive any previous run first. Review every answer against current official sources, including safe clarification and unknown cases. Fill factual_decision=pass only when correct, complete and appropriately qualified; record reviewer, date and evidence. Review each corpus row and fill decision=approved only if current evidence supports it. Resolve or replace rejected records and regenerate/retest. Run `python deploy/tools/release_gate.py gate --out release_qa` after completion. A missing review file is a failed/not-run gate. Never deploy based solely on passing language detection.

## Other mandatory release checks (not run here)
- Rotate administrator credentials and JWT secret on server, verify local-model-only configuration and no sensitive public logs.
- Verify high-resolution official logos with organizer, replace low-resolution local crops. Do not use unverified or invented logos.
- Build frontend using npm ci and npm run build; test all six languages and participant tree on mobile and kiosk.
- Verify speech recognition and actual language switching, TTS, short ambiguous follow-ups, concurrent load and session reset. Ensure mic and transcript clear on reset; test network failure and recovery.
- Benchmark p50/p95 on actual GPU, including STT/TTS. Targets remain 5 seconds for complex answers, 0.5 seconds for reviewed FAQ response; not established. Do not skip evidence audit to meet timing.
- Reviewed multilingual FAQ fast path remains pending; no unreviewed answer caching enabled.
- Full rehearsal and sign-off before production.

Offline tests completed: 375 record validation, 600/600 supplied text language checks, 13-participant roster, 7 release checker tests and Python compileall. No live answer tests, browser build, voice benchmarks or deployment were performed here.
