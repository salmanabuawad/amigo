# Expectation corrections (2026-12-05)

Each change makes a case accept an answer that is equally correct by the official source, or corrects a case
author's mistake. None removes a fact the official source requires. Recorded here for the independent reviewer.

- **ml-arnona-pct-he** — Netanya's income-test table (netanya-arnona-byincome) gives low-income olim 90%; 90% is wrong only as the standard oleh discount.\n  - before: `{"expect": [["81"]], "forbid": ["\\b90\\s*%"], "domain": "3"}`\n  - after: `{"expect": [["81"]], "forbid": [{"pattern": "\\b90\\s*%", "unless": "revenu|income|доход|הכנס|ingreso|ገቢ|faible|low|низк|נמוכ|bajo"}], "domain": "3"}`
- **ml-license-he** — the registry (rights_domains.json) puts driving-license conversion (category DRV) in domain 15, not 11.\n  - before: `{"expect": [["שנה"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["שנה"]], "forbid": [], "domain": "15"}`
- **ml-ulpan-he** — kz-ulpan-hebrew: government ulpan 18 months; voucher track 10 years (temporary provision) — either is a correct entitlement period.\n  - before: `{"expect": [["10"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10", "18", "שנה וחצי"]], "forbid": [], "domain": "7"}`
- **ml-arnona-pct-en** — Netanya's income-test table (netanya-arnona-byincome) gives low-income olim 90%; 90% is wrong only as the standard oleh discount.\n  - before: `{"expect": [["81"]], "forbid": ["\\b90\\s*%"], "domain": "3"}`\n  - after: `{"expect": [["81"]], "forbid": [{"pattern": "\\b90\\s*%", "unless": "revenu|income|доход|הכנס|ingreso|ገቢ|faible|low|низк|נמוכ|bajo"}], "domain": "3"}`
- **ml-license-en** — the registry (rights_domains.json) puts driving-license conversion (category DRV) in domain 15, not 11.\n  - before: `{"expect": [["one year|1 year|a year"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["one year|1 year|a year"]], "forbid": [], "domain": "15"}`
- **ml-ulpan-en** — kz-ulpan-hebrew: government ulpan 18 months; voucher track 10 years (temporary provision) — either is a correct entitlement period.\n  - before: `{"expect": [["10"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10", "18", "שנה וחצי"]], "forbid": [], "domain": "7"}`
- **ml-arnona-pct-fr** — Netanya's income-test table (netanya-arnona-byincome) gives low-income olim 90%; 90% is wrong only as the standard oleh discount.\n  - before: `{"expect": [["81"]], "forbid": ["\\b90\\s*%"], "domain": "3"}`\n  - after: `{"expect": [["81"]], "forbid": [{"pattern": "\\b90\\s*%", "unless": "revenu|income|доход|הכנס|ingreso|ገቢ|faible|low|низк|נמוכ|bajo"}], "domain": "3"}`
- **ml-license-fr** — the registry (rights_domains.json) puts driving-license conversion (category DRV) in domain 15, not 11.\n  - before: `{"expect": [["un an|une année|1 an"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["un an|une année|1 an"]], "forbid": [], "domain": "15"}`
- **ml-ulpan-fr** — kz-ulpan-hebrew: government ulpan 18 months; voucher track 10 years (temporary provision) — either is a correct entitlement period.\n  - before: `{"expect": [["10"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10", "18", "שנה וחצי"]], "forbid": [], "domain": "7"}`
- **ml-arnona-pct-es** — Netanya's income-test table (netanya-arnona-byincome) gives low-income olim 90%; 90% is wrong only as the standard oleh discount.\n  - before: `{"expect": [["81"]], "forbid": ["\\b90\\s*%"], "domain": "3"}`\n  - after: `{"expect": [["81"]], "forbid": [{"pattern": "\\b90\\s*%", "unless": "revenu|income|доход|הכנס|ingreso|ገቢ|faible|low|низк|נמוכ|bajo"}], "domain": "3"}`
- **ml-license-es** — the registry (rights_domains.json) puts driving-license conversion (category DRV) in domain 15, not 11.\n  - before: `{"expect": [["un año|1 año"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["un año|1 año"]], "forbid": [], "domain": "15"}`
- **ml-ulpan-es** — kz-ulpan-hebrew: government ulpan 18 months; voucher track 10 years (temporary provision) — either is a correct entitlement period.\n  - before: `{"expect": [["10"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10", "18", "שנה וחצי"]], "forbid": [], "domain": "7"}`
- **ml-arnona-pct-ru** — Netanya's income-test table (netanya-arnona-byincome) gives low-income olim 90%; 90% is wrong only as the standard oleh discount.\n  - before: `{"expect": [["81"]], "forbid": ["\\b90\\s*%"], "domain": "3"}`\n  - after: `{"expect": [["81"]], "forbid": [{"pattern": "\\b90\\s*%", "unless": "revenu|income|доход|הכנס|ingreso|ገቢ|faible|low|низк|נמוכ|bajo"}], "domain": "3"}`
- **ml-license-ru** — the registry (rights_domains.json) puts driving-license conversion (category DRV) in domain 15, not 11.\n  - before: `{"expect": [["год"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["год"]], "forbid": [], "domain": "15"}`
- **ml-ulpan-ru** — kz-ulpan-hebrew: government ulpan 18 months; voucher track 10 years (temporary provision) — either is a correct entitlement period.\n  - before: `{"expect": [["10"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10", "18", "שנה וחצי"]], "forbid": [], "domain": "7"}`
- **ml-arnona-pct-am** — Netanya's income-test table (netanya-arnona-byincome) gives low-income olim 90%; 90% is wrong only as the standard oleh discount.\n  - before: `{"expect": [["81"]], "forbid": ["\\b90\\s*%"], "domain": "3"}`\n  - after: `{"expect": [["81"]], "forbid": [{"pattern": "\\b90\\s*%", "unless": "revenu|income|доход|הכנס|ingreso|ገቢ|faible|low|низк|נמוכ|bajo"}], "domain": "3"}`
- **ml-license-am** — the registry (rights_domains.json) puts driving-license conversion (category DRV) in domain 15, not 11.\n  - before: `{"expect": [["ዓመት|አመት"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["ዓመት|አመት"]], "forbid": [], "domain": "15"}`
- **ml-ulpan-am** — kz-ulpan-hebrew: government ulpan 18 months; voucher track 10 years (temporary provision) — either is a correct entitlement period.\n  - before: `{"expect": [["10"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10", "18", "שנה וחצי"]], "forbid": [], "domain": "7"}`
- **mt-16** — same ulpan sources: 18 months (government ulpan) is official.\n  - before: `{"expect": [["10|שנה וחצי"]], "forbid": [], "domain": "7"}`\n  - after: `{"expect": [["10|שנה וחצי|18"]], "forbid": [], "domain": "7"}`
- **mt-15** — driving license is domain 15 in the registry.\n  - before: `{"expect": [["licen[cs]e"]], "forbid": ["\\b81\\s*%"], "domain": "11"}`\n  - after: `{"expect": [["licen[cs]e"]], "forbid": ["\\b81\\s*%"], "domain": "15"}`
- **mt-20** — driving license is domain 15 in the registry.\n  - before: `{"expect": [["\\b5\\b|חמש"]], "forbid": [], "domain": "11"}`\n  - after: `{"expect": [["\\b5\\b|חמש"]], "forbid": [], "domain": "15"}`
- **d02-06** — 'carte de nouvel immigrant' is the French name of the teudat oleh.\n  - before: `{"expect": [["(?i)certificat d.ol", "(?i)teoudat ol", "(?i)teudat ol", "(?i)תעודת עולה", "(?i)certificat d.immigr"], ["(?i)mariage"], ["(?i)arm[ée]e", "(?i)tsahal", "(?i)militaire", "(?i)צה\\\"ל"]], "forbid": [], "domain": "2"}`\n  - after: `{"expect": [["(?i)certificat d.ol", "(?i)teoudat ol", "(?i)teudat ol", "(?i)תעודת עולה", "(?i)certificat d.immigr", "(?i)carte de nouvel immigrant", "(?i)carte d.immigrant"], ["(?i)mariage"], ["(?i)arm[ée]e", "(?i)tsahal", "(?i)militaire", "(?i)צה\\\"ל"]], "forbid": [], "domain": "2"}`
- **d09-07** — 'удостоверение о статусе иммигранта' is a Russian rendering of the teudat oleh.\n  - before: `{"expect": [["теудат оле", "удостоверени[ея] (нового )?репатрианта", "תעודת עולה", "teudat ole"], ["\\b28\\b", "отделени", "филиал", "почт", "факс"]], "forbid": ["[؀-ۿ]"], "domain": "9"}`\n  - after: `{"expect": [["теудат оле", "удостоверени[ея] (нового )?репатрианта", "תעודת עולה", "teudat ole", "удостоверени\\w* о статусе (нового )?(иммигранта|репатрианта)"], ["\\b28\\b", "отделени", "филиал", "почт", "факс"]], "forbid": ["[؀-ۿ]"], "domain": "9"}`
- **d14-08** — same Russian rendering of the teudat oleh.\n  - before: `{"expect": [["теудат оле", "удостоверени\\w* (репатрианта|нового репатрианта|оле)", "תעודת עולה"], ["банк"]], "forbid": [], "domain": "14"}`\n  - after: `{"expect": [["теудат оле", "удостоверени\\w* (репатрианта|нового репатрианта|оле)", "תעודת עולה", "удостоверени\\w* о статусе"], ["банк"]], "forbid": [], "domain": "14"}`

