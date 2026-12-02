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
