# Amigo's structured rights records

One JSON file per rights domain: `NN-<name>.json` (NN = domain id 01-15 from `mks/data/rights_domains.json`), each a
JSON array of records. Records are written in Hebrew (the official language of the sources); the local model
translates them into the resident's language when answering.

Every fact must come from an official page snapshot (`knowledge/official/<slug>.txt`, made with
`deploy/tools/fetch_official.py`, or the gov.il guide chapters, slugs `govil-ch01` … `govil-ch20`), proven by an
`evidence` quote copied word for word. `deploy/tools/verify_records.py` rejects a record whose quote is not in its
snapshot, whose number is not in a quote, or whose address is not an official page's own address or on one.
**Never write a fact, number, document or address that is not on an official page.** Unknown → `null` / `[]`.

## Record

```json
{
  "id": "arnona-olim-netanya",                 // unique, lowercase-dashes
  "domain": "3",                                // rights domain id, "1".."15" (string)
  "name_he": "הנחה בארנונה לעולים חדשים",
  "description_he": "short description, 1-2 sentences",
  "variants": [                                 // one per eligibility group with different rules
    {
      "group_he": "עולה חדש",                   // who this variant is for
      "eligibility_he": ["condition", "..."],   // conditions, each a short phrase
      "exclusions_he": ["..."],                 // who is NOT eligible (when the page says)
      "benefit_he": "81% על שטח של עד 100 מ\"ר", // amount or how it is calculated
      "duration_he": "שנה אחת מתוך 24 החודשים הראשונים",
      "applicable_dates_he": null,              // e.g. "לעולים שעלו מ-1.1.2024" when the page says
      "clarify": ["aliyah_date", "housing_status"]   // what to ask the resident to tell which variant applies
    }
  ],
  "documents_he": ["תעודת עולה", "..."],        // required documents
  "procedure_he": ["step 1", "step 2"],         // how to apply, in order
  "authority_he": "עיריית נתניה – מחלקת הגבייה",  // who grants it
  "apply_url": null,                            // an application FORM / online service — only if the page links it
  "info_url": "https://...",                    // the official information page (usually the snapshot's address)
  "links": [{"label_he": "...", "url": "https://...", "kind": "info|form|contact"}],
  "contact_he": "phone / address / hours, as the page gives them",
  "geography": "municipal:netanya",             // or "national"
  "source_authority": "עיריית נתניה",            // who publishes the page (ministry, municipality, Kol Zchut…)
  "source_version": "as shown on the page (update date / revision) or null",
  "last_verified": "2026-12-05",
  "verification_status": "verified",            // verified | partial (fields missing) | conflict (see conflicts)
  "conflicts": [                                // official sources that disagree on this right
    {"field": "benefit", "values": ["81% (Netanya)", "up to 90% (Kol Zchut, national ceiling)"],
     "resolution_he": "how it is resolved: authority, jurisdiction, dates, group — or null if it cannot be",
     "resolved": true, "verify_with_he": "where the resident can check (phone/office), from an official page"}
  ],
  "related": ["other-record-id"],
  "evidence": [
    {"field": "variants[0].benefit_he", "quote": "exact words copied from the snapshot", "snapshot": "netanya-arnona"}
  ]
}
```

`evidence.field` names the field it proves (`name_he`, `description_he`, `variants[0].eligibility_he`,
`documents_he`, `procedure_he`, `authority_he`, `contact_he`, …). Every non-empty field needs at least one.

## Clarification keys (`variants[].clarify`)

`aliyah_date` (when did you immigrate), `age_group`, `housing_status` (renting / own home), `children`,
`employment_status`, `family_status`, `apartment_size`, `military_status`, `student_status`, `health_status`.
Use only those relevant to the right. Never identification numbers or names.
