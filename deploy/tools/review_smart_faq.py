"""Print review worksheet or explicitly approve a reviewed FAQ translation hash. Never bulk approve."""
import argparse,csv,json,sys,os,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from mks.smart_faq import entries, fingerprint

def main():
    p=argparse.ArgumentParser();p.add_argument('--worksheet',type=Path);p.add_argument('--manifest',type=Path);p.add_argument('--approve',action='append',default=[]);p.add_argument('--revoke',action='append',default=[]);p.add_argument('--reviewed',action='store_true',help='Attest source, translation, aliases and limitations personally reviewed');a=p.parse_args()
    es={e['id']:e for e in entries()}
    if a.worksheet:
        with a.worksheet.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['id','language','question','aliases','answer','source_url','source_basis','expires_on','sha256']);w.writeheader()
            for e in es.values():w.writerow({**{k:e[k] for k in w.fieldnames if k not in ('sha256','aliases')},'aliases':' | '.join(e['aliases']),'sha256':fingerprint(e)})
    if a.approve or a.revoke:
        if not a.manifest or (a.approve and not a.reviewed):p.error('--manifest and (for approval) --reviewed required')
        m=json.loads(a.manifest.read_text()) if a.manifest.exists() else {}
        if not isinstance(m,dict):p.error('Invalid manifest')
        for token in a.approve:
            rid,sep,digest=token.partition('=')
            if rid not in es or digest!=fingerprint(es[rid]):p.error('Approval must be id=exact worksheet SHA256')
            m[rid]=digest
        for rid in a.revoke:m.pop(rid,None)
        a.manifest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=a.manifest.parent,delete=False) as f:
            json.dump(m,f,indent=2);f.write('\n');tmp=f.name
        os.replace(tmp,a.manifest);print(f'{len(m)} individually approved translations')
    if not (a.worksheet or a.approve or a.revoke):p.print_help()
if __name__=='__main__':main()
