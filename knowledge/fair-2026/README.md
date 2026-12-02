# AMIGO Netanya — clean knowledge base, fair edition
02 December 2026 | Event: 09 December 2026

Independent new corpus. No previous knowledge records were copied. Hebrew is the canonical language; the local model must answer in the visitor's language without changing amounts, dates or conditions. This is an editorial source-linked draft, not an official eligibility determination. Most sources were available only as indexed extracts; three records are based on the readable full student application page. All records require review. No personal data is included.

## Contents
- `knowledge/amigo-national.jsonl` / `amigo-municipal.jsonl`: ingestion-ready records, compatible with the existing curated importer format. Each record contains a question, substantive answer, caveat, official URL, responsible fair station, jurisdiction and pending review status.
- `knowledge/source-register.csv`: deduplicated official source register.
- `knowledge/review-queue.csv`: editorial checklist for agency representatives.
- `knowledge/fair-routing.json`: station routing by topic; event metadata only. Do not index as permanent rights policy or invent booth numbers. Exact booth locations require organizer confirmation.
- `knowledge/acceptance-tests-he.csv`: reference answers for testing; not independent gold-standard answers and not executed. Do not index this file.
- `knowledge/gaps.md`: outstanding verification needs; do not index.
- `deploy/tools/import_fair_kb.py`: adapted from the supplied AMIGO importer. New names isolate the clean sources from the older collections.

## Deploy
From the extracted folder, using AMIGO's Python environment:

```bash
python deploy/tools/import_fair_kb.py --dry-run
python deploy/tools/import_fair_kb.py --url http://127.0.0.1:8125 --register-originals
```

Requires httpx and admin credentials entered interactively. The second command creates/updates separate source groups, uploads the records, and queues the official URLs for ingestion. It does NOT delete prior data or approve any document. The application's actual API was not accessible here. Test on a staging database first. Review source sync outcomes; some gov.il pages may need authorized manual download and upload. The corpus is not a complete offline mirror of official pages. Never use failed downloads, search snippets or gaps as proof of unverified conditions.

## Clean cutover
1. Back up production knowledge and audit history.
2. Import to staging. Have responsible agency staff compare each record against the complete, current official publication and approve or correct it.
3. Check the actual ingested text and provenance (original URL must remain available to retrieval). Test retrieval for every record.
4. Disable old public knowledge sources from active retrieval only after verifying the new ones; preserve the backup. Do not use the old `--replace` script or delete resident records. The importer does not do this cutover automatically.
5. Run all original 600 multilingual tests and new scenarios against reviewed answers. Check translation, missing facts, stale dates, conflicting sources, privacy, and source attribution. The included new tests are Hebrew only; test the other five languages with human review.
6. Keep generation and retrieval local. Sync public sources before the event and revalidate affected records. If network fails, use the last approved local corpus with date labels, not live unverified information.
7. On the public kiosk, use nonidentifying clarifications only, never request ID numbers, account numbers, documents or passwords. Sensitive cases should be handled privately by relevant staff; immediate danger takes priority over eligibility advice. Reset all session data between visitors. These are implementation requirements, not proven features of this package.

## Release gate
Do not claim eligibility or payment without verified conditions; distinguish potential right from confirmed eligibility. No public launch until professional review, live ingestion, multilingual accuracy and kiosk privacy checks pass. The 82 draft records are not a count of verified rights or coverage of all possible questions.
