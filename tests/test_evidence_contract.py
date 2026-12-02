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
