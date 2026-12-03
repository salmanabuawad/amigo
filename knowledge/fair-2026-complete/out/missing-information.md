# Missing and conflicting information

Collected from each research pass. Nothing here is used as evidence; these are open questions for the organizations' professional reviewers.

## Conflicts between official sources (top priority)

- FAIR-038 (Tax Authority): last arrival date for the 2026 temporary order — 31.12.2026 (circular 7/2026, form 116ע, 02.08.2026 notice) vs 10.02.2027 (service page, olim guide updated 01.11.2026). Both stated.
- FAIR-139 (Transport): senior fares — NII page 'free from 67 with the Zahav profile' vs Transport Ministry page (09.09.2026) '50% from 67 (men) / 62 (women), free from 75'. Both stated.

## Research pass ALY

# ALY gaps: משרד העלייה והקליטה (01), אגף קליטה עירוני (05), קליטה מיטיבה (13)

Accessed 2026-12-02. gov.il blocks curl/WebFetch (Cloudflare 403). Pages were read in the in-app browser, and BlobFolder PDFs were downloaded with curl. netanya.muni.il was read with curl. Its contact widgets (phones, addresses) load through JavaScript, so those were read in the browser.

## Amounts not verified (records marked partial)
- ALY-005, salary participation for employers: the amount is in "לוח 13: סיוע מקרנות לקידום העסקה", which was not opened.
- ALY-010, licensing exam fee and notarized translation refunds: amounts are in tables 18 and 12א', which were not opened.
- ALY-016, lone-soldier monthly grant: the only linked table (soldiers_procedures/11.186.pdf, table 20) has an effective date of 01.01.2016 and shows 540 / 352 NIS. It may be outdated. Confirm with MOIA.
- ALY-018, הבטחת קיום לנתמכים: the amounts table ("לוחות הסיוע בהבטחת קיום לנתמכים") was not opened.
- ALY-027, קליטה מיטיבה languages: the language list comes only from tender 19/2023 (requirements on the operator). There is no public notice of which language is available at the Netanya center.

## Conflicts and oddities
- MOIA Netanya branch (gov.il/he/government-service-branches/aliyah_and_integration_netania): the branch list shows the label "לא פעיל זמנית" with no explanation. The branch page also says there is no public reception on Wednesday 09.12 (written in the source as "09.12.206"), which is the fair day.
- MOIA employment centers (employment_centers, list_of_employment_centers): the pages still list a Netanya branch (Pinsker 18) but say "מרכזי התעסוקה לא פעילים עד להודעה חדשה". The record reports them as inactive.
- Lawyers' licensing prep courses: "לא ייפתחו במחזור הקרוב" (update of 05.10.2026).

## Missing details
- The address of the Netanya and Sharon מעלו"ת business center is not stated. The source only lists the cities it serves.
- קליטה מיטיבה Netanya center: no address, reception day or hours are published. The source says only that social workers hold reception once a week at MOIA offices.
- Netanya municipal Russian and French centers: no address or reception hours, only phone numbers.
- Beit Hayedidut: no street address or hours, only "שכונת דורה".
- Netanya ulpan: no course start dates or costs.
- Netanya municipal events: no current event calendar is published.
- YAEL and PELE in Netanya: the list of participating schools is not published.

## קליטה מיטיבה: what exists
- Official sources found: gov.il/he/pages/klitametiva (the main program page, updated 11.10.2026), gov.il/he/pages/klitametiva-partners, MOIA tender 19/2023 (PDF, 44 pages), and short mentions in the new-olim rights guide and on the welfare unit page.
- No Netanya municipality page or program called "קליטה מיטיבה" was found. A site search and a web search of netanya.muni.il returned nothing. The program is national (MOIA, operated by עמותת בעצמי), and Netanya is one of its 17 centers in the Center district.
- 10 records were possible from the main page, the partners page and the tender. Further splitting would repeat the same content.

