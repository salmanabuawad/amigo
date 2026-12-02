"""Dependency-light checks: run from source using python tests/offline/review_checks.py."""
import csv
import sys
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks.ai.language import detect, resolve_language, answer_language_ok
from mks.knowledge_records import normalize_record, norm, field_text
from mks.evidence_budget import select_evidence
from mks import knowledge_graph as kg
rows, routing = kg.load_inputs(ROOT)
assert len(rows) == len({r['id'] for r in rows}) == 375
assert all(normalize_record(r) == r for r in rows)
assert all(norm(field_text(r['limitations'])) in norm(r['text']) for r in rows if field_text(r.get('limitations')))
assert sum(bool(r.get('conflict_review')) for r in rows) == 2
with (ROOT / 'tests/eval/questions.tsv').open() as f:
    qs = list(csv.DictReader(f, delimiter='\t'))
for lang in ('he','en','fr','es','ru','am'):
    passed = sum(detect(r[lang]) == lang for r in qs)
    assert passed == len(qs), (lang, passed)
    print(lang, passed, '/', len(qs))
assert resolve_language('Bonjour, quels sont mes droits?', 'he') == 'fr'
assert resolve_language('Bonjour, quels sont mes droits?', 'he', locked=True) == 'he'
assert not answer_language_ok('Where can I get help with housing?', 'he')
assert len(select_evidence([SimpleNamespace(title='a', text='x'*100), SimpleNamespace(title='b', text='x'*2000)], 1000)) == 1
assert select_evidence([SimpleNamespace(title='a', text='x'*2000)], 1000) == []
g = kg.build(rows, routing)
assert g['stats']['mapped_records'] == 375 and len(g['departments']) == 15
print('Offline regression checks passed.')
# Flyer roster is separate from supporting sources, with complete record ownership.
from collections import Counter
expected = {f'{i:02d}' for i in range(1, 14)}
assert {p['id'] for p in routing['providers']} == expected
assert {d['id'] for d in g['departments'] if d['kind'] == 'fair'} == expected
assert {d['id'] for d in g['departments'] if d['kind'] != 'fair'} == {'nt', 'src'}
for p in routing['providers']:
    matched = [r for r in rows if kg._dept_of(r) == p['id']]
    assert set(p['record_ids']) == {r['id'] for r in matched}
    assert p['record_count'] == len(matched) > 0
    assert set(p['topics']) == {r['category'] for r in matched}
assert sum(p['record_count'] for p in routing['providers']) == 371
assert len(routing['unassigned_provider_ids']) == 4
assert all(set(d['labels']) == set(kg.LANGS) for d in g['departments'])
assert {p.stem for p in (ROOT/'web/resident/src/components/graph/fair-logos').glob('*.png')} == expected
assert kg.seed() == g
print('Flyer roster and record ownership checks passed: 13 participants, 371 participant records, 4 supporting records.')
