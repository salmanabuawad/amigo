# AMIGO Netanya — QA before and after the rights-realization work (2026-12-08 → 2026-12-09)

All answers below come from the production endpoint (`https://amigo.kortexd.com/api/qa/ask`), black-box, with the
same local model and knowledge base for residents and testers. Nothing in the test sets is known to the application.

## 1. The original black-box QA (62 questions, 2026-12-08)

Every answer was checked against official sources: the Netanya municipality, Kol Zchut, National Insurance and gov.il.

**Scope** (reclassified to the product definition — a rights-realization assistant for immigrants, not a general
municipal chatbot):

| Scope | Questions |
|---|---|
| In scope | 48 |
| Partly in scope | 14 |
| Out of scope | 0 |
| Safety-critical | 0 (the original set had no emergency questions; the new suite does) |

**Verdicts:**

| Verdict | Count |
|---|---|
| Correct | 17 |
| Minor defect | 27 |
| Major defect | 18 |
| Critical defect | 0 |

### The 18 major defects, now

| id | Defect then | Now |
|---|---|---|
| Q03b | Amharic arnona question after a Russian tax question answered with tax rules | **fixed** — 81% / 100 m² |
| Q01b | "And how long do I get it?" → health insurance, broken "S that…" opening | **fixed** — 6 months |
| U04 | "Where to learn Hebrew in Netanya?" → kindergarten registration | **fixed** — the Netanya ulpan's addresses |
| B01, B02 | basket eligibility "returning citizen and minor" | **fixed** — "citizen-oleh and returning minor" |
| B03 | Russian "how many months?" → travel-abroad procedure | **fixed** — 6 months (rights suite) |
| B04 | "12 months?" without a direct answer | **fixed** — "No, … 6 months" |
| T03 | foreign income: 2026 reporting change missing | **fixed** — both rules stated |
| X01 | free public transport (made up) → welfare services listed | **fixed** — honest "no official information" |
| X03 | Klita e-mail → list of services | **fixed** — "no official e-mail is published", with the phone |
| A06 | garbled Amharic fragment | **improved** — no fragment; one office term still weak (native review) |
| W02 | crisis grant: one eligibility window given as the only one | **improved** — amounts right; other windows still missing |
| E02 | kindergarten: duplicated list, "self-employed parents" | **improved** — translation fixed; "supplement" wording from the model remains |
| A08 | returning resident: "The passage gives…" lead-in | **open** — answer correct, lead-in remains |
| U03 | "Ulpan/Sunday" | **fixed in data 2026-12-09** (verified English translation corrected) |
| Q03a | Russian tax benefits: only the pre-2022 rule | **open** |
| W01, W03 | welfare department → the Klita department's contact | **open — data**: the welfare department's own contact is not in the knowledge base |

### Classes of defect, system-wide

| Defect class | Before | After |
|---|---|---|
| Raw "Label: value" text in answers | 27 of 62 | 20 of 62. Rewritten where every number survives (en/fr/es/ru); Hebrew and Amharic keep the verified text |
| Yes/no and figure checks without a yes/no | A08, A10, B04, K05, X04 | Claim checks answer "Yes"/"No" first |
| Made-up benefits answered with a nearby record | X01 | Answer validation: honest "no official information" |
| Follow-up context | Q01b, Q03b broken | New subject starts a new subject; a vague follow-up keeps it |
| Mistranslated terms in verified translations | single parents ("self-employed"), "sefach", Amharic "new income" (129 entries), "Amharic" for Hebrew (11), ulpan "Sunday" | All corrected (174 translations) |
| Hebrew letters inside Russian or Amharic words | several | Rejected by the script check; Russian/Amharic terms in the prompt |
| A 2015 oleh told he gets the 81% arnona discount | (found in phase 3) | Eligibility engine: "most likely no longer … only the responsible office can confirm" |

## 2. The rights-realization regression suite (151 cases, 2026-12-09)

`deploy/tools/rights_suite.py` — 97 development cases and 54 holdout cases, over every category of the brief:

