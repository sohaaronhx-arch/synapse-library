"""Offline KCR/1 archive operator. Outputs must be new paths."""
import argparse,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().with_name('Synapse.pyz')))
from synext import Block
from synext.kcr8 import pack,unpack,backup,restore
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('pack','unpack','backup','restore'):
        q=sub.add_parser(name)
        if name!='restore':q.add_argument('input',type=Path)
        q.add_argument('output',type=Path)
        if name in ('backup','restore'):q.add_argument('--scope',default='library')
        if name in ('backup','pack'):q.add_argument('--plain',action='store_true',help='disable A/H transforms')
        if name=='backup':q.add_argument('--after',type=int,default=0)
        if name=='unpack':
            q.add_argument('root')
            q.add_argument('original_sha256')
        if name=='restore':
            q.add_argument('--legacy-index',choices=['light','full'])
            q.add_argument('--part',nargs=3,action='append',required=True,metavar=('KCR','ROOT','ORIGINAL_SHA256'))
            q.add_argument('--expect-head',nargs=2,required=True,metavar=('REV','CHAIN'))
    a=p.parse_args()
    if a.output.exists():p.error('output path already in use')
    from synext.pages7 import private_dir
    private_dir(a.output.parent)
    if a.command=='pack':r=pack(a.input,a.output,a.plain)
    elif a.command=='unpack':r={'verified_bytes':unpack(a.input,a.output,a.root,a.original_sha256)}
    elif a.command=='restore':r={'restored':restore(a.output,a.scope,a.part,[int(a.expect_head[0]),a.expect_head[1]],None if not a.legacy_index else dict(fts=a.legacy_index=='full',concepts=False))}
    else:
        with Block(a.input,a.scope,readonly=True) as b:r=backup(b,a.output,a.after,a.plain)
    print(json.dumps(r,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,IndexError,KeyError,OSError) as error:sys.exit('Stopped '+str(error))

