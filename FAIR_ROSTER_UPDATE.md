# AMIGO NETANYA — 13-participant fair roster update

Source: the user-supplied flyer, preserved at `knowledge/fair-2026/participant-flyer.webp`. The image establishes the participant roster, not the correctness of individual rights, booth locations, or opening hours.

- Resident tree now shows only the 13 actual participant organizations at rest; relevant nonparticipant sources may appear in a separately labeled supporting-source branch. IDs 01–13 are internal identifiers, not booth numbers.
- Added 13 local logo crops from the supplied flyer. They are low-resolution reference assets; replace with approved high-resolution brand assets if available. Visible names are still translated text. No external image fetches.
- Corrected the full transport ministry label across the six graph languages and retained the old source-name alias for mapping.
- Rebuilt the fair routing index from the active 375-record corpus instead of the older partial list, and regenerated the seed/snapshot. 371 records belong to participants; four supporting records retained. All 65 service nodes and 40 cross-links are retained. No factual entitlement content or verification status has been changed in this update.
- Existing language detection and evidence safeguards remain unchanged.

## Validation
Offline checks: 375 unique normalized records, 200 previously missing limitations preserved, 600/600 supplied text language cases, 13 roster entries, six graph label languages, record ownership and local logo inventory. TypeScript syntax transpilation passed for the modified chart component. Full frontend build, live browser, speech, answer accuracy and GPU performance are not verified here. Existing archived static assets are not the new build.

## Deploy
Use staging first. Follow `REVIEW_UPDATE.md` for backend, knowledge ingestion and integration checks. From `web/resident`, run `npm ci && npm run build`. Deploy generated resident assets and chat HTML together. Back up the current graph setting, then run `python deploy/tools/build_knowledge_graph.py --url http://127.0.0.1:8125 --upload` on the deployment environment to refresh live source mappings and replace the previous graph setting. This intentionally replaces the saved graph configuration: review custom edits before uploading. Confirm all 13 participants appear on idle, supporting branches are explicitly labeled, and multilingual labels and source-driven highlighting work on the kiosk. No live changes have been made.
