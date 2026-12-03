# Rights providers (2026-12-03)

The resident app's map shows which body provides what a resident asks about: AMIGO NETANYA in the centre, the major
providers around it, and, for a question, the way AMIGO → provider → entitlement.

## Sources (only these)
| File | Received | Used for |
|---|---|---|
| `AMIGO_RIGHTS_PROVIDERS.json` → `mks/data/rights_providers.json` (verbatim) | 2026-12-03 | the registry: 15 public providers, 7 Netanya departments, 6 supporting organizations, parent–child relations, services summaries |
| `AMIGO_FULL_CORPUS_REVIEW.zip` (`amigo_qa/domains.json`, `questions.json`) → `mks/data/rights_questions.json` | 2026-12-03 | the 15 rights domains (ids and names as given) and the 2,583-question bank: domain, category, responsible/additional organizations, related service, official reference URLs and their check status |

`mks/data/rights_domains.json` adds what neither file has: which registry providers serve each domain (every entitlement
is an exact phrase of the provider's `services_summary_he`, checked at start-up), how the bank's organization codes map
to registry providers, and routing words for questions the bank does not match (e.g. Russian, which the bank lacks).
Rebuild the bank index with `python deploy/tools/build_rights_index.py <unzipped amigo_qa folder>`.

## Routing a question (`POST /api/public/rights-providers/route`)
1. The question bank (TF-IDF over its five languages): a close match (≥ 0.55) gives that question's domain and its own
   organizations — the responsible one *grants*, additional ones *assist*; the entitlement is the bank's related service
   when its research verified it, else the registry phrase. An open "what am I missing" question (category PRO) shows the domains.
2. Otherwise the domains' routing words → the domain's linked providers.
3. Otherwise, a weaker bank match counts only when 3 of the 5 nearest questions agree on the domain.
4. "What rights do I have?" → the 15 domains, as buttons; no organization is lit.
5. Nothing matched → nothing is highlighted. The answer's words are tried only when the question matched nothing.

Organizations the registry does not have (courts, employers, banks, …) and responsible organizations the bank marks
`unverified` are never mapped to a provider. Supporting organizations (e.g. the Population Authority, the Jewish Agency)
only ever *assist*, and they are not drawn on the map.

## Governance
* Routing is guidance, not eligibility: the map always says so, and that provider details are not verified.
* `verification_status`, `official_source_url`, `verified_at` stay as given (pending / null); "verified" requires both an
  https source and a date. The bank's `independent_verification_date` (null for every question) is passed on as is.
* Translations: local model only (`POST /api/admin/rights-providers/translate`), cached per Hebrew text, kept only when
  written in the target alphabet with no Hebrew letters; administrators edit and approve them (approved ones are never
  overwritten). Without one, English is shown, then Hebrew. Amharic needs a native speaker's review.
* Admin portal → Assistant → **Rights providers**: add, edit, disable organizations; link organizations to domains
  (role grants/assists, entitlements quoted from the summary); routing words; translations; export as JSON. Every
  change is in the audit log.

## Tests
`tests/test_rights.py`: the files' consistency, the corpus domains, the three routing examples of the request, bank
matches with their own organizations, supporting bodies only assisting, weak matches routing nowhere, general
questions, keyword routing in six languages, admin rules and translations.