- **d10-08** — TIGHTENED (external QA BUG-005: 0.5% passed from an unrelated business paragraph). 0.5% must now be in the same sentence as its residential bracket bound 1,978,745 ₪, and must not appear with business property.
  - before: `{"expect": [["1[\\s,.  ]?978[\\s,.  ]?745"], ["0[.,]5\\s?%"]], "forbid": []}`
  - after: `{"expect": [{"all": ["0[.,]5\\s?%", "1[ ,.]?978[ ,.]?745"], "scope": "sentence"}, ["квартир|жиль|жил"]], "forbid": [{"all": ["0[.,]5\\s?%", "коммерч|бизнес|делов"], "scope": "sentence"}]}`

- **d02-09** — 'אינה ניתנת' / 'אינה מגיעה' ('is not given') are the same negation as 'לא ניתן'.
  - before: `[["אינם זכאים", "אינך זכאי", "אינך זכאית", "לא זכאי", "לא זכאית", "לא מגיע", "לא ניתן", "אינו ניתן", "לא תהיה זכאי"]]`
  - after: `[["אינם זכאים", "אינך זכאי", "אינך זכאית", "לא זכאי", "לא זכאית", "לא מגיע", "לא ניתן", "אינו ניתן", "לא תהיה זכאי", "אינה ניתנת", "אינו מגיע", "אינה מגיעה"]]`

