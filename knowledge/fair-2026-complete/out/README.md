# AMIGO Netanya — rights fair knowledge base (complete)

Fair: 9 December 2026, Miriam Stadium, Netanya, 10:00–14:00. 13 organizations. Built 2026-12-03.

- **375 distinct records** (target 300): 172 from v12, 203 new from six research passes
  over official sources (gov.il, btl.gov.il, netanya.muni.il, health.gov.il, taasuka.gov.il, sba.org.il), 3
  corrected. No duplicates (exact and near-duplicate question check). Every new record cites an official page or PDF
  and carries a verbatim supporting passage; numbers were checked against the source.
- Verification: Counter({'verified_official': 260, 'partial': 115}). No unverified records are in the import files.
- All records remain **pending professional review** by the organizations (review-queue.csv). Conflicts between
  official sources are stated in the answers, not resolved silently.
- Hebrew is the canonical language. Machine translations (local model, not professionally reviewed) for the five
  other languages are in `multilingual/` — every row's numbers match the Hebrew and the text is not left in Hebrew,
  otherwise the row is marked failed_check:
- en: 375 rows, 347 passed the number/language checks
- es: 195 rows, 176 passed the number/language checks
- fr: 375 rows, 342 passed the number/language checks
- AMIGO answers from the Hebrew record in the visitor's language; the translations are for review and display.
- No personal data. Booth numbers/locations are not verified and are not stated anywhere.

## Contents
- knowledge/all-records.jsonl — consolidated records; new-records.jsonl; corrected-records.jsonl;
  amigo-municipal.jsonl / amigo-national.jsonl (import files); amigo-unverified.jsonl (do not approve)
- multilingual/records-<lang>.jsonl — machine translations
- sources/source-registry.csv; sources/docs/ — official PDFs and forms downloaded during research
- tests/acceptance-tests.csv; tests/test-results.md / .jsonl
- reports/organization-coverage.md; reports/missing-information.md; reports/review-queue.csv
- IMPORT.md; tools/ (consolidate, translate, acceptance, package, import)

## Acceptance test results
Not run yet.
