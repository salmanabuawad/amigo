# AMIGO Netanya fair knowledge base: research brief for each research agent

Context: AMIGO Netanya is a local voice assistant for new immigrants (olim) in Netanya. It answers only from approved
knowledge records. On 9 December 2026 there is an immigrant-rights fair in Netanya (Miriam Stadium, 10:00–14:00) with
13 organization booths. The current knowledge base (v12) has 172 Hebrew records. We need ~140 more distinct,
substantive records, from official sources only, to reach at least 300.

Working folder: /home/sabuawad/amigo-kms/knowledge/fair-2026-complete/
- existing/provider_NN.txt: every existing record for each organization (id, category, question, url). Do NOT add a
  record for a service/question already covered there. If an existing record is wrong or outdated per the official
  source, write a corrected version (same id) to corrected/<agent>.jsonl with a `correction_note`.
- Write your NEW records to new/<agent>.jsonl, one JSON object per line, APPENDING each record as soon as it is done
  (so work survives interruptions). Before starting, read your file if it exists and continue from it.
- Write the official sources you used to sources/<agent>-registry.csv (columns: url,organization,title,type
  (page|pdf|form),accessed (date),access_result (full|partial|blocked),notes) and save downloaded official PDFs/forms
  to sources/docs/<agent>/ (official domains only; keep original file names; skip files > 20 MB).
- Write gaps/<agent>.md: services you could not verify, blocked pages, conflicting sources, missing amounts/dates.

## Official sources only
gov.il (incl. www.gov.il/he/departments/..., /he/service/..., /he/pages/...), btl.gov.il, netanya.muni.il,
taxes.gov.il / gov.il Israel Tax Authority, piba (gov.il population authority), taasuka.gov.il (Employment Service),
and other official Israeli government / municipal domains (e.g. kolzchut.org.il is NOT official: you may use it only to
find the official page, never as the evidence). Never use search-engine snippets as evidence: open the page or PDF.
Tools: WebSearch / WebFetch, or curl. gov.il sometimes blocks automated fetches: try the page, its PDF attachments,
the gov.il "service" page variant, and the English version; if it is still blocked, record it in gaps and move on.
Never invent anything. If an amount, date, phone or condition is not stated in the official source, write
"לא צוין במקור" (or leave the field empty) — do not guess. Mark conflicts between sources explicitly.

## One record = one genuinely distinct service or substantive resident question
No translations as separate records, no rephrasings of the same question, no splitting one answer artificially.
Good targets: a specific benefit, grant, discount, exemption, application procedure, appeal route, document
requirement, deadline, licensing step, program, or local Netanya service. Prefer what an oleh, returning resident,
elderly resident, family, student, person with disability, job seeker, entrepreneur, or medical professional would
actually ask at the fair.

## Record schema (Hebrew content; keep these exact field names)
{
 "id": "<AGENT>-001",                       // your prefix + running number; final ids are assigned at consolidation
 "title": "<the resident question>",
 "question": "<natural resident question in Hebrew>",
 "answer": "<accurate, practical Hebrew answer, 2-5 sentences, with the key figures; no guarantee of approval>",
 "eligibility": "<who is eligible>",
 "not_eligible": "<who is not eligible, if stated>",
 "exceptions": "<exceptions, if stated>",
 "documents": "<required documents>",
 "procedure": "<step-by-step how to apply, incl. online link if any>",
 "amounts": "<amounts / thresholds exactly as in the source, with the year they apply to>",
 "deadlines": "<deadlines, if stated>",
 "contact": "<phone / office / website as written in the source>",
 "netanya_specific": "<Netanya implementation (branch, office, local program) if any, else empty>",
 "effective_date": "<date the source gives for the rule (dd/mm/yyyy) or null>",
 "url": "<the official page or PDF the record is based on>",
 "supporting_evidence": "<a VERBATIM Hebrew passage (<= 300 chars) copied from that source that supports the core claim>",
 "source_access": "full_page" | "pdf" | "opened_passage",
 "verification_status": "verified_official" | "partial" | "unverified",
 "reviewed_at": "2026-12-02",
 "review_status": "pending",
 "provider": "<organization name exactly as in existing/provider_NN.txt header>",
 "provider_id": "<NN>",
 "organization": "<same as provider>",
 "booth": "<same as provider; exact booth numbers are not published>",
 "jurisdiction": "national" | "municipal:netanya",
 "category": "<one of: aliyah, basket, ulpan, welfare, health, education, tax, housing, medical, business, arnona,
              employment, transport, population, students, disability, elderly, family, community>",
 "language": "he",
 "question_ids": [], "partial_question_ids": [],
 "limitations": "<what the answer does not cover / when to check personally>",
 "text": "<question>\n<answer>\nזכאות: ...\nמסמכים: ...\nאיך מגישים: ...\nסכומים: ...\nמקור רשמי: <url>"
}
verification_status: "verified_official" only if you opened the official source and every factual claim (including
every number) appears in it; "partial" if some fields could not be confirmed (say which in limitations);
"unverified" if you could not open an official source (still record it in gaps; such records will be kept out of
public answers).

## Quality bar
- Every number in answer/amounts must appear in the source. Keep the year an amount applies to.
- Answers must be practical: what to prepare, where and how to apply, what happens next; and where the resident
  should go at the fair (the organization's booth).
- No personal data. No legal guarantees ("you are entitled" → "you may be entitled if ...").
- Work through your organizations' main services systematically (benefits, eligibility, amounts, exemptions, claims,
  appeals, documents, local Netanya contacts). Reach your target count with real substance; if the official sources
  genuinely run out, stop and document why in gaps.

## When finished, reply with a short report
Records written per organization (and how many verified_official / partial / unverified), corrections, blocked
sources, and the main gaps. Do not paste the records into the reply.