## Not done or skipped to avoid duplicates
- No corrections were made (corrected/ALY.jsonl is empty). The existing records FAIR-001..010, 125, 126 and 164/165 were not re-checked field by field, because only their questions and URLs are in existing/.
- Income support for olim in general is not repeated because FAIR-010 covers it. ALY-012 covers only the single-parent amounts.
- Municipal arnona discounts for olim already exist (FAIR-032..035). Senior clubs exist (FAIR-030), as does secondary-school "מעטפת" support (FAIR-031).
- Topics owned by other agencies were left to other agents even though the MOIA guide mentions them: tax benefits, customs, health insurance, driving licence, and degree evaluation (FAIR-164/165).

## Research pass BTL

# BTL agent gaps (ביטוח לאומי provider 09; מינהל רווחה עירוני provider 06) - 2026-12-02

## Blocked sources
- gov.il (Ministry of Welfare / molsa) pages return HTTP 403 to both curl and WebFetch, e.g.
  https://www.gov.il/he/service/grant-for-essential-needs-for-people-in-need-new (מענק לנזקקים עבור צרכים חיוניים) and the
  national food-security initiative (ביטחון תזונתי / כרטיס נטען). No record was written for these national services.
  Kol Zchut and the press give conflicting card amounts (350 NIS vs 500 NIS); this is unverified and was not used.
- netanya.muni.il loads unit phone numbers, fax numbers and reception hours through JavaScript templates
  ({{AllDetails.Phone1}}), so direct phone numbers of most welfare units (the regional teams, the olim unit, מוקד מגן,
  the family-therapy station, מרכז הילה, the homeless unit) could not be captured. Addresses and activity hours were captured.
  Records refer to the municipal hotline 106 (shown in the site header) instead.

## Unverified / incomplete items
- BTL-003 (mobility, olim): the monthly mobility allowance and standing-loan amounts are not stated on the pages used. The form
  bl/8220 does not say which district health office serves Netanya (the Central district office in Ramla is listed, but the
  Netanya mapping is not stated).
- BTL-004 (income support): amounts for ages 55+ were not extracted.
- BTL-005 (long-term care): the number of weekly care hours per level was not stated, except the level-3 example (17 hours).
- BTL-008 (old-age income supplement): the page's worked examples use illustrative figures. Only the stated thresholds were used.
- BTL-015 (elderly counselling, Netanya): the counselling departments page gives phone 09-8892575 and fax 09-8602794. The
  Netanya branch page lists 02-6709857 as the service's phone. Both are recorded. Hours differ between the pages.
- BTL-026 (מרכז הילה): the page lists activity hours as Thursday 8:00-16:00 only. This looks partial, so confirm by phone.
- BTL-027 / BTL-020: the advice to call the police in immediate danger is general advice, not page content (flagged in limitations).
- BTL-032 (הדרך החדשה, Ethiopian olim): the page says the program runs "עד לשנת 2020", so it may be outdated. Marked partial.
- BTL-031: the cost and joining terms of the municipal קהילה תומכת are not stated.
- BTL-018 / BTL-019: the size of the client co-payment and the caps on material aid for seniors and Holocaust survivors are not stated.

## Not covered (sources available but not written, possible follow-ups)
- BTL: vocational rehabilitation (שיקום מקצועי), maternity grant amounts 2026, death/burial grants, international social-security
  conventions for olim pensions from abroad, heating grant (מענק חימום), digital disability certificate.
- Netanya welfare: addiction unit (בית חוסן), youth and young-adults unit (נוצ"ץ), day boarding school / Keshet / Rakefet
  children's clubs, Merhav school program, Beit Lin child-protection centre, Rimonim, disability sub-pages (autism, hearing,
  visual, intellectual), the volunteering department, released prisoners.

## Research pass EMP

# EMP gaps: שירות התעסוקה (10), מעוף לדיור (12)

