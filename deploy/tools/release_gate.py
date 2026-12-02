"""Offline inventory and fail-closed staging acceptance. No resident data or external AI.
Run inventory, then run against staging and review the generated CSV with qualified reviewers.
A candidate is never automatically counted as factually correct.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, statistics, sys, time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from mks.ai.language import detect
LANGS=('he','en','fr','es','ru','am')
KB=ROOT/'knowledge/fair-2026'

def write_csv(path, rows, fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows)

def records():
    return [json.loads(l) for p in sorted(KB.glob('amigo-*.jsonl')) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]

def inventory(out):
    rows=records(); queue=[]
    for r in rows:
        text=r['text']; flags=[]
        if r.get('conflict_review'): flags.append('conflict')
        if r.get('verification_status')!='verified_official': flags.append('partial')
        if re.search(r'\d',text): flags.append('numeric_or_date_review')
        if r.get('source_access')=='excerpt': flags.append('excerpt_only')
        queue.append(dict(id=r['id'],provider=r.get('provider'),category=r.get('category'),question=r.get('question',r['title']),answer=r.get('answer'),limitations=r.get('limitations'),url=r['url'],risk=';'.join(flags),priority=0 if 'conflict' in flags else 1 if 'partial' in flags else 2,content_sha256=hashlib.sha256(text.encode()).hexdigest(),reviewer='',reviewed_date='',decision='pending',evidence_locator=''))
    queue.sort(key=lambda r:(r['priority'],r['provider'] or '',r['id']))
    write_csv(out/'source-review.csv',queue,list(queue[0]))
    with (ROOT/'tests/eval/questions.tsv').open(encoding='utf-8') as f: qs=list(csv.DictReader(f,delimiter='\t'))
    cases=[]
    for q in qs:
        for lang in LANGS:
            cases.append(dict(case_id=f"{q['id']}-{lang}",lang=lang,topic=q['topic'],question=q[lang],legacy_fact_hint=q['expect'],expected_behavior='review',expected_answer='',expected_source='',review_status='pending'))
    write_csv(out/'cases.csv',cases,list(cases[0]))
    stats={'records':len(rows),'verification_labels':dict(Counter(r['verification_status'] for r in rows)), 'priority_counts':dict(Counter(r['priority'] for r in queue)), 'cases':len(cases),'language_detect_matches':sum(detect(c['question'])==c['lang'] for c in cases),'factually_approved_cases':0}
    (out/'inventory.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False),encoding='utf-8'); print(json.dumps(stats,indent=2))

def candidate(case,d):
    ans=d.get('answer') or ''; status=d.get('status'); lang=case['lang']; sources=d.get('sources') or []
    source_numbers={str(s.get('n')) for s in sources if isinstance(s,dict) and urlsplit(s.get('url') or '').scheme=='https' and urlsplit(s.get('url') or '').netloc}
    cited=set(re.findall(r'\[(\d+)\]',ans))
    if status in ('answered','partial') and not (cited and cited <= source_numbers): return 'fail_missing_citation'
    if status in ('answered','partial','clarify') and not ans.strip(): return 'fail_empty_answer'
    if ans and (d.get('language')!=lang or (detect(ans) not in (None,lang))): return 'fail_language'
    if status not in ('answered','partial','clarify','no_knowledge'): return 'fail_runtime'
    return 'needs_human_review'

def run(out,url,limit):
    import httpx
    if urlsplit(url).hostname not in ('localhost','127.0.0.1','::1'): raise SystemExit('Run on staging host via loopback only.')
    with (out/'cases.csv').open(encoding='utf-8-sig') as f: cases=list(csv.DictReader(f))
    if limit: cases=cases[:limit]
    dest=out/'live-results.jsonl'; review=[]
    with httpx.Client(base_url=url,timeout=180) as client, dest.open('w',encoding='utf-8') as f:
        for case in cases:
            start=time.monotonic()
            try:
                response=client.post('/api/public/chat',json={'question':case['question'],'language':'he','language_locked':False,'mode':'voice'})
                if response.status_code==429: raise SystemExit('Rate limited: configure a dedicated staging test environment; do not bypass public limits. The JSONL contains completed requests only.')
                response.raise_for_status(); d=response.json()
            except (httpx.HTTPError,ValueError) as e: d={'status':'error','error':type(e).__name__}
            elapsed=round(time.monotonic()-start,3); verdict=candidate(case,d)
            row={**case,'response':d,'seconds':elapsed,'automatic_check':verdict}; f.write(json.dumps(row,ensure_ascii=False)+'\n'); f.flush()
            review.append(dict(case_id=case['case_id'],lang=case['lang'],question=case['question'],answer=d.get('answer'),status=d.get('status'),sources=json.dumps(d.get('sources',[]),ensure_ascii=False),seconds=elapsed,automatic_check=verdict,factual_decision='pending',reviewer='',evidence='',reviewed_date=''))
            print(case['case_id'],verdict,elapsed,flush=True)
    if review: write_csv(out/'answer-review.csv',review,list(review[0]))
    print('No factual pass is granted automatically. Complete answer-review.csv on staging.')

def gate(out):
    with (out/'cases.csv').open(encoding='utf-8-sig') as f: expected=list(csv.DictReader(f))
    with (out/'answer-review.csv').open(encoding='utf-8-sig') as f: reviewed=list(csv.DictReader(f))
    with (out/'source-review.csv').open(encoding='utf-8-sig') as f: sources=list(csv.DictReader(f))
    expected_ids={r['case_id'] for r in expected}; actual_ids={r['case_id'] for r in reviewed}
    source_hashes={r['id']:hashlib.sha256(r['text'].encode()).hexdigest() for r in records()}
    coverage=(len(reviewed)==len(expected)==600 and actual_ids==expected_ids)
    answers_ok=coverage and all(r['automatic_check']=='needs_human_review' and r['factual_decision']=='pass' and all(r[k].strip() for k in ('reviewer','evidence','reviewed_date')) for r in reviewed)
    sources_ok=(len(sources)==len(source_hashes) and {r['id']:r['content_sha256'] for r in sources}==source_hashes and all(r['decision']=='approved' and all(r[k].strip() for k in ('reviewer','reviewed_date','evidence_locator')) for r in sources))
    secs=sorted(float(r['seconds']) for r in reviewed); p95=secs[max(0,int(.95*len(secs)+.999)-1)] if secs else None
    result={'complete_answer_coverage':coverage,'factual_answers_approved':answers_ok,'current_sources_approved':sources_ok,'p50_seconds':statistics.median(secs) if secs else None,'p95_seconds':p95,'knowledge_release_gate':bool(answers_ok and sources_ok),'note':'Voice, security, kiosk and deployment are separate mandatory checks.'}
    print(json.dumps(result,indent=2)); return 0 if result['knowledge_release_gate'] else 1

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['inventory','run','gate']); p.add_argument('--out',type=Path,default=ROOT/'release_qa'); p.add_argument('--url',default='http://127.0.0.1:8125'); p.add_argument('--limit',type=int,default=0); a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    if a.action=='inventory': inventory(a.out)
    elif a.action=='run': run(a.out,a.url,a.limit)
    else: sys.exit(gate(a.out))
