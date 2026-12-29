"""Lossless physical cache alongside the canonical KCR/1 journal. Caller controls every trusted pin."""
import tempfile,sqlite3,time,math,os,filecmp
from pathlib import Path
from . import Block
from . import kcr8 as k
from .codec8 import Damage
from .pages7 import staged
from .recovery9 import audit

def choose_policy(src,storage_rate=1200000,reads=1):
    """Value CPU seconds in bytes. Sample whole leaves, never substitute sample data for the archive."""
    if type(reads)!=int or reads<0 or type(storage_rate)!=int or storage_rate<0:raise ValueError('non-negative integers required')
    total=Path(src).stat().st_size
    last=max(0,(total-1)//k.LIMIT)
    rows=[]
    with open(src,'rb') as f:
        for index in sorted(set([0,last//2,last])):
            f.seek(index*k.LIMIT)
            raw=f.read(k.LIMIT)
            for plain in [True,False]:
                start=time.process_time_ns()
                mode,blob=k.choose(raw,plain)
                cost=time.process_time_ns()-start
                start=time.process_time_ns()
                copy=k.expand(mode,blob)
                read=time.process_time_ns()-start
                if copy!=raw or k.digest(copy)!=k.digest(raw):raise Damage('sample failure')
                rows.append(dict(index=index,plain=plain,mode=mode,stored=len(blob),pack_ns=cost,read_ns=read))
    scores=[sum(x['stored']+storage_rate*(x['pack_ns']+reads*x['read_ns'])/1e9 for x in rows if x['plain']==flag)
         for flag in (True,False)]
    gain=sum((1 if x['plain'] else -1)*x['stored'] for x in rows)
    return dict(plain=gain<=0 or scores[0]<=scores[1],scores=scores,storage_rate=storage_rate,reads=reads,sample=rows)
def auto_pack(src,dest,storage_rate=1200000,reads=1,*,config=None):
    policy=choose_policy(src,storage_rate,reads)
    return dict(k.pack(src,dest,policy['plain'],config=config),policy=policy)
def auto_backup(b,dest,after=0,storage_rate=1200000,reads=1):
    return k._checked_backup(b,dest,after,lambda src,tmp:auto_pack(src,tmp,storage_rate,reads,config=k.indexes(b)))
def _validate_head(h):
    if type(h)!=list or len(h)!=2 or type(h[0])!=int or h[0]<0 or not isinstance(h[1],str) or len(h[1])!=64:
        raise ValueError('independent version pin required')
def _validated(b,head,expected,folder,prefix=None):
    _validate_head(head)
    if b.head()!=head:raise Damage('wrong version')
    # Roll back the special FTS validation command. Keep the verified physical pages unchanged.
    b.db.execute('BEGIN')
    try:audit(b)
    finally:b.db.rollback()
    with b.tx(False):
        if b._stream(prefix=prefix)!=expected:raise Damage('wrong full canonical journal')
def _seal_private(db,scope,dest,head,raw_sha,storage_rate=1200000,reads=1):
    """Only for a private closed freshly replayed DB. Never accept an untrusted database as an index."""
    with Block(db,scope) as b:_validated(b,head,raw_sha,Path(dest).parent)
    if any(Path(str(db)+s).exists() for s in ('-wal','-journal')):raise Damage('unexpected sidecar')
    with staged(Path(dest)) as stage:
        m=auto_pack(db,stage,storage_rate,reads)
        if k.sha_file(db)!=m['source_sha256']:raise Damage('physical file changed')
        with tempfile.TemporaryDirectory(dir=stage.parent) as tmp:
            other=Path(tmp)/'verified'
            k.unpack(stage,other,m['root'],m['source_sha256'])
            if not filecmp.cmp(db,other,shallow=False):raise Damage('physical comparison failed')
    if k.sha_file(dest)!=m['sha256']:raise Damage('published image changed')
    return dict(m,format='SYN-IMAGE/1',head=head,scope=scope,raw_sha=raw_sha)
def build(parts,scope,dest,head,raw_sha,storage_rate=1200000,reads=1,*,config=None):
    """Create a disposable acceleration copy from fully pinned logical backups."""
    _validate_head(head)
    with tempfile.TemporaryDirectory(dir=Path(dest).parent) as td:
        db=Path(td)/'replayed.db'
        k.restore(db,scope,parts,head,config)
        return _seal_private(db,scope,dest,head,raw_sha,storage_rate,reads)
def resume(image,receipt,dest,scope,final_head,final_sha,parts=(),*,legacy_indexes=None):
    """The independently protected receipt binds the whole image. Never read a receipt from the image."""
    _validate_head(final_head)
    parts=tuple(parts)
    if receipt['format']!='SYN-IMAGE/1' or scope!=receipt['scope']:raise Damage('image scope')
    _validate_head(receipt['head'])
    if not parts and (receipt['head']!=final_head or receipt['raw_sha']!=final_sha):raise Damage('missing delta')
    if k.sha_file(image)!=receipt['sha256']:raise Damage('image archive digest')
    with staged(Path(dest)) as tmp:
        k.unpack(image,tmp,receipt['root'],receipt['source_sha256'])
        if k.sha_file(tmp)!=receipt['source_sha256']:raise Damage('database digest')
        with Block(tmp,scope) as b:
            if b.head()!=receipt['head'] or not b.binary:raise Damage('image baseline')
            if parts:
                for part,pin,sha in parts:
                    with tempfile.TemporaryDirectory(dir=tmp.parent) as td:
                        raw=Path(td)/'delta'
                        with k.Archive(part,pin) as ar:
                            mode=ar.indexes if ar.indexes is not None else k.validate_indexes(legacy_indexes)
                            if mode!=k.indexes(b):raise Damage('delta index settings unknown or changed')
                        k.unpack(part,raw,pin,sha)
                        old=b.head()[0]
                        b.import_trusted(raw,sha)
                        if b.head()[0]<=old:raise Damage('empty or reversed delta')
            _validated(b,final_head,final_sha,tmp.parent,(receipt["head"],receipt["raw_sha"]) if parts else None)
            head=b.head()
        if not parts and k.sha_file(tmp)!=receipt['source_sha256']:raise Damage('physical validation changed the file')
    return head

