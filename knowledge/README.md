# AMIGO Netanya — curated knowledge base, 2026-12-02

This is a new, import-ready editorial dataset, not a complete official document archive or a verified production release. It contains 39 Hebrew records (38 based on official sources; one supplementary Kol Zchut record), 11 topics, source URLs and a mapping to the existing 100 distinct evaluation questions (600 language variants). Three records were reviewed against readable page content; other records use available indexed excerpts and must be checked against the complete publication before approval. The `candidate_answer` classification is an editorial estimate, not measured answer accuracy. Summaries are not verbatim official evidence. The original publication takes priority; a reviewer must verify applicability, dates, exceptions, amounts and contact details.

## Import
From the updated application root, with its existing API, PostgreSQL/pgvector, worker and local models running:

```bash
python deploy/tools/import_curated_kb.py --url http://127.0.0.1:8125 --register-originals
```

The script prompts for the admin password. It uploads two files using the native JSONL connector and optionally registers separate direct official URL sources for daily sync. The default does not upload the secondary tax record (`--include-supplementary` is opt-in after checking it against legislation). No existing sources are deleted; do not run `olim_sources.py --replace` afterward, because it removes sources outside its own list. The API returns upload/job status, not successful indexing. Check the worker's sync results, original document completeness and approval queue. If gov.il is inaccessible, save the official page manually as PDF or HTML and upload it through the admin portal. Do not approve the summaries based only on a search excerpt. Summaries are deliberately authority level 6, with all changes requiring review and expiration on 2026-12-31; original sources have higher authority and a daily refresh. Review and refresh before expiration. The script is non-destructive and repeated identical uploads are reported by the existing API. No personal data is needed.

## Files
- `amigo-municipal.jsonl`, `amigo-national.jsonl`: official-source-derived candidate summaries, ready for review.
- `amigo-supplementary.jsonl`: non-government source, review separately.
- `source-register.csv`: source links and provenance.
- `question-coverage.csv`: every existing question with candidate evidence IDs or gap. Includes supplementary candidate evidence even though its import is opt-in.
- `coverage-summary.json`: counts, not an accuracy result.

## Release gate
Review all 39 records, fill partial and missing evidence, independently create expected answers including exceptions, then run all 600 language cases on the deployed system. Review each citation and unsupported claim. A response rate is not an accuracy rate. No production GO is claimed. The container could not fetch original sites directly (DNS/network unavailable); the government site also returned no readable full body in one web inspection. No live database, local embedding engine or production instance was available here. Only local JSONL integrity, source URL formatting, question mapping and Python syntax were validated. The original pages have not been imported into the live DB.
