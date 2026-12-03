# Importing into AMIGO

1. Copy `knowledge/amigo-municipal.jsonl` and `knowledge/amigo-national.jsonl` to `knowledge/fair-2026/` in the AMIGO
   repository (same file names: the re-upload updates sources 30/32 record by record; unchanged records stay).
2. `python deploy/tools/import_fair_kb.py --register-originals` (admin password from AMIGO_ADMIN_PASSWORD or prompt).
   It uploads the records and queues every cited official page for ingestion (sources 31/33). It never deletes data.
3. Approve in the admin portal (Approvals) or with the approval script. Only records whose verification_status is
   `verified_official` or `partial` are in the import files; `knowledge/amigo-unverified.jsonl` must not be approved.
4. Rebuild the knowledge graph (admin → Knowledge graph → Regenerate) so new organizations/services appear.
5. Run `python deploy/tools/fair_acceptance.py run` and compare with `tests/test-results.md`.
