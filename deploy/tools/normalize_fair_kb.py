"""Repeatable corpus normalization. Writes active import files only with --write; never approves anything."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks.knowledge_records import normalize_record, catalog_entry, norm, field_text, FIELDS


def run(write=False):
    kb = ROOT / 'knowledge' / 'fair-2026'
    all_rows, seen, output, stats = [], set(), {}, collections.Counter()
    for kind in ('municipal','national'):
        p = kb / f'amigo-{kind}.jsonl'
        rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        updated = []
        for r in rows:
            assert r['id'] not in seen and r['url'].startswith('https://') and r['review_status'] == 'pending', r['id']
            seen.add(r['id'])
            n = normalize_record(r)
            assert n.get('record_schema_version') == 1, r['id']
            for key in FIELDS:
                v = n.get(key)
                for part in v if isinstance(v,list) else [v]:
                    assert not field_text(part) or norm(field_text(part)) in norm(n['text']), (r['id'],key)
            assert normalize_record(n) == n, r['id']
            stats['records'] += 1
            stats['changed'] += n != r
            stats['limitations_missing_before'] += bool(field_text(r.get('limitations'))) and norm(field_text(r['limitations'])) not in norm(r['text'])
            stats['before_chars'] += len(r['text'])
            stats['after_chars'] += len(n['text'])
            stats[n['verification_status']] += 1
            stats['conflict_review'] += bool(n.get('conflict_review'))
            updated.append(n)
        output[p] = updated
        all_rows.extend(updated)
    stats['categories'] = len({r['category'] for r in all_rows})
    stats['providers'] = len({r['provider_id'] for r in all_rows})
    stats['source_urls'] = len({r['url'] for r in all_rows})
    stats['limitations_missing_after'] = sum(bool(field_text(r.get('limitations'))) and norm(field_text(r['limitations'])) not in norm(r['text']) for r in all_rows)
    if write:
        for p, rows in output.items():
            p.write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
        catalog = [catalog_entry(r) for r in all_rows]
        for c, r in zip(catalog, all_rows):
            c['content_sha256'] = hashlib.sha256(r['text'].encode()).hexdigest()
        (kb/'service-catalog.jsonl').write_text(''.join(json.dumps(c, ensure_ascii=False)+'\n' for c in catalog),encoding='utf-8')
        (kb/'normalization-report.json').write_text(json.dumps(dict(stats),ensure_ascii=False,indent=2)+'\n')
    return dict(stats)

if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('--write',action='store_true'); a=p.parse_args()
    print(json.dumps(run(a.write),ensure_ascii=False,indent=2))