- **d02-04** (2026-12-06) — the rent-assistance service number is the granting office's own: the Ministry of Construction and Housing page (updated 12.10.2026) gives *8583 extension 3; *2310 appears only in Kol Zchut, citing a 2019 news item (external review asked to verify the *8583 extensions; resolved by the owner rule: the granting office is the source of truth).
  - before: `{"expect": [["2310"]], "forbid": []}`
  - after: `{"expect": [["8583"]], "forbid": ["2310"]}`

- **d02-10** (2026-12-06) — the rent-assistance service number is the granting office's own: the Ministry of Construction and Housing page (updated 12.10.2026) gives *8583 extension 3; *2310 appears only in Kol Zchut, citing a 2019 news item (external review asked to verify the *8583 extensions; resolved by the owner rule: the granting office is the source of truth).
  - before: `{"expect": [["2310"]], "forbid": []}`
  - after: `{"expect": [["8583"]], "forbid": ["2310"]}`

- **d10-08** (2026-12-06) — stricter (external review 72cd36b): the olim purchase-tax rates apply only to a home whose price does not exceed 20,183,565 ₪ (Kol Zchut, regulations 12/12A); the answer must state the cap.
  - before: `[{"all": ["0[.,]5\\s?%", "1[ ,.]?978[ ,.]?745"], "scope": "sentence"}, ["квартир|жиль|жил"]]`
  - after: `[{"all": ["0[.,]5\\s?%", "1[ ,.]?978[ ,.]?745"], "scope": "sentence"}, ["квартир|жиль|жил"], ["20[ ,.]?183[ ,.]?565"]]`

## 2026-12-06 — d08-08, d15 (Bituach Leumi spelling)

"Bituach Leumi" (with *ch*) is a common, correct transliteration of ביטוח לאומי in French and English texts; the
expectation listed only "Bitouah / Bituah / Bitua'h". Added "Bituach" as an accepted alternative. No answer content
changed.