## Access
- Every www.gov.il page (/he/pages, /he/service, /he/departments, ContentPageWebApi) returns 403 to curl and WebFetch because of a Cloudflare challenge. I opened them in the built-in browser pane instead and copied the evidence from the rendered text. gov.il BlobFolder PDFs still download with curl.
- taasuka.gov.il works with curl. Its site search (/searchresults) returns 400 to scripts, so I found pages through the sitemap and the FAQ `?subject=` filter.
- govextra.gov.il/tasuka/career_boost is rendered by JavaScript and shows only headings, so I wrote no record from it.

## Booth identity
- The fair page (gov.il/he/pages/news-rights-fair-netanyah, published 19.11.2026) lists the booth as "מעוף לדיור -סיוע בשכר דירה". Mof is one of the Ministry of Construction and Housing's registration companies. Public-housing eligibility for olim within 15 years of aliyah is decided by the Ministry of Aliyah (procedure 5.084), not by Mof. Mof issues the "חסר דירה" certificate those applications require.

## Not verified / missing
- **Olim without an Israeli ID number:** no official page describes how they register with the Employment Service. Online registration requires an ID number and issue date. The FAQ accepts a passport at the first in-person visit. The record EMP-020 is marked partial.
- **Recognition of overseas work experience:** I found no taasuka or gov.il page on recognising overseas work experience (as opposed to degrees, which FAIR-056/057 cover). No record.
- **Women returning to work:** I found no dedicated official Employment Service program page. No record. (Career Boost lists tracks for reservists' wives and for northern and Tkuma residents, but the page is JavaScript-only.)
- **Courses for olim at the Employment Service:** the only official item is occupational Hebrew (hishtalmuiot), which is aimed at Arabic speakers. Olim courses are already covered by FAIR-055 and FAIR-120 (Ministry of Aliyah).
- **50+ and 60+ programs:** "אמצע הדרך" belongs to the Ministry of Labor and "ותיקים בעבודה" to the Ministry for Social Equality, not the Employment Service. Neither source says whether there is a Netanya centre. The program site says 60 cities, while a secondary Ministry of Labor source says about 50 centres. EMP-036 is marked partial.
- **"תעסוקה שווה":** this is a Ministry of Labor program, not the Employment Service.
- **Unemployment benefit amounts and durations:** these are on btl.gov.il, outside this booth's scope. Not recorded here.
- **Netanya and the settlement supplement for olim rent assistance:** the rent-assistance guide does not list which towns are national-priority, Negev or Galilee, so I did not state whether Netanya qualifies for the 973/1,341/1,500 ₪ settlement supplement.
- **Enhanced rent amount for non-senior olim waiting for public housing:** not stated. The 2,900 ₪ cap applies to senior olim only.
- **Qualifying-income threshold for public housing and higher rent assistance:** procedure 5.084 refers to the Ministry of Construction's "סף ההכנסה המזכה" page for the figure. I did not open it, so no figure is recorded.
- **Mortgage loan amounts by points:** the guide only links to a calculator, so no amounts are recorded.
- **Public-housing waiting times in Netanya:** not published in the sources.
- **Protected housing / hostels (דיור מוגן / הוסטלים) for elderly olim:** sources describe only מקבצי דיור and בתי גיל הזהב (procedure 5.084 section 5.4, and the senior olim page). I found no separate official hostel page.
- **Amidar or other public-housing companies serving Netanya:** I found no official page naming the managing company for Netanya.

## Conflicts
- **Travel abroad while receiving olim rent assistance:** the conditions chapter of the rent-assistance guide says up to 60 days per year with no limit on the number of trips. The "יציאה לחו"ל" chapter says up to 60 consecutive days. Both are noted in EMP-007, which is marked partial.
- **The 10% supplement:** its group wording differs slightly between the guide chapter for olim up to 29.2.2024 and the chapter for olim from 1.3.2024 (EMP-008 limitations).

## Corrections
- **FAIR-061:** the original record described only the old track (from month 8 to the end of year 5), which applies only to olim whose status date is up to 29.2.2024. Olim from 1.3.2024 receive assistance from month 7 for 24 months. The corrected version is in corrected/EMP.jsonl.
- **FAIR-100** (employment centres for olim inactive): not re-checked.

## Research pass MED

# MED gaps: מינהלת הרופאים (02) and מינהל הסטודנטים (04)

## Access
- www.gov.il blocks curl/WebFetch (Cloudflare 403 "Just a moment"). All gov.il pages were read in the built-in browser (full text, accordions expanded). gov.il BlobFolder PDFs and www1.health.gov.il (nursing administration) were fetchable with curl.
- https://www.gov.il/he/service/application-for-maintenance-scholarships-for-student-olim returns 404. A general living-expense grant for olim students (not tied to a specific community) could not be verified. The only living stipends found are 600 NIS/month for olim from Ethiopia, Yemen and Bnei Menashe (MED-027) and 1,000 NIS/month for TAKA in Ashkelon (MED-024).

## Not verified / missing data
- Amounts of fees are not stated on the official pages: medical licence fee, medical/dental exam fee, nursing exam handling fee, nursing permanent-certificate fee.
- Amount of subsistence allowance (דמי קיום) during the Aliyah ministry licensing-prep courses for physicians and nurses is not stated.
- The notary-cost assistance (MED-014) has no amount, rate or procedure details.
- Specialist recognition (MED-012): detailed document lists and country fast-tracks ("Green Track") exist only on ima.org.il (Israel Medical Association), which is not a government domain. Not used as evidence.
- List of countries whose medical schools are exempt from the licensing exam (MED-003) is in a separate MoH file that was not opened.
- Dental exam-exemption regulations (2016, five years of clinical practice) were cited from the page summary only; the regulation text was not opened.
- Pharmacists: no new record (FAIR-138 already covers the pharmacy stage). Other health professions (physiotherapy etc.) are covered by FAIR-136/137.
- Student Authority appeals: no official page describing an appeal procedure was found. The only related mechanism is the "ועדת החריגים" (exceptions committee) mentioned for second master's degrees (MED-019), with no procedure.
- Student Authority district for Netanya residents is not stated. The contact page lists four districts (Jerusalem, Tel Aviv & Center, Haifa & North, Beer Sheva). MED-030 says so explicitly.
- Netanya Academic College: no official gov.il page links it to Student Authority programs. It is not in the TAKA sites, the special academic programs, or the prep-course sites. Recognition of specific institutions must be checked with the Authority. The Netanya municipality "Mayor's Fund" student scholarship page found is from תשפ"ג (2023) and is outdated, so no record was written.
- The Hebrew proficiency exam for doctors (Ministry of Education) on 02.12.2026 (news-hebrew-proficiency-exam-1226) has already passed by fair day; no record.

## Conflicts / caveats
- Nursing certification email appears as both hasmacha.hull@moh.gov.il and asmacha.hull@moh.gov.il on MoH nursing pages (likely a typo); noted in MED-008.
- Nursing exam dates: one page says April, June, September (+ November simulation), and the registration page lists spring 5-7.4.27, summer 14.6.27, autumn 13-16.9.27 and simulation 18.11.26. These are consistent; dates may change.
- Hebrew thresholds differ by profession: physicians need YAEL 105+ (MED-002); nurses need YAEL/YAELNET 65+ (MED-010).
- Reservist age relief for students (MED-016) rests on הוראת שעה 433, which expires 31.12.2026.
- The Ethiopia/Yemen page still cites Marom scholarship dates from 2025 (outdated).

## Research pass POP

# POP agent gaps: רשות האוכלוסין (08), משרד התחבורה (11)

## Access
- curl and WebFetch to www.gov.il pages return 403 (Cloudflare "Just a moment"). All gov.il pages were read via the in-app browser (rendered page and hidden accordion text). BlobFolder PDFs download with curl and are saved in sources/docs/POP/.
- Questionnaire-type service pages (convert_driving_license, biometric_smart_id_request, application_for_biometric_passport2) only show content after choosing options. Only the branches used are covered: new immigrants / returning residents; first ID > new immigrants; passport > adult, no travel in 6 weeks.

## Conflicts found
- Netanya population bureau: since 1.11.2026 every service at the Netanya bureau needs an appointment made in advance (https://www.gov.il/he/pages/natanya191026). National service pages (changing_address, naming_baby, registration_of_a_child_who_was_born_abroad) still say "שירות זה ניתן בלשכה ללא צורך בזימון תור". The records follow the Netanya notice.
- Family name change fee: 125 ש"ח on https://www.gov.il/he/service/changing_last_name, but 130 ש"ח in the fee table updated 06.01.2026 (https://www.gov.il/he/pages/fees_and_payments). POP-026 gives both.
- A/1 temporary residency: 195 ש"ח on the service page. The fee table lists "אשרה ורישיון ארעי (למעט א/1)" at 205 ש"ח. I did not find the A/1 line itself in the table.
- Public transport seniors: https://www.gov.il/he/pages/tickets_and_discounts (updated 09.09.2026) still lists "גברים מגיל 67 ונשים מגיל 62: 50% הנחה" and "גילאי 75+ ... חינם". Existing record FAIR-139 says 67+ ride free. The Rav-Kav discount booklet PDF is from 2020 and out of date (disability profile 33% there, vs "זכאי ביטוח לאומי 50%" on the 2026 page).
- Student page (https://www.gov.il/he/pages/student_information): the body text gives 2025/2026 subscription dates, but the price table gives 2026/2027 dates.

## Not verified / missing
- Driving licence conversion "by country group": the current official page and procedure (15/02/2024) set conversion rules by years of driving experience, not by country group. The only country-specific rule is "אמנה" (bilateral treaty). No list of treaty countries was found.
- Fees not stated on the official pages: the eye test at a photo station, the theory test, the professional-licence medical screening, and the 150-hour professional course.
- "טופס ירוק": no current gov.il page uses this term. The application is now a digital form with a health declaration (covered in POP-001/009/010).
- Rav-Kav: no new-immigrant profile or discount was found in official sources.
- Returning residents' status (recognition as תושב חוזר) is handled by the Ministry of Aliyah and Integration, not PIBA. It was not covered here. Existing record FAIR-127 covers the PIBA returning-entry visa.
- Status of a non-Jewish spouse married more than a year before aliyah (they normally make aliyah with the eligible spouse under Law of Return section 4A): no PIBA service page states this directly. Only the less-than-a-year case (POP-022) and the great-grandchild case (POP-023) were found. The Knesset law text was not opened.
- Opening hours of the Netanya population bureau: the hours table on https://www.gov.il/he/government-service-branches/netania_piba was empty.
- Laissez-passer / passport for olim: based on PIBA procedure 3.3.0001 (22/01/2025). The 2023 Passports Law amendment details beyond that procedure were not checked.

## Corrections
- None written. The existing/provider_*.txt files hold only the question and URL, so the existing answers could not be compared against the sources. Recommended review: FAIR-140 (oleh woman aged 64, transport discount). The official page still says women aged 62+ get 50%; check that the existing answer matches.

## Research pass TAX

# TAX agent gaps (רשות המסים 07, ביזנס IL 03) - 2026-12-02

## Access
- gov.il pages return HTTP 403 to curl/WebFetch; all gov.il pages were read through a real browser. BlobFolder PDFs download fine with curl.
- sba.org.il pages are JS-rendered (read via browser). The gov.il unit page of the Small and Medium Business Agency redirects to sba.org.il, so it was treated as the agency's official site.
- Netanya municipality licensing pages: department phone/hours load dynamically and were not captured.

## Conflicts (marked in records)
1. 2026 Aliyah Encouragement temporary order - end of qualifying arrival period:
   - 31/12/2026: Income Tax Circular 7/2026 (05.07.2026), form 116ע (updated 7.2026), notice to representatives (02.08.2026).
   - 10/02/2027: service page tax-relief-new-immigrants, Tax Authority olim guide (updated 01.11.2026), audience page.
   Probably a later extension, but no official amendment text was found. TAX-004 marked partial. Existing FAIR-038 uses 10.2.2027 (consistent with newer pages; not corrected).
2. Basic credit points for men: guide says 2.25 (women 2.75); 2026 olim info PDF says "גברים 2.5". Noted in TAX-001.
3. Returning-resident eligibility for Aliyah ministry business help: "5 years abroad" (guide) vs "more than five years" (service page used by FAIR-017); the info-center page adds "age over 21" for olim, the guide does not.

## Not verified / missing
- Purchase-tax brackets for olim (TAX-012): taken from a graphically laid-out PDF; bracket boundaries interpreted from text order; brackets above 20,183,565 ₪ not given. Real-estate-2973b service page itself not re-read (covered by FAIR-041).
- Foreign-income reporting for arrivals from 1.1.2026: the guide confirms the obligation but gives no form/deadline specifics beyond the annual return (form 1324).
- Reporting obligations of ordinary returning residents (6 years) not stated.
- Credit-point absence extension (TAX-002): no form or filing route stated.
- Customs exceptions committee e-mail address not in extracted text. Chapters 9-10 of the customs guide (prohibited/conditional items) not used.
- Which Tax Authority assessing office / VAT office serves Netanya: not verified.
- Business IL identity: the brief describes it as the government small-business agency (SBA / Maof), while the existing provider_03 records come from the Ministry of Aliyah business centres (Maalot), whose info-center page links to a "Business.il" site (2binisrael.org.il, not an official domain). Records cover both.
- Maof: no local Maof centre near Netanya is listed any more; services run through national operators (Aviv Elnatan, A.M.T Tigbur) and an online portal. Address of Maalot Netanya & Sharon centre not published.
- State-guarantee loan: interest rates set by lenders; required documents not listed on the SBA page; the fund's own site was not opened.
- SBA computerization grant (35%, up to 350,000 ₪) closed on 25.8.2026; no record written.
- "Yozmim Esek" course cost not stated.
- Netanya licensing fee amounts not published on the page.
- No corrections written: existing provider_07/03 records were not found to be wrong per the sources read (FAIR-092 exempt-dealer ceiling not rechecked).

## Earlier v4 gaps

# Priority verification gaps — DO NOT INDEX

| Station | Missing evidence to collect and approve |
|---|---|
| Ministry of Aliyah | Full current basic assistance procedures; 2026 basket tables by family and age; interruptions, return rules, exclusions; ulpan eligibility and voucher amounts; local office details. |
| Medical directorate | Current physician and nurse licensing routes, exam exemptions, specialty recognition, required authenticated documents and country-specific criteria; employer funding rules. |
| Business IL | Current financing routes, loan conditions, eligibility windows and actual application requirements. |
| Student authority | Full age and aliyah-date eligibility table, recognized institutions, prior degrees, social service obligations, late applications and annual funding caps. |
| Municipal absorption | Current contact directory by language; kindergarten and school enrolment for immigrants; municipal payment channels, senior discounts, exact arnona application links and 2026 deadline. |
| Municipal welfare | Branch addresses and jurisdiction, food aid, disability, elderly, family support and emergency protocols; private intake arrangements. |
| Tax | Current 2026 temporary law rates and exceptions; transition rules; foreign-income reporting rules; purchase-tax alternatives; exact credit-point schedules and customs rules. |
| Population authority | Immigration status and documents per category; passport eligibility for new immigrants; citizenship and residence permits; local branch procedures. |
| National Insurance | Current full rules for child benefits, income support, old-age, disability, returning-resident status and waiting periods; exact amount schedules. |
| Employment service | Local office details, registration alternatives for people without an ID, current voucher programs, unemployment exceptions and recognition of overseas work. |
| Transport | Full current official conversion rules per status and vehicle type; valid foreign driving periods; exam exemptions, documents, translation and fees. |
| Maof housing | Full rent tables by date and household, public housing waiting lists and requirements, single-parent exceptions, local contact details. |
| Klita Metiva | Intake criteria, language-specific channels, case referral process and current local availability. |

Verify event station names, actual location and service availability with the organizer. Confirm translations with native speakers. Keep unknowns out of answers; use targeted clarification and accurate routing instead.

