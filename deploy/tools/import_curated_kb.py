"""Import curated, source-linked summaries into the existing approval pipeline; never auto-approve."""
import argparse
import getpass
import json
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[2]

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--url', default='http://127.0.0.1:8125')
    p.add_argument('--user', default='admin')
    p.add_argument('--include-supplementary', action='store_true')
    p.add_argument('--register-originals', action='store_true', help='register and queue direct original URLs separately')
    a = p.parse_args()
    pw = getpass.getpass('AMIGO admin password: ')
    with httpx.Client(base_url=a.url, timeout=120) as c:
        token = c.post('/api/auth/login', json={'username':a.user,'password':pw}).raise_for_status().json()['token']
        c.headers['Authorization'] = 'Bearer '+token
        existing = {s['name']:s for s in c.get('/api/admin/sources').raise_for_status().json()}
        def upsert(body):
            old = existing.get(body['name'])
            if old:
                if old['type'] != body['type']:
                    raise RuntimeError('Existing source type mismatch: '+body['name'])
                c.patch(f"/api/admin/sources/{old['id']}",json={k:v for k,v in body.items() if k not in ('type','collection')}).raise_for_status()
                return old['id']
            return c.post('/api/admin/sources',json=body).raise_for_status().json()['id']
        for kind, jurisdiction in [('municipal','municipal:netanya'),('national','national'),('supplementary','national')]:
            if kind == 'supplementary' and not a.include_supplementary:
                continue
            path = ROOT/'knowledge'/f'amigo-{kind}.jsonl'
            rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
            categories = sorted({r['category'] for r in rows})
            common = dict(collection='public', jurisdiction=jurisdiction, categories=categories, languages=['he'], approval_policy='all')
            sid = upsert(dict(**common,name=f'AMIGO curated summaries — {kind}',type='files',authority_level=6,
                description='Editorial summaries, not original publications. Verify against cited originals before approval. Review by 2026-12-31.',
                valid_until='2026-12-31',config={'rows_as_records':True,'rules_extraction':'off'}))
            out = c.post(f'/api/admin/sources/{sid}/files',files=[('files',(path.name,path.read_bytes(),'application/json'))]).raise_for_status().json()
            print(kind, out)
            if any(not f.get('accepted') and f.get('reason') != 'identical file already uploaded' for f in out['files']):
                raise RuntimeError('Upload rejected; inspect result above')
            if a.register_originals and kind != 'supplementary':
                sid2=upsert(dict(**common,name=f'AMIGO curated original pages — {kind}',type='url',authority_level=4 if kind=='municipal' else 3,
                    description='Original official pages; review all changes before activation.',sync_interval_minutes=1440,
                    config={'urls':sorted({r['url'] for r in rows}),'rules_extraction':'off'}))
                print('originals sync', c.post(f'/api/admin/sources/{sid2}/sync').raise_for_status().json())
    print('Import submitted. Review sync results and approve each document in the admin portal. No automatic approval.')

if __name__ == '__main__':
    main()
