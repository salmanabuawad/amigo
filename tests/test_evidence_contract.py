import json
from mks.evidence import parse_answer
from types import SimpleNamespace as Hit
from mks.grounding import _grounded

P = 'New immigrants may receive an 81% discount for up to 100 square meters, for one year within 24 months.'
Q = 'Pensioners may receive a 90% discount for 200 square meters.'
def hit(text=P, **kw):
    vals=dict(chunk_id=1, document_id=1, source_id=1, title='Municipal rules',url='https://example.org/rights',text=text,language='en',authority_level=4,authority='municipal',jurisdiction='municipal:netanya',effective_date=None,score=.9,collection='public',open_conflicts=[],pending=False)
    return Hit(**(vals | kw))
def raw(text=P, quote=P, n=1, status='answered'):
    return json.dumps(dict(status=status,claims=[dict(text=text,source=n,quote=quote)],question=''))
def test_exact_evidence():
    assert parse_answer(raw(),[hit()],_grounded)['status']=='answered'
def test_cross_source_numbers_rejected():
    assert parse_answer(raw(text='New immigrants receive a 90% discount for 200 square meters.'),[hit(),hit(Q)],_grounded) is None
def test_invented_quote_rejected():
    assert parse_answer(raw(quote=Q),[hit()],_grounded) is None
def test_out_of_range_and_review_rejected():
    assert parse_answer(raw(n=2),[hit()],_grounded) is None
    assert parse_answer(raw(),[hit(open_conflicts=[1])],_grounded) is None
    assert parse_answer(raw(),[hit(pending=True)],_grounded) is None
def test_malformed_and_missing():
    assert parse_answer('not json',[hit()],_grounded) is None
    assert parse_answer(raw(status='missing'),[hit()],_grounded) is None
    assert parse_answer('{"status":"missing","claims":[],"question":""}',[hit()],_grounded)['status']=='missing'
def test_menu_only_rejected():
    menu='Housing\nEmployment\nDiscount for new immigrants\nHealth\nEducation\nTransport'
    assert parse_answer(raw(text='Discount for new immigrants',quote='Discount for new immigrants'),[hit(menu)],_grounded) is None


def test_hebrew_quote_marks_and_a_skipped_reference_are_tolerated():
    from mks.evidence import quote_in_source
    src = ("עולה חדש, למשך שנה אחת מתוך 24 חודשים המתחילים ביום שנרשם במרשם האוכלוסין כעולה על פי חוק השבות, "
           "התש''י-1950, זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ''ר (מטר רבוע) משטח דירתו.")
    quote = ("עולה חדש, למשך שנה אחת מתוך 24 חודשים המתחילים ביום שנרשם במרשם האוכלוסין כעולה על פי חוק השבות, "
             "זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ\"ר (מטר רבוע) משטח דירתו.")
    assert quote_in_source(quote, src)
    assert not quote_in_source("עולה חדש זכאי להנחה בשיעור של 90% לדירה", src)        # a word not in the source
    assert not quote_in_source("זכאי להנחה בשיעור של 81% לכל שטח הדירה ללא הגבלה", src)


def test_audit_keeps_only_supported_claims_and_fails_closed():
    from mks.evidence import apply_audit
    checked = {"status": "answered", "question": "", "claims": [{"text": "a", "source": 1, "quote": "q"},
                                                               {"text": "b", "source": 1, "quote": "q"}]}
    kept = apply_audit(checked, '{"claims":[{"n":1,"supported":true},{"n":2,"supported":false}]}')
    assert [c["text"] for c in kept["claims"]] == ["a"] and kept["status"] == "partial"
    assert apply_audit(checked, '{"claims":[{"n":1,"supported":false}]}') is None
    assert apply_audit(checked, '{"approved":true}') is None


def test_hebrew_abbreviation_quotes_are_made_json_safe():
    from mks.conversation import _JSON_UNSAFE
    assert _JSON_UNSAFE.sub("״", 'עד 100 מ"ר ו-50 ש"ח, "ציטוט"') == 'עד 100 מ״ר ו-50 ש״ח, "ציטוט"'


def test_one_bad_claim_is_dropped_not_the_whole_answer():
    good = dict(text=P, source=1, quote=P)
    bad = dict(text='New immigrants receive a 90% discount for 200 square meters.', source=1, quote=P)
    out = parse_answer(json.dumps(dict(status='answered', claims=[good, bad], question='No further details.')),
                       [hit()], _grounded)
    assert out['status'] == 'partial' and len(out['claims']) == 1 and out['question'] == ''


