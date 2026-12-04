import sys,json,time,csv
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from mks.smart_faq import entries,index,match,fingerprint,events,normalize,read_approvals
from mks.ai.language import detect,answer_language_ok
es=entries();ix=index();today=date(2026,12,3); approved={e['id']:fingerprint(e) for e in es}
assert len(es)==78 and len({e['provider_id'] for e in es})==13
assert all({x['language'] for x in es if x['record_id']==e['record_id']}=={'he','en','fr','es','ru','am'} for e in es)
from mks.knowledge_graph import load_inputs
records={r['id']:r for r in load_inputs(ROOT)[0]}  # the active records in knowledge/fair-2026 (the mks/data/fair_kb snapshot is generated, not in git)
assert all(e['canonical_text']==records[e['record_id']]['text'] and not records[e['record_id']].get('conflict_review') for e in es)
for (lang,q),e in ix.items():
    args=dict(history=[],collections=['public'],approvals=approved,today=today)
    assert match(q,lang,**args)==e
    assert match('  '+q+'? ',lang,**args)==e
    assert match(q+' 2027',lang,**args) is None
    assert match(q,lang,**{**args,'history':[{'role':'user','content':'prior'}]}) is None
    assert match(q,lang,**{**args,'collections':['private']}) is None
    assert match(q,lang,**{**args,'approvals':{}}) is None
    assert match(q,lang,**{**args,'approvals':{e['id']:'wrong'}}) is None
    assert match(q,lang,**{**args,'today':date(2027,1,1)}) is None
    assert match(q,lang,**{**args,'today':date(2026,12,2)}) is None
    assert all(match(q,other,**args) is None for other in ('he','en','fr','es','ru','am') if other!=lang)
    assert answer_language_ok(e['answer'],lang),(lang,e['id'])
    assert detect(e['question'])==lang,(lang,e['id'],detect(e['question']))
    src={'n':1,'record_id':e['record_id'],'url':e['source_url']}
    ev=list(events(e,src,q));assert ev[0]['verified'] and ev[2]['answer'].endswith('[1]') and ev[2]['answer_path']=='smart_faq'
assert read_approvals(None)=={}
assert len(list(map(json.loads,(ROOT/'knowledge/faq/candidate-queue.jsonl').read_text().splitlines())))==475
start=time.perf_counter();n=0
for _ in range(100):
    for lang,q in ix:
        assert match(q,lang,history=[],collections=['public'],approvals=approved,today=today);n+=1
print(f'{len(es)} translations, {len(ix)} exact match keys, negative-path checks passed. In-memory matching mean {(time.perf_counter()-start)*1000/n:.4f} ms; excludes DB, network, TTS and inference.')
