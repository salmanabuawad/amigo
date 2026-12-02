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