def test_calendar_year_is_a_date_not_a_period():
    assert _grounded("Under the Law of Return of 1950 a new immigrant gets 81%.", "חוק השבות, התש''י-1950 ... 81%")
    assert not _grounded("Under the law of 1952 a new immigrant gets 81%.", "חוק השבות, התש''י-1950 ... 81%")


def test_misbound_numbers_catches_swapped_figures():
    from mks.evidence import misbound_numbers
    q = "נקודה אחת ב-12 החודשים הראשונים, 3 נקודות ב-18 החודשים הבאים, 2 נקודות ב-12 החודשים הבאים"
    # the model turned "3 points for 18 months" into "18 points": dropped
    assert misbound_numbers("יש תוספת של 18 נקודות זיכוי.", q)
    # the correct reading passes
    assert misbound_numbers("עולה מקבל 3 נקודות זיכוי במשך 18 חודשים.", q) == []
    # units the quote never puts after a number are not checked (ordinary paraphrase)
    a = 'זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ"ר משטח דירתו'
    assert misbound_numbers("עולה חדש זכאי ל-81% הנחה בארנונה עד 100 מ״ר.", a) == []
    assert misbound_numbers("הפטור הוא ל-10 שנים מיום ההגעה.", "פטורים מדיווח למשך 10 שנים מיום ההגעה") == []


def test_scrambled_pdf_numbers_are_not_trusted():
    from mks.evidence import scrambled_numbers
    garbled = "נקודות זיכוי3 חודשים לאחר מכן – תוספת של18"
    assert scrambled_numbers("עולה מקבל תוספת של 18 נקודות זיכוי.", garbled)
    assert not scrambled_numbers("ההטבה ניתנת לעולים חדשים.", garbled)          # no figures in the claim
    clean = "3 נקודות זיכוי ב-18 החודשים הבאים"
    assert not scrambled_numbers("3 נקודות זיכוי למשך 18 חודשים.", clean)


def test_follow_up_rewrite_is_validated():
    from mks.conversation import _rewrite_ok
    assert not _rewrite_ok("What is the standalone question?", "ומה עם ילדים?", "איך מוצאים עבודה כעולה חדש?")
    assert not _rewrite_ok("What are the municipal services for children?", "ለልጆች ምን አገልግሎቶች አሉ?", "ስራ")
    assert _rewrite_ok("איך מוצאים עבודה כעולה חדש עם ילדים?", "ומה עם ילדים?", "איך מוצאים עבודה כעולה חדש?")


def test_restated_quote_survives_a_false_audit_rejection():
    import json
    from mks.evidence import apply_audit, restates_quote
    q = "עולה חדש, למשך שנה אחת מתוך 24 חודשים, זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ''ר"
    good = "עולה חדש זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ״ר, למשך שנה אחת מתוך 24 חודשים"
    assert restates_quote(good, q) and not restates_quote("עולה חדש זכאי להנחה של 90% לכל הדירה", q)
    checked = {"claims": [{"text": good, "source": 1, "quote": q}], "status": "answered", "question": ""}
    kept = apply_audit(checked, json.dumps({"claims": [{"n": 1, "supported": False}]}))
    assert kept and kept["claims"][0]["text"] == good


def test_source_number_as_string_is_accepted():
    from mks.evidence import _claim_ok
    from types import SimpleNamespace
    hit = SimpleNamespace(text="עולה חדש זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ''ר משטח דירתו.", url="https://x",
                          open_conflicts=False, pending=False, curated_record=True)
    c = {"source": "1", "text": "A new immigrant may get an 81% discount on up to 100 square meters.",
         "quote": "זכאי להנחה בשיעור של 81% לדירה, עד גודל 100 מ''ר"}
    out = _claim_ok(c, [hit], lambda t, q: True)
    assert out and out["source"] == 1


def test_answers_do_not_end_with_a_question():
    from mks.conversation import _is_question
    assert _is_question("האם עלית בשנה האחרונה?")
    assert _is_question("Would you like to know more? ")
    assert _is_question("Вы репатриант?»")
    assert not _is_question("Олим получают скидку 81% на 100 м².")
    assert not _is_question("הנחה של 81% עד 100 מ״ר.")
