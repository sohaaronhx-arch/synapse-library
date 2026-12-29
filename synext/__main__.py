"""Local host CLI. The 'serve' subcommand receives requests over stdin, read-only."""
import argparse
import json
import sys
from . import Block,device,stable,__version__


def main():
    for stream in (sys.stdin,sys.stdout):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    a=argparse.ArgumentParser(prog='synext')
    a.add_argument('--version', action='version',version=__version__)
    a.add_argument('--db')
    a.add_argument('--scope')
    s=a.add_subparsers(required=True,dest='op')
    init=s.add_parser('init')
    init.add_argument('--profile',choices=['full','compact','text'],default='text')
    rpc=s.add_parser('rpc')
    rpc.add_argument('--access',choices=['facts','search','full'],default='facts')
    register=s.add_parser('register')
    register.add_argument('request')
    source=s.add_parser('register_source')
    source.add_argument('request')
    for op in ('info','serve','head'):
        s.add_parser(op)
    for op in ('observe','report','invalidate_observation','put','correct','retire','lookup'):
        p=s.add_parser(op)
        p.add_argument('request',help='UTF-8 JSON object file for trusted local operator')
    p=s.add_parser('ask')
    p.add_argument('question')
    p.add_argument('--mode',choices=list('ABCD'),default='B')
    p=s.add_parser('search')
    p.add_argument('text')
    p.add_argument('--kind',default='document')
    p=s.add_parser('export')
    p.add_argument('file')
    p.add_argument('--after',type=int,default=0)
    p=s.add_parser('restore')
    p.add_argument('file')
    p.add_argument('approved_sha256')
    p.add_argument('--profile',required=True,choices=['text','compact','full'])
    p=s.add_parser('history')
    p.add_argument('entity')
    p.add_argument('property')
    p=s.add_parser('advance')
    p.add_argument('tick',type=int)
    args=a.parse_args()
    if args.op=='info':
        with Block(':memory:','test',create=True) as check:
            print(stable(dict(device(),fts5=check.fts,version=__version__)))
        return
    if not args.scope or not args.db:
        a.error('--scope and --db required')
    read=args.op in ('rpc','ask','lookup','search','serve','head','history','export')
    profile=getattr(args,'profile','full')
    if args.op=='init':
        from .pages7 import staged
        with staged(args.db) as tmp, Block(tmp,args.scope,create=True,
                concepts=profile=='full',fts=profile!='compact') as b:
            if b.fts!=(profile!='compact'):raise ValueError('requested FTS5 profile unavailable')
            if b.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                raise ValueError('initial database')
            result=b.head()
        print(stable(result))
        return
    with Block(args.db,args.scope,readonly=read) as b:
        op=args.op
        if op=='rpc':
            from .protocol import Reader, strict_json, reply
            r=Reader(b,args.access)
            for line in sys.stdin:
                try:
                    ans=r.call(strict_json(line))
                    data=stable(ans)
                    data.encode('utf-8')
                except (ValueError,TypeError,RecursionError,OverflowError):
                    data=stable(reply('invalid'))
                print(data,flush=True)
            return
        if op=='serve':
            for line in sys.stdin:
                try:
                    if len(line)>16384:
                        raise ValueError('oversize')
                    r=b.dispatch(json.loads(line))
                except (KeyError,ValueError,TypeError,AttributeError,RuntimeError,OverflowError):
                    r=dict(status='invalid',value=None,evidence=[],execution_permission=False,persistent_write=False)
                print(stable(r),flush=True)
            return
        if op=='head':
            result=b.head()
        elif op=='ask':
            result=b.ask(args.question,args.mode)
        elif op=='search':
            result=b.search(args.text,args.kind)
        elif op in ('observe','report','invalidate_observation','put','correct','retire','lookup','register','register_source'):
            with open(args.request,encoding='utf-8-sig') as f:
                params=json.load(f)
            if op=='lookup':
                result=b.resolve(**params)
            else:
                result=getattr(b,op)(**params)
        elif op=='history':
            result=b.history(args.entity,args.property)
        elif op=='advance':
            result=b.advance(args.tick)
        elif op=='export':
            result=dict(sha256=b.export(args.file,args.after),indexes=dict(fts=b.fts,concepts=b.concepts))
        elif op=='restore':
            if (b.fts,b.concepts)!=(profile!='compact',profile=='full'):raise ValueError('destination profile mismatch')
            result=b.import_trusted(args.file,args.approved_sha256)
        print(stable(result))


if __name__=='__main__':
    main()
