"""Build the resident app's municipal knowledge graph from the approved knowledge base.

Inputs: knowledge/fair-2026-complete/out/all-records.jsonl, knowledge/fair-2026/fair-routing.json and (optional) the
knowledge sources registered on the server (GET /api/admin/sources). Output: mks/data/knowledge_graph_seed.json (the
default of the "knowledge_graph" app setting) and a snapshot of the two input files in mks/data/fair_kb/ (used by the
admin portal's "Regenerate from knowledge base"). --upload also stores the result in the setting on the server.

  python deploy/tools/build_knowledge_graph.py [--url http://127.0.0.1:8125 --user admin] [--upload] [--no-sources]
"""
import argparse
import getpass
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks import knowledge_graph as KG  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--url', default='http://127.0.0.1:8125')
    p.add_argument('--user', default='admin')
    p.add_argument('--no-sources', action='store_true', help='do not read the knowledge sources from the server')
    p.add_argument('--upload', action='store_true', help='store the graph in the "knowledge_graph" setting on the server')
    a = p.parse_args()
    records, routing = KG.load_inputs(ROOT)
    sources, client = [], None
    if not a.no_sources or a.upload:
        import httpx
        pw = os.environ.get('AMIGO_ADMIN_PASSWORD') or getpass.getpass('AMIGO admin password: ')
        client = httpx.Client(base_url=a.url, timeout=60)
        tok = client.post('/api/auth/login', json={'username': a.user, 'password': pw}).raise_for_status().json()['token']
        client.headers['Authorization'] = 'Bearer ' + tok
        if not a.no_sources:
            sources = [{'id': s['id'], 'name': s['name'], 'type': s['type'], 'config': s.get('config') or {}}
                       for s in client.get('/api/admin/sources').raise_for_status().json()]
    graph = KG.build(records, routing, sources)
    out = ROOT / 'mks/data/knowledge_graph_seed.json'
    out.write_text(json.dumps(graph, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    snap = ROOT / 'mks/data/fair_kb'
    snap.mkdir(parents=True, exist_ok=True)
    (snap / 'all-records.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')
    shutil.copyfile(ROOT / 'knowledge/fair-2026/fair-routing.json', snap / 'fair-routing.json')
    st = graph['stats']
    print(f"wrote {out.relative_to(ROOT)}: {len(graph['departments'])} organizations, {st['services']} services, {st['links']} links")
    print(f"coverage: {st['mapped_records']}/{st['records']} records mapped to an organization; "
          f"{st['records_with_unique_url_mapping']}/{st['records']} by an unambiguous URL; {st['urls']} distinct URLs; "
          f"{len(graph['lookup']['bySource'])} knowledge sources mapped by name")
    if a.upload:
        client.put('/api/admin/settings/knowledge_graph', json=graph).raise_for_status()
        print('stored in the knowledge_graph setting')


if __name__ == '__main__':
    main()