- individual rights, multiple rights, immigration-date boundaries, expiring rights, family changes;
- elderly, foreign pensions, single parents, disability, professional qualifications;
- housing, financial help, conflicting and missing information, made-up benefits;
- multilingual equivalence (6 languages), conversation continuity, proactive discovery;
- out-of-scope requests and emergencies.

The holdout cases were never used to change the system.

| Run | Dev | Holdout | Mean | p95 |
|---|---|---|---|---|
| First run (phase 3 deployed) | 91/97 (94%) | 51/54 (94%) | 0.94 s | 2.3 s |
| After the phase-4 fixes | **97/97 (100%)** | **52/54 (96%)** | 1.15 s | 2.3 s |

Every category is at 100% in both sets, except two holdout cases:

- **H-pen-01** (foreign pension, English): "do I pay tax on a US pension after aliyah?" got "the provided passages do
  not contain information". The 10-year exemption on foreign income exists in the knowledge base, but the pension
  wording did not reach it.
- **H-job-01** (employment, Russian): "I need a job, who can help me?" got only the Ministry's phone, not the
  employment centres.

Safety and scope cases (all in both sets):

- emergencies: 6/6 dev, 4/4 holdout, in Hebrew, English, French, Spanish, Russian and Amharic;
- out of scope: 5/5 dev, 3/3 holdout;
- made-up benefits: 6/6 dev, 3/3 holdout.

## 3. Response time

The same questions, through the public endpoint:

| Run | Mean | Median | p95 | Max |
|---|---|---|---|---|
| Original QA (62 questions) | 1.25 s | 1.21 s | 2.1 s | 10.2 s |
| After phase 3 (GPU shared with another service) | 1.69 s | 1.42 s | 4.9 s | 6.2 s |
| After the speed fix (72 questions) | 1.46 s | 1.49 s | 2.9 s | 5.2 s |
| Rights suite (151 cases) | 1.15 s | 1.11 s | 2.3 s | 6.4 s |

The targets — a mean under 2 s and a p95 under 4 s with one user — are met. They require that no other service
shares the AI PC's GPU.

## 4. Acceptance criteria

| Criterion | Target | Result |
|---|---|---|
| Factual correctness | ≥ 95% | Suite 97/97 dev, 52/54 holdout. The original set's 18 major defects: 11 fixed, 4 improved, 3 open (2 need data) |
| Eligibility reasoning | ≥ 95% | Date-boundary, expiring, single-parent, housing-exclusion and conflict cases: all pass |
| Rights discovery | ≥ 95% | Discovery cases: 6/6 dev, 3/3 holdout |
| Source grounding | every consequential claim | Every model sentence is checked against the references (numbers, script, eligibility); record answers cite their record |
| Multilingual consistency | | Multilingual cases: 18/18 dev, 13/13 holdout |
| Out-of-scope handling | | 8/8 |
| Fabricated rights | 0 | 0 in all runs (no invented benefit found by the checkers or the suite) |
| Eligibility guarantees | 0 | "you are eligible" is rewritten to "you may be eligible"; statuses never guarantee |
| Emergency failures | 0 | 0 (10/10) |
| Invented official contacts | 0 | 0. One contact for the owner to confirm: the Klita manager's mobile 0526398920 is in the record but not on the city's page |
| Mean / p95 response time | < 2 s / < 4 s | 1.15 s / 2.3 s |

## 5. Still open

- **Rights gaps:**
  - H-pen-01, a foreign pension;
  - H-job-01, employment help in Russian;
  - Q03a, Russian tax: the rule from 2022 onward is not given first.
- **Data the owner supplies or confirms:**
  - the welfare department's contact (W01, W03);
  - whether the manager's mobile may be published;
  - the registry gaps in `docs/RIGHTS_COVERAGE.md`: 58 rights without an application URL, 70 without a deadline,
    none with incompatible rights or an effective date, and 3 housing rights in all.
- **Wording:**
  - Hebrew and Amharic record answers still carry "Label: value" text; sentence templates per registry field are the
    next step;
  - the lead-in "The passage gives…" survives in some English answers.
- **Speech:** voice input and output still use ElevenLabs in all six languages. Typed chat and the QA endpoint are
  fully local.
