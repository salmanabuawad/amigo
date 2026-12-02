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
