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
