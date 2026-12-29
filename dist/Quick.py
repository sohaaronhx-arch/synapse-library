"""Optional offline image. Store each receipt independently. Never restore untrusted archives or import a database as a receipt."""
import sys,json,argparse,hashlib,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().with_name('Synapse.pyz')))
from synext import Block,instant9 as q
def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='op',required=True)
    for name in ('pack','backup','build','resume'):
        a=commands.add_parser(name)
        if name!='build':a.add_argument('source',type=Path)
        a.add_argument('output',type=Path)
        if name!='pack':a.add_argument('--scope',required=True)
        if name in ('build','resume'):
            a.add_argument('--legacy-index',choices=['full','light'])
            a.add_argument('--expect-head',nargs=2,required=True,metavar=('REV','CHAIN'))
            a.add_argument('--stream-sha',required=True,help='trusted SHA-256 of the full FINAL canonical export')
            a.add_argument('--part',nargs=3,action='append',required=name=='build',metavar=('KCR','ROOT','ORIGINAL_SHA256'))
        if name=='resume':
            a.add_argument('--receipt',type=Path,required=True)
            a.add_argument('--receipt-sha',required=True,help='independently held SHA-256 of the exact receipt file bytes')
        else:
            a.add_argument('--storage-rate',type=int,default=1200000)
            a.add_argument('--reads',type=int,default=1)
        if name=='backup':a.add_argument('--after',type=int,default=0)
    a=p.parse_args()
    if a.output.exists():p.error('choose a new output path')
    from synext.pages7 import private_dir
    private_dir(a.output.parent)
    if a.op in ('build','resume'):head=[int(a.expect_head[0]),a.expect_head[1]]
    config=dict(fts=a.legacy_index=='full',concepts=False) if getattr(a,'legacy_index',None) else None
    if a.op=='resume':
        raw=a.receipt.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=a.receipt_sha:p.error('receipt digest mismatch')
        h=q.resume(a.source,json.loads(raw),a.output,a.scope,head,a.stream_sha,a.part or [],legacy_indexes=config)
        result=dict(restored=h)
    elif a.op=='backup':
        with Block(a.source,a.scope,readonly=True) as b:result=q.auto_backup(b,a.output,a.after,a.storage_rate,a.reads)
    elif a.op=='build':result=q.build(a.part,a.scope,a.output,head,a.stream_sha,a.storage_rate,a.reads,config=config)
    else:result=q.auto_pack(a.source,a.output,a.storage_rate,a.reads)
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,PermissionError,sqlite3.DatabaseError) as exc:sys.exit('Stopped '+str(exc))
